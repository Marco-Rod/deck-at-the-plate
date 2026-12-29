"""
Módulo: calculator
==================
Motor matemático del at-bat. Implementa la resolución de una jugada mediante
RNG ponderado calibrado con métricas reales de MLB (Statcast).

Flujo de resolución:
    1. TAKE:        El bateador no hace swing. Se evalúa si el pitcheo era strike
                    basándose en el control del pitcher y la visión del bateador.
    2. Whiff:       Si el bateador hace swing, se calcula la tasa de fallo (whiff%)
                    usando velocidad y movimiento del pitcher vs contacto del bateador.
    3. Foul:        Si hace contacto pero no conectó limpio, probabilidad de foul (~53%).
    4. BABIP:       Bola en juego. Se calcula un power_score que determina el tipo
                    de hit u out según umbrales empíricos de MLB.

Rangos de los eventos en bolas en juego (power_score 0–115 aprox.):
    > 96.5  → HOME_RUN   (~3.5%)
    96–96.5 → HIT_3B     (~0.5%)
    90–96   → HIT_2B     (~6%)
    69–90   → HIT_1B     (~21%)
    36–69   → OUT_GROUND (~33%)
    < 36    → OUT_FLY    (~36%)

Este módulo es PURAMENTE FUNCIONAL: recibe DTOs tipados de ``app.core`` y
retorna un ``PlayResult`` (NamedTuple), sin dependencias de la infraestructura
(no importa SQLAlchemy ni FastAPI) → cumple DIP (D de SOLID).
"""
import random

from app.core.enums import Event, PitchType, SwingType
from app.core.engine_types import (
    BatterAttrs,
    MatchupModifiers,
    PitchSelection,
    PitcherAttrs,
    PlayResult,
    SwingSelection,
    TacticsModifiers,
    TracedPlay,
)
from app.engine.stuff_policy import STUFF_BASELINE, stuff_power_suppression


# --- Política de producción del TAKE/contacto (002E-4 · PROMOTE) ---
# Calibración validada en las series 002C/002E y PROMOVIDA a producción en
# 002E-4. La API pública calculate_play_outcome() usa SIEMPRE estas constantes;
# los knobs LAB (take_bias / foul_chance / take_floor) sólo existen en
# _resolve_play_outcome(), el resolver que comparten producción y el harness de
# disciplina (scripts/simulate_fatigue_impact.py) — una sola fórmula, cero
# duplicación, y la API de gameplay queda sin knobs experimentales. Los knobs
# resuelven None → estas constantes productivas.
TAKE_BASE_STRIKE_CHANCE = 0.30      # Baseline de strike_chance en TAKE (002E-4)
TAKE_STRIKE_CHANCE_FLOOR = 0.20     # Piso del clamp (CLAMP-001: 0.25 → 0.20)
TAKE_STRIKE_CHANCE_CEILING = 0.85   # Techo del clamp (sin cambios desde 002C)
CONTROL_TAKE_WEIGHT = 0.003         # Peso del control del pitcher en strike_chance
VISION_TAKE_WEIGHT = 0.002          # Peso de la visión del bateador en strike_chance
_ZONE_MATCH_BONUS = 0.12            # Bono por anticipar la zona correcta en TAKE
FOUL_ON_CONTACT_CHANCE = 0.535      # Foul/contact en los contactos no-limpios (MLB 2026)

# Con la cuenta conocida, la base del TAKE sale de plate_discipline (MLB por
# cuenta, para cartas neutras de 70). La fórmula de abajo se ancla en 50, así que
# se le resta lo que Control y Visión de 70 aportan por sí solos.
_COUNT_TAKE_OFFSET = (70 - 50) * (CONTROL_TAKE_WEIGHT - VISION_TAKE_WEIGHT)
COUNT_TAKE_STRIKE_FLOOR = 0.03      # En 0-2 MLB canta 7.7%: el piso de 0.20 no aplica

# --- Swing y bola en juego, calibrados contra MLB 2026 con cartas de 70 ---
WHIFF_BASE = 11.5                   # 22% de abanicado en un duelo 70 vs 70
POWER_SWING_WHIFF = 10.0            # Abanicado extra del swing de poder
POWER_SWING_MULTIPLIER = 1.10       # Poder extra del swing de poder
# Umbrales de power_score. Única definición: los usan el resultado, la
# distribución del trace y el simulador de scripts/.
HOME_RUN_ABOVE = 96.5
TRIPLE_ABOVE = 96.0
DOUBLE_ABOVE = 90.0
SINGLE_ABOVE = 69.0
GROUND_OUT_ABOVE = 36.0

# Poder que no suma ni resta: el centro (P50) de los ratings de las cartas, que
# van de 40 a 99. Con 50, el bateador promedio recibía un bono de +8 puntos y
# conectaba el triple de jonrones que en MLB.
POWER_BASELINE = 70
POWER_WEIGHT = 0.4                  # power_score por punto de Poder

# La política de Stuff (GAMEPLAY-ENGINE-003B: STUFF_BASELINE,
# STUFF_POWER_SUPPRESSION, α) NO se re-declara aquí. Vive entera en
# app/engine/stuff_policy.py y este módulo la importa, para que el número
# congelado tenga una sola definición en todo el código productivo.


def calculate_play_outcome(
    pitcher_attrs: PitcherAttrs,
    batter_attrs: BatterAttrs,
    pitch_selected: PitchSelection,
    swing_selected: SwingSelection,
    tactics_modifiers: TacticsModifiers = None,
    matchup_modifiers: MatchupModifiers | None = None,
    called_strike_base: float | None = None,
) -> PlayResult:
    """
    Calcula el resultado de la jugada aplicando RNG ponderado basado en atributos de Statcast.

    Args:
        pitcher_attrs: Atributos globales de la carta del pícher (claves en español).
        batter_attrs: Atributos globales de la carta del bateador (claves en español).
        pitch_selected: Diccionario con la zona y picheo lanzado.
                        Ejemplo: {
                            "zone": 5,
                            "pitch_type": "SLIDER",
                            "velocity": 85,  # (Opcional) Especifico del repertorio
                            "control": 88,   # (Opcional) Especifico del repertorio
                            "movement": 94   # (Opcional) Especifico del repertorio
                        }
        swing_selected: Diccionario con el tipo de swing y predicción.
        tactics_modifiers: Modificadores aplicados por cartas tácticas.
        matchup_modifiers: Ajuste por manos e historial directo; None → sin ajuste.
        called_strike_base: Strike cantado para cartas neutras en la cuenta actual
                        (plate_discipline.called_strike_base); None → base sin cuenta.

    Retorna: PlayResult(event, description)

    API pública de producción: NO acepta overrides experimentales. Los knobs
    LAB (take_bias / foul_chance) viven en _resolve_play_outcome(), al que
    ésta delega con los valores de producción.
    """
    return _resolve_play_outcome(
        pitcher_attrs, batter_attrs, pitch_selected, swing_selected, tactics_modifiers,
        matchup_modifiers=matchup_modifiers,
        called_strike_base=called_strike_base,
    )


def calculate_play_outcome_with_trace(
    pitcher_attrs: PitcherAttrs,
    batter_attrs: BatterAttrs,
    pitch_selected: PitchSelection,
    swing_selected: SwingSelection,
    tactics_modifiers: TacticsModifiers = None,
    matchup_modifiers: MatchupModifiers | None = None,
    called_strike_base: float | None = None,
) -> TracedPlay:
    """Idéntico a ``calculate_play_outcome`` pero devuelve también el trace.

    P5-A (RUNTIME TELEMETRY): la resolución es EXACTAMENTE la misma (mismos
    draws, mismo orden, mismo resultado) que la API de producción; este wrapper
    sólo adjunta el trace de decisión para que el runtime pueda registrar un
    ``PitchEventLog`` honesto (distribución final antes del RNG y el draw que
    realizó el resultado) sin duplicar la fórmula del motor.

    Retorna ``TracedPlay(result, trace)`` donde ``result`` es el ``PlayResult``
    idéntico al de ``calculate_play_outcome``.
    """
    trace: dict = {}
    result = _resolve_play_outcome(
        pitcher_attrs, batter_attrs, pitch_selected, swing_selected, tactics_modifiers,
        matchup_modifiers=matchup_modifiers,
        called_strike_base=called_strike_base,
        _trace=trace,
    )
    return TracedPlay(result=result, trace=trace)


def _resolve_play_outcome(
    pitcher_attrs: PitcherAttrs,
    batter_attrs: BatterAttrs,
    pitch_selected: PitchSelection,
    swing_selected: SwingSelection,
    tactics_modifiers: TacticsModifiers = None,
    take_bias: float = None,
    foul_chance: float = None,
    take_floor: float = None,
    matchup_modifiers: MatchupModifiers | None = None,
    called_strike_base: float | None = None,
    _trace: dict | None = None,
) -> PlayResult:
    """Resolución completa de una jugada con knobs LAB (002C-B / 002C-C / 002E-4).

    take_bias:   baseline de strike_chance en TAKE; None → producción
                 (TAKE_BASE_STRIKE_CHANCE = 0.30).
    foul_chance: fracción de FOUL sobre contactos no-limpios; None →
                 producción (FOUL_ON_CONTACT_CHANCE = 0.535).
    take_floor:  piso inferior del clamp de strike_chance en TAKE; None →
                 producción (TAKE_STRIKE_CHANCE_FLOOR = 0.20).
                 0.0 → sin piso inferior (solo cap superior 0.85).

    LAB overrides (SÓLO para el harness experimental): producen los mismos
    valores históricos que el engine ya validó (PROD histórico 0.65/0.35,
    B3-C1 0.30/0.45, FLOOR-25/20/15/NO-FLOOR) sin duplicar la fórmula.
    gameplay llama a calculate_play_outcome(), que delega aquí sin overrides.
    """
    if called_strike_base is not None:
        take_bias = called_strike_base - _COUNT_TAKE_OFFSET if take_bias is None else take_bias
        take_floor = COUNT_TAKE_STRIKE_FLOOR if take_floor is None else take_floor
    take_bias = TAKE_BASE_STRIKE_CHANCE if take_bias is None else take_bias
    foul_chance = FOUL_ON_CONTACT_CHANCE if foul_chance is None else foul_chance
    take_floor = TAKE_STRIKE_CHANCE_FLOOR if take_floor is None else take_floor

    tactics: TacticsModifiers = tactics_modifiers or {
        "batter_con": 1.0,
        "batter_pwr": 1.0,
        "batter_vis": 1.0,
        "pitcher_mov": 1.0,
        "pitcher_vel": 1.0,
        "pitcher_ctl": 1.0
    }

    # --- ATRIBUTOS DEL BATEADOR ---
    con = batter_attrs.get("contacto", 50) * tactics.get("batter_con", 1.0)
    pwr = batter_attrs.get("poder", 50) * tactics.get("batter_pwr", 1.0)
    vis = batter_attrs.get("vision", 50) * tactics.get("batter_vis", 1.0)

    # --- ATRIBUTOS DEL PICHEO (Prioriza el repertorio específico, si no usa los globales) ---
    vel = pitch_selected.get("velocity", pitcher_attrs.get("velocidad", 50)) * tactics.get("pitcher_vel", 1.0)
    ctl = pitch_selected.get("control", pitcher_attrs.get("control", 50)) * tactics.get("pitcher_ctl", 1.0)
    mov = pitch_selected.get("movement", pitcher_attrs.get("movimiento", 50)) * tactics.get("pitcher_mov", 1.0)

    # Stuff EFECTIVO (003B-6A). Llega YA fatigado desde fatigue_manager; este
    # módulo no conoce fatigue_factor ni lo necesita. Si el diccionario no trae
    # la clave (llamadas legacy, objetos de test) se asume el baseline: supresión
    # 0 y comportamiento idéntico al previo a 003B.
    stuff = pitcher_attrs.get("stuff", STUFF_BASELINE)

    swing_type = swing_selected.get("swing_type", "NORMAL")
    guessed_zone = swing_selected.get("guessed_zone")
    guessed_pitch = swing_selected.get("guessed_pitch")

    actual_zone = pitch_selected["zone"]
    actual_pitch = pitch_selected["pitch_type"]

    # P5-A: matchup EFECTIVO consumido por el engine (post-tácticas, post-fatiga).
    # Se registra antes de cualquier draw para que la telemetría refleje lo que
    # el motor realmente usó al decidir (nunca fabricado). Incluye la DECISIÓN
    # del bateador (guesses) porque el motor la consume para zone/pitch match.
    if _trace is not None:
        _trace["matchup_inputs"] = {
            "contact": con,
            "power": pwr,
            "vision": vis,
            "velocity": vel,
            "control": ctl,
            "movement": mov,
            "stuff": stuff,
            "swing_type": swing_type.value if hasattr(swing_type, "value") else swing_type,
            "guessed_zone": guessed_zone,
            "guessed_pitch": guessed_pitch,
            "actual_zone": actual_zone,
            "actual_pitch": actual_pitch,
            "matchup": dict(matchup_modifiers) if matchup_modifiers else None,
        }

    # Manejo especial de Base por Bolas Intencional
    if actual_pitch == PitchType.IBB:
        if _trace is not None:
            _trace["distribution"] = {Event.BALL.value: 1.0}
            _trace["rng_value"] = None
            _trace["draws"] = []
        return PlayResult(Event.BALL, "Base por bolas intencional.")

    zone_matched = (guessed_zone == actual_zone)
    pitch_matched = (guessed_pitch == actual_pitch)

    # --- FASE 1: BATEADOR NO HACE SWING (TAKE) ---
    if swing_type == SwingType.TAKE:
        return _calculate_take_outcome(take_bias, ctl, vis, zone_matched, take_floor, _trace)

    # --- FASE 2/3: SWING → whiff / foul / bola en juego ---
    return _calculate_contact_outcome(
        foul_chance, swing_type, con, pwr, vel, mov, zone_matched, pitch_matched, stuff,
        _trace, matchup_modifiers,
    )


def _calculate_take_outcome(
    take_bias: float, ctl: float, vis: float, zone_matched: bool, take_floor: float,
    _trace: dict | None = None,
) -> PlayResult:
    """FASE 1 — TAKE: strike cantado vs bola (002C-B: take_bias LAB, CLAMP-001)."""
    strike_prob = _take_strike_probability(take_bias, ctl, vis, zone_matched, take_floor)
    if _trace is not None:
        _trace["distribution"] = {
            Event.STRIKE_LOOKING.value: strike_prob,
            Event.BALL.value: 1.0 - strike_prob,
        }
    draw = random.random()
    if _trace is not None:
        _trace["draws"] = [{"step": "take", "value": draw, "strike_prob": strike_prob}]
        _trace["rng_value"] = draw
    if draw < strike_prob:
        return PlayResult(Event.STRIKE_LOOKING, "Lanzamiento en la zona. ¡Strike cantado!")
    return PlayResult(Event.BALL, "Lanzamiento fuera de la zona. ¡Bola!")


def _calculate_contact_outcome(
    foul_chance: float,
    swing_type: SwingType,
    con: float,
    pwr: float,
    vel: float,
    mov: float,
    zone_matched: bool,
    pitch_matched: bool,
    effective_stuff: float = STUFF_BASELINE,
    _trace: dict | None = None,
    matchup_modifiers: MatchupModifiers | None = None,
) -> PlayResult:
    """FASE 2/3 — SWING: whiff → foul (002C-C) → BABIP.

    ``effective_stuff`` es el Stuff YA fatigado. Stuff sólo actúa sobre el
    power_score (BABIP): no toca el whiff ni la disciplina, que es exactamente
    el aislamiento de mecanismo que 003B fijó al elegir el brazo S2 y que el
    contrato T7 vuelve a verificar.

    P5-A: cuando recibe ``_trace``, primero deriva la distribución final ex-ante
    (pura, sin consumo de RNG) y luego ejecuta LOS MISMOS draws en el MISMO
    orden que la ruta sin trace (uniform whiff, random foul siempre evaluado,
    uniform babip). ``rng_value`` es el draw decisivo normalizado a [0,1).
    """
    # Base Whiff%: 22% para un duelo neutro (70 vs 70); MLB 2026: 25.1%
    # Un picheo con alto movimiento (ej. Slider/Sweeper de 95 MOV) incrementa el whiff%
    whiff_base = WHIFF_BASE + (vel * 0.25 + mov * 0.25) - (con * 0.35)

    if zone_matched:
        whiff_base -= 10.0
    if pitch_matched:
        whiff_base -= 8.0

    if swing_type == SwingType.POWER:
        # Más jonrones a cambio de más abanicados, sin que convenga siempre.
        whiff_base += POWER_SWING_WHIFF
        pwr *= POWER_SWING_MULTIPLIER

    matchup_power = 0.0
    if matchup_modifiers:
        whiff_base += matchup_modifiers["whiff_points"]
        matchup_power = matchup_modifiers["power_points"]

    whiff_chance = max(5.0, min(65.0, whiff_base))

    # --- Distribución final ex-ante (P5-A, pura; no consume RNG) ---
    if _trace is not None:
        foul_effective = _contact_foul_probability(foul_chance, zone_matched, pitch_matched)
        whiff_prob = whiff_chance / 100.0
        bip_total = (1.0 - whiff_prob) * (1.0 - foul_effective)
        bip_base = (
            (pwr - POWER_BASELINE) * POWER_WEIGHT
            + (15.0 if (zone_matched and pitch_matched) else 0.0)
            + stuff_power_suppression(effective_stuff)
            + matchup_power
        )
        distribution: dict = {
            Event.STRIKE_SWINGING.value: whiff_prob,
            Event.FOUL.value: (1.0 - whiff_prob) * foul_effective,
        }
        for event_key, frac in _bip_class_distribution(bip_base, bip_base + 100.0).items():
            distribution[event_key] = bip_total * frac
        _trace["distribution"] = distribution
        _trace["draws"] = []

    # Evaluación de contacto
    whiff_draw = random.uniform(0, 100)
    if _trace is not None:
        _trace["draws"].append({"step": "whiff", "value": whiff_draw, "threshold": whiff_chance})
    if whiff_draw < whiff_chance:
        if _trace is not None:
            _trace["rng_value"] = whiff_draw / 100.0
        return PlayResult(Event.STRIKE_SWINGING, "Swing abanicado. ¡Strike!")

    # De los contactos que no abanican, ~53% son Fouls (002E-4: foul_chance LAB
    # ahora en fracción 0–1). El draw se evalúa SIEMPRE (orden de RNG preservado);
    # acertar zona + tipo deja la probabilidad en 0 → contacto limpio garantizado.
    foul_draw = random.random()
    if _trace is not None:
        foul_effective = _contact_foul_probability(foul_chance, zone_matched, pitch_matched)
        _trace["draws"].append({"step": "foul", "value": foul_draw, "threshold": foul_effective})
    if foul_draw < _contact_foul_probability(foul_chance, zone_matched, pitch_matched):
        if _trace is not None:
            _trace["rng_value"] = foul_draw
        return PlayResult(Event.FOUL, "Batazo de foul.")

    # --- BOLA PUESTA EN JUEGO (BABIP MLB REAL) ---
    babip_draw = random.uniform(0, 100)
    if _trace is not None:
        _trace["draws"].append({"step": "babip", "value": babip_draw})
        _trace["rng_value"] = babip_draw / 100.0

    power_score = (pwr - POWER_BASELINE) * POWER_WEIGHT + babip_draw

    if zone_matched and pitch_matched:
        power_score += 15.0

    # --- Stuff: contact-quality suppression (GAMEPLAY-ENGINE-003B, k=.30) ---
    # El punto de inserción NO es arbitrario: es el último antes de los umbrales,
    # y es donde el LAB lo tenía. Move el offset antes o después del bono de
    # zona+pitch y las dos rutas dejan de ser comparables (y la comparación es
    # justo el contrato S1). Stuff alto resta poder; Stuff bajo lo suma.
    power_score += stuff_power_suppression(effective_stuff)
    power_score += matchup_power

    if power_score > HOME_RUN_ABOVE:
        return PlayResult(Event.HOME_RUN, "¡Enorme batazo por todo el jardín central! ¡HOME RUN!")
    elif power_score > TRIPLE_ABOVE:
        return PlayResult(Event.HIT_3B, "¡Batazo pegado a la barda! El corredor llega a tercera base. ¡Triple!")
    elif power_score > DOUBLE_ABOVE:
        return PlayResult(Event.HIT_2B, "Batazo profundo contra la barda. Doble base.")
    elif power_score > SINGLE_ABOVE:
        return PlayResult(Event.HIT_1B, "Contacto limpio sobre el cuadro. Hit sencillo.")
    elif power_score > GROUND_OUT_ABOVE:
        return PlayResult(Event.OUT_GROUND, "Roletazo suave al cuadro para out.")
    else:
        return PlayResult(Event.OUT_FLY, "Elevado de rutina atrapado en el jardín.")


def _take_strike_probability(take_bias: float, ctl: float, vis: float,
                             zone_matched: bool, take_floor: float) -> float:
    """Probabilidad de strike en TAKE (pura; clamp [piso, techo] 002E-4)."""
    strike_chance = (
        take_bias
        + (ctl - 50) * CONTROL_TAKE_WEIGHT
        - (vis - 50) * VISION_TAKE_WEIGHT
    )
    if zone_matched:
        strike_chance -= _ZONE_MATCH_BONUS  # Bono por anticipar la zona correcta
    return max(take_floor, min(TAKE_STRIKE_CHANCE_CEILING, strike_chance))


def _contact_foul_probability(foul_chance: float, zone_matched: bool, pitch_matched: bool) -> float:
    """Probabilidad de FOUL sobre un contacto no-limpio (fracción 0–1, pura)."""
    if zone_matched and pitch_matched:
        return 0.0
    return foul_chance


def _bip_class_distribution(lo: float, hi: float) -> dict[str, float]:
    """Distribución analítica de las clases de bola en juego: P(power_score).

    ``power_score ~ Uniform(lo, hi)`` con ``hi = lo + 100`` (el draw babip
    aporta ``random.uniform(0, 100)`` y el resto son constantes: bono de zona
    + tipo y supresión de Stuff, ambos ya incluidos en ``lo``).

    Usa los mismos umbrales que los ``elif`` de ``_calculate_contact_outcome``.
    Son seis clases que particionan toda la recta real,
    por lo que la suma es exactamente 1.0; las fronteras son de medida cero
    en una distribución continua y no cambian la suma.

    Es PURA (sin RNG): devuelve lo que el engine sabía antes de sacar el draw.
    """
    def _span(lower: float, upper: float) -> float:
        if hi < lower or lo > upper:
            return 0.0
        return max(0.0, min(hi, upper) - max(lo, lower))

    classes: dict[str, float] = {
        Event.HOME_RUN.value: _span(HOME_RUN_ABOVE, float("inf")),
        Event.HIT_3B.value: _span(TRIPLE_ABOVE, HOME_RUN_ABOVE),
        Event.HIT_2B.value: _span(DOUBLE_ABOVE, TRIPLE_ABOVE),
        Event.HIT_1B.value: _span(SINGLE_ABOVE, DOUBLE_ABOVE),
        Event.OUT_GROUND.value: _span(GROUND_OUT_ABOVE, SINGLE_ABOVE),
        Event.OUT_FLY.value: _span(float("-inf"), GROUND_OUT_ABOVE),
    }
    width = hi - lo
    return {event_key: span / width for event_key, span in classes.items()}
