"""Cómputo de métricas por snapshot desde RawPitchEvent (spec secciones 25-26).

Única fuente de verdad: RAW. Los agregadores de perfiles consumen estos
contadores, nunca Statcast de nuevo (spec §47).
"""

from dataclasses import dataclass
from typing import Iterable, Optional

from app.models import RawPitchEvent
from etl.normalizers.pitch_result import is_swing, is_whiff

# Terminal events normalizados de Statcast.
_HIT_EVENTS = {"single", "double", "triple", "home_run"}
_WALK_EVENTS = {"walk", "intent_walk", "walk_batter"}
_HBP_EVENTS = {"hit_by_pitch", "hit_by_pitch_blocked"}
_SAC_EVENTS = {"sac_fly", "sac_bunt", "sacrifice_bunt_double_play", "sacrifice_fly_double_play"}
_SO_EVENTS = {"strikeout", "strikeout_double_play"}
_EVENT_OUTS = {
    "strikeout": 1,
    "field_out": 1,
    "force_out": 1,
    "grounded_into_double_play": 2,
    "trade": 0,
    "sac_fly": 1,
    "sac_bunt": 1,
    "sacrifice_fly_double_play": 2,
    "sacrifice_bunt_double_play": 2,
    "double_play": 2,
    "triple_play": 3,
}
_HARD_HIT_VELO = 95.0

# Situación de presión para Clutch.
PRESSURE_MIN_INNING = 7
PRESSURE_MAX_SCORE_DIFF = 2
# Fuera del wOBA situacional: el bateador no decide el resultado (o no hubo
# turno completo). Los boletos intencionales importan aquí porque se
# concentran justo con corredores en posición de anotar.
_NON_WOBA_EVENTS = {
    "intent_walk", "sac_bunt", "sac_bunt_double_play",
    "sacrifice_bunt_double_play", "catcher_interf", "truncated_pa",
}
_BASERUNNING_PREFIXES = ("caught_stealing", "pickoff", "stolen_base")


def event_is_hit(event: Optional[str]) -> bool:
    return (event or "").lower() in _HIT_EVENTS


def event_outs(event: Optional[str]) -> int:
    return _EVENT_OUTS.get((event or "").lower(), 0)


def is_pressure_situation(pitch: RawPitchEvent) -> Optional[bool]:
    """True bajo presión, False si no; None cuando la fuente no trae el dato.

    Presión: séptima entrada en adelante con diferencia de dos carreras o
    menos, o corredor en segunda o tercera en cualquier momento.
    """
    if pitch.inning is None or pitch.bat_score is None or pitch.fld_score is None:
        return None
    if pitch.on_2b is not None or pitch.on_3b is not None:
        return True
    return (
        pitch.inning >= PRESSURE_MIN_INNING
        and abs(pitch.bat_score - pitch.fld_score) <= PRESSURE_MAX_SCORE_DIFF
    )


def _counts_for_situational_woba(pitch: RawPitchEvent) -> bool:
    event = (pitch.event or "").lower()
    return (
        bool(event)
        and pitch.woba_value is not None
        and event not in _NON_WOBA_EVENTS
        and not event.startswith(_BASERUNNING_PREFIXES)
    )


def is_barrel(launch_speed: Optional[float], launch_angle: Optional[float]) -> bool:
    if launch_speed is None or launch_angle is None:
        return False
    return launch_speed >= 97.5 and 24 <= launch_angle <= 33


def _f(value) -> Optional[float]:
    if value is None:
        return None
    return float(value)


def rate(numerator: int, denominator: int) -> Optional[float]:
    if denominator <= 0:
        return None
    return round(numerator / denominator, 6)


def _avg(values: list[float]) -> Optional[float]:
    if not values:
        return None
    return round(sum(values) / len(values), 6)


def _avg5(values: list[float]) -> Optional[float]:
    """Promedio con la escala de las columnas wOBA (5 decimales)."""
    return round(sum(values) / len(values), 5) if values else None


@dataclass
class PitchView:
    """Vista derivada mínima de cada pitch para los contadores."""

    pitch: RawPitchEvent
    swing: bool
    whiff: bool
    contact: bool
    in_play: bool
    called_strike: bool
    take: bool
    in_zone: bool
    outside_zone: bool
    hard_hit_opportunity: bool
    barrel_opportunity: bool
    hard_hit: bool
    barrel: bool


def _view(pitch: RawPitchEvent) -> PitchView:
    description = pitch.description or ""
    swing = is_swing(description)
    whiff = is_whiff(description)
    in_play = description.lower().startswith("hit_into_play") if description else False
    called_strike = description.lower() == "called_strike"
    in_zone = pitch.game_zone is not None
    launch_speed = _f(pitch.launch_speed)
    launch_angle = _f(pitch.launch_angle)
    hard_hit_opportunity = in_play and launch_speed is not None
    barrel_opportunity = hard_hit_opportunity and launch_angle is not None
    return PitchView(
        pitch=pitch,
        swing=swing,
        whiff=whiff,
        contact=swing and not whiff,
        in_play=in_play,
        called_strike=called_strike,
        take=not swing,
        in_zone=in_zone,
        # Zona desconocida no es una oportunidad de chase. Statcast 11..14 sí.
        outside_zone=pitch.statcast_zone in {11, 12, 13, 14},
        hard_hit_opportunity=hard_hit_opportunity,
        barrel_opportunity=barrel_opportunity,
        hard_hit=hard_hit_opportunity and launch_speed >= _HARD_HIT_VELO,
        barrel=barrel_opportunity and is_barrel(launch_speed, launch_angle),
    )


class _AtBatroll:
    """Acumulador por at-bat (terminal = pitch con mayúsculo? use max pitch_number)."""

    __slots__ = ("pitches", "terminal_pitch")

    def __init__(self) -> None:
        self.pitches: list[PitchView] = []
        self.terminal_pitch: Optional[PitchView] = None


class PitcherCounter:
    """Métricas de un snapshot de lanzador (spec §26)."""

    def __init__(self, pitches: Iterable[RawPitchEvent]) -> None:
        pitches = list(pitches)
        views = [_view(p) for p in pitches]
        self.pitches = views

        self.pitches_total = len(views)
        self.games = {p.pitch.game_pk for p in views}
        self.starts = sum(
            1
            for game_pk in self.games
            if any(p.pitch.inning == 1 for p in views if p.pitch.game_pk == game_pk)
        )
        self.p_batters_faced, self.outs_recorded = self._terminal_counts(views)

        self.strike_outs = sum(1 for p in views if p.called_strike)
        self.swings = sum(1 for p in views if p.swing)
        self.swing_outs = self.swings  # alias temporal para agregadores existentes
        self.whiffs = sum(1 for p in views if p.whiff)
        self.hits_allowed = 0
        self.home_runs_allowed = 0
        self.walks = 0
        self.strikeouts = 0
        self.hit_by_pitches = 0
        self._populate_events(views)

        zone_views = [p for p in views if p.pitch.statcast_zone is not None]
        self.zone_pitches = sum(1 for p in zone_views if p.in_zone)
        self.zone_opportunities = len(zone_views)
        self.zone_rate = rate(self.zone_pitches, self.zone_opportunities)

        first_pitch_views = [p for p in views if p.pitch.pitch_number == 1]
        self.first_pitch_opportunities = len(first_pitch_views)
        self.first_pitch_strikes = sum(
            1 for p in first_pitch_views if self._is_strike_result(p)
        )
        self.first_pitch_strike_rate = rate(
            self.first_pitch_strikes, self.first_pitch_opportunities
        )

        speeds = [_f(p.pitch.release_speed) for p in views if p.pitch.release_speed is not None]
        spin = [_f(p.pitch.release_spin_rate) for p in views if p.pitch.release_spin_rate is not None]
        self.avg_velocity = round(_avg(speeds), 2) if speeds else None
        self.max_velocity = round(max(speeds), 2) if speeds else None
        self.avg_spin_rate = round(_avg(spin), 2) if spin else None

        bip_views = [p for p in views if p.in_play]
        self.balls_in_play = len(bip_views)
        self.hard_hit_allowed = sum(1 for p in bip_views if p.hard_hit)
        self.barrels_allowed = sum(1 for p in bip_views if p.barrel)

        in_zone_views = [p for p in views if p.in_zone]
        out_zone_views = [p for p in views if p.outside_zone]
        self.chase = sum(1 for p in out_zone_views if p.swing)
        self.zone_swings = sum(1 for p in in_zone_views if p.swing)

        self.whiff_rate = rate(self.whiffs, self.swings)
        self.chase_rate = rate(self.chase, len(out_zone_views))
        self.called_strike_rate = rate(self.strike_outs, len(views))
        self.hbp_opportunities = self.p_batters_faced
        self.hbp_rate = rate(self.hit_by_pitches, self.hbp_opportunities)
        self.walk_opportunities = self.p_batters_faced
        self.walk_rate = rate(self.walks, self.walk_opportunities)
        self.strikeout_opportunities = self.p_batters_faced
        self.strikeout_rate = rate(self.strikeouts, self.strikeout_opportunities)
        self.called_strikes = self.strike_outs
        self.csw = self.called_strikes + self.whiffs
        self.csw_opportunities = self.pitches_total
        self.csw_rate = rate(self.csw, self.csw_opportunities)
        self.hard_hit_rate_allowed = rate(self.hard_hit_allowed, len(bip_views))
        self.barrel_rate_allowed = rate(self.barrels_allowed, len(bip_views))

        woba_values = [_f(p.pitch.estimated_woba) for p in views if p.pitch.estimated_woba is not None]
        xwoba_values = [_f(p.pitch.estimated_woba) for p in views if p.pitch.estimated_woba is not None]
        self.woba_allowed = _avg(woba_values)
        self.xwoba_allowed = _avg(xwoba_values)

        self.era = None  # requiere runs por juego; se deja NULL en V1
        self.whip = self._whip()

    def _whip(self) -> Optional[float]:
        innings = (self.outs_recorded or 0) / 3.0
        if innings <= 0:
            return None
        return round((self.walks + self.hits_allowed) / innings, 4)

    @staticmethod
    def _is_strike_result(view: PitchView) -> bool:
        description = (view.pitch.description or "").lower()
        return (
            view.called_strike
            or view.whiff
            or description.startswith("foul")
            or description.startswith("hit_into_play")
        )

    def _terminal_counts(self, views) -> tuple[int, int]:
        atbats: dict[tuple, _AtBatroll] = {}
        for v in views:
            key = (v.pitch.game_pk, v.pitch.at_bat_number)
            roll = atbats.setdefault(key, _AtBatroll())
            roll.pitches.append(v)
            if roll.terminal_pitch is None or v.pitch.pitch_number > roll.terminal_pitch.pitch.pitch_number:
                roll.terminal_pitch = v
        outs = 0
        for roll in atbats.values():
            outs += event_outs(roll.terminal_pitch.pitch.event)
        return len(atbats), outs

    def _populate_events(self, views) -> None:
        atbats: dict[tuple, _AtBatroll] = {}
        for v in views:
            key = (v.pitch.game_pk, v.pitch.at_bat_number)
            roll = atbats.setdefault(key, _AtBatroll())
            if roll.terminal_pitch is None or v.pitch.pitch_number > roll.terminal_pitch.pitch.pitch_number:
                roll.terminal_pitch = v
        for roll in atbats.values():
            event = (roll.terminal_pitch.pitch.event or "").lower()
            if event in _HIT_EVENTS:
                self.hits_allowed += 1
            if event == "home_run":
                self.home_runs_allowed += 1
            if event in _WALK_EVENTS:
                self.walks += 1
            if event in _HBP_EVENTS:
                self.hit_by_pitches += 1
            if event in _SO_EVENTS:
                self.strikeouts += 1


class BatterCounter:
    """Métricas de un snapshot de bateador (spec §25)."""

    def __init__(self, pitches: Iterable[RawPitchEvent]) -> None:
        pitches = list(pitches)
        self.pitches = [_view(p) for p in pitches]
        views = self.pitches

        self.pitches_seen = len(views)
        self.swings = sum(1 for p in views if p.swing)
        self.whiffs = sum(1 for p in views if p.whiff)
        self.balls_in_play = sum(1 for p in views if p.in_play)

        self.pa = 0
        self.ab = 0
        self.hits = 0
        self.singles = 0
        self.doubles = 0
        self.triples = 0
        self.home_runs = 0
        self.walks = 0
        self.strikeouts = 0
        self._sacrifices = 0
        self._hbps = 0
        self._outs = 0
        self._pressure_woba_values: list[float] = []
        self._regular_woba_values: list[float] = []
        self._populate_events(views)

        self.pressure_pa = len(self._pressure_woba_values)
        self.pressure_woba = _avg5(self._pressure_woba_values)
        self.regular_pa = len(self._regular_woba_values)
        self.regular_woba = _avg5(self._regular_woba_values)

        self.hard_hits = sum(1 for p in views if p.hard_hit)
        self.hard_hit_opportunities = sum(1 for p in views if p.hard_hit_opportunity)
        self.barrels = sum(1 for p in views if p.barrel)
        self.barrel_opportunities = sum(1 for p in views if p.barrel_opportunity)
        self.hard_hit_rate = rate(self.hard_hits, self.hard_hit_opportunities)
        self.barrel_rate = rate(self.barrels, self.barrel_opportunities)

        in_zone = [p for p in views if p.in_zone]
        out_zone = [p for p in views if p.outside_zone]
        self.chases = sum(1 for p in out_zone if p.swing)
        self.chase_opportunities = len(out_zone)
        self.zone_swings = sum(1 for p in in_zone if p.swing)
        self.zone_contacts = sum(1 for p in in_zone if p.swing and not p.whiff)

        self.swing_rate = rate(self.swings, self.pitches_seen)
        self.whiff_rate = rate(self.whiffs, self.swings)
        self.contact_rate = rate(self.swings - self.whiffs, self.swings)
        self.chase_rate = rate(self.chases, self.chase_opportunities)
        self.zone_swing_rate = rate(self.zone_swings, len(in_zone))
        self.zone_contact_rate = rate(self.zone_contacts, self.zone_swings)

        exits = [_f(p.pitch.launch_speed) for p in views if p.pitch.launch_speed is not None]
        angles = [_f(p.pitch.launch_angle) for p in views if p.pitch.launch_angle is not None]
        self.avg_exit_velocity = round(_avg(exits), 2) if exits else None
        self.avg_launch_angle = round(_avg(angles), 2) if angles else None

        woba = [_f(p.pitch.estimated_woba) for p in views if p.pitch.estimated_woba is not None]
        self.woba = _avg(woba)
        self.xwoba = _avg(woba)

        self.avg = self._avg()
        self.obp = self._obp()
        self.slg = self._slg()
        self.ops = self._ops()

    def _populate_events(self, views) -> None:
        atbats: dict[tuple, _AtBatroll] = {}
        for v in views:
            key = (v.pitch.game_pk, v.pitch.at_bat_number)
            roll = atbats.setdefault(key, _AtBatroll())
            if roll.terminal_pitch is None or v.pitch.pitch_number > roll.terminal_pitch.pitch.pitch_number:
                roll.terminal_pitch = v
        for roll in atbats.values():
            terminal = roll.terminal_pitch.pitch
            event = (terminal.event or "").lower()
            self.pa += 1
            pressure = is_pressure_situation(terminal)
            if pressure is not None and _counts_for_situational_woba(terminal):
                target = self._pressure_woba_values if pressure else self._regular_woba_values
                target.append(float(terminal.woba_value))
            if event in _WALK_EVENTS:
                self.walks += 1
            elif event in _HBP_EVENTS:
                self._hbps += 1
            elif event in _SAC_EVENTS:
                self._sacrifices += 1
            elif event in _SO_EVENTS:
                self.strikeouts += 1
            if event in _HIT_EVENTS:
                self.hits += 1
                if event == "single":
                    self.singles += 1
                elif event == "double":
                    self.doubles += 1
                elif event == "triple":
                    self.triples += 1
                elif event == "home_run":
                    self.home_runs += 1

        self.ab = self.pa - self.walks - self._hbps - self._sacrifices

    def _avg(self) -> Optional[float]:
        if self.ab <= 0:
            return None
        return round(self.hits / self.ab, 5)

    def _obp(self) -> Optional[float]:
        denom = self.ab + self.walks + self._hbps + self._sacrifices
        if denom <= 0:
            return None
        return round((self.hits + self.walks + self._hbps) / denom, 5)

    def _slg(self) -> Optional[float]:
        if self.ab <= 0:
            return None
        tb = self.singles + 2 * self.doubles + 3 * self.triples + 4 * self.home_runs
        return round(tb / self.ab, 5)

    def _ops(self) -> Optional[float]:
        if self.obp is None or self.slg is None:
            return None
        return round(self.obp + self.slg, 5)
