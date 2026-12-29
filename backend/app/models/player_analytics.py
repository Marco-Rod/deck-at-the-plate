"""
Modelos ANALYTICS: perfiles derivados del Matchup Engine V1
===========================================================
Estructura:
    Baseline       → BatterSeasonStats, PitcherSeasonStats
    Zona + familia → BatterZoneProfile, PitcherZoneProfile
    Familia        → BatterPitchFamilyProfile
    Arsenal        → PitcherPitchProfile
    Handedness     → BatterHandednessSplit, PitcherHandednessSplit
    Head-to-Head   → BatterPitcherMatchup

Reglas (ver referencias/nuevos_modelos.docx):
    - Los perfiles se derivan de raw; el engine NUNCA consulta RawPitchEvent.
    - Las tasas conservan SIEMPRE su denominador (pitches, swings, PA, BIP...).
    - Deben generarse niveles ALL además de los específicos para permitir
      fallback sin queries complejas.
    - Rates: Numeric(7,6) en rango 0..1. Métricas AVG/wOBA: Numeric(6,5).
"""
import uuid

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    SmallInteger,
    String,
    UniqueConstraint,
)
from app.database import Base
from app.core.enums import (
    BatterSide,
    PitchFamily,
    PitchFamilySplit,
    SplitHand,
    ThrowHand,
    enum_values,
)
from app.core.time import utcnow


def _new_id() -> str:
    return str(uuid.uuid4())


class BatterSeasonStats(Base):
    """Baseline ofensivo de un PlayerSeason. Una fila por snapshot (1:1)."""

    __tablename__ = "batter_season_stats"
    __table_args__ = (
        UniqueConstraint("player_season_id", name="uq_batter_season_stats_player_season"),
        CheckConstraint("pa >= 0 AND ab >= 0", name="ck_batter_season_stats_pa_ab"),
        CheckConstraint("hits >= 0", name="ck_batter_season_stats_hits"),
        CheckConstraint("hard_hit_rate >= 0 AND hard_hit_rate <= 1", name="ck_batter_season_stats_hhr"),
        CheckConstraint("barrel_rate >= 0 AND barrel_rate <= 1", name="ck_batter_season_stats_barrel"),
        CheckConstraint("swing_rate >= 0 AND swing_rate <= 1", name="ck_batter_season_stats_swing_rate"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_batter_season_stats_whiff_rate"),
        CheckConstraint("contact_rate >= 0 AND contact_rate <= 1", name="ck_batter_season_stats_contact_rate"),
        CheckConstraint("chase_rate >= 0 AND chase_rate <= 1", name="ck_batter_season_stats_chase_rate"),
        CheckConstraint("chases >= 0 AND chase_opportunities >= 0 AND chases <= chase_opportunities", name="ck_batter_season_stats_chase_counts"),
        CheckConstraint("chase_opportunities <= pitches_seen", name="ck_batter_season_stats_chase_opportunities"),
        CheckConstraint("hard_hits >= 0 AND hard_hit_opportunities >= 0 AND hard_hits <= hard_hit_opportunities", name="ck_batter_season_stats_hard_hit_counts"),
        CheckConstraint("hard_hit_opportunities <= balls_in_play", name="ck_batter_season_stats_hard_hit_opportunities"),
        CheckConstraint("barrels >= 0 AND barrel_opportunities >= 0 AND barrels <= barrel_opportunities", name="ck_batter_season_stats_barrel_counts"),
        CheckConstraint("barrel_opportunities <= balls_in_play", name="ck_batter_season_stats_barrel_opportunities"),
        CheckConstraint("zone_swing_rate >= 0 AND zone_swing_rate <= 1", name="ck_batter_season_stats_zone_swing_rate"),
        CheckConstraint("zone_contact_rate >= 0 AND zone_contact_rate <= 1", name="ck_batter_season_stats_zone_contact_rate"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    pa = Column(Integer, nullable=False, default=0)
    ab = Column(Integer, nullable=False, default=0)
    hits = Column(Integer, nullable=False, default=0)
    singles = Column(Integer, nullable=False, default=0)
    doubles = Column(Integer, nullable=False, default=0)
    triples = Column(Integer, nullable=False, default=0)
    home_runs = Column(Integer, nullable=False, default=0)
    walks = Column(Integer, nullable=False, default=0)
    strikeouts = Column(Integer, nullable=False, default=0)
    pitches_seen = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    balls_in_play = Column(Integer, nullable=False, default=0)
    chases = Column(Integer, nullable=False, default=0)
    chase_opportunities = Column(Integer, nullable=False, default=0)
    hard_hits = Column(Integer, nullable=False, default=0)
    hard_hit_opportunities = Column(Integer, nullable=False, default=0)
    barrels = Column(Integer, nullable=False, default=0)
    barrel_opportunities = Column(Integer, nullable=False, default=0)
    avg = Column(Numeric(6, 5), nullable=True)
    obp = Column(Numeric(6, 5), nullable=True)
    slg = Column(Numeric(6, 5), nullable=True)
    ops = Column(Numeric(6, 5), nullable=True)
    woba = Column(Numeric(6, 5), nullable=True, index=True)
    xwoba = Column(Numeric(6, 5), nullable=True, index=True)
    avg_exit_velocity = Column(Numeric(6, 2), nullable=True)
    avg_launch_angle = Column(Numeric(6, 2), nullable=True)
    hard_hit_rate = Column(Numeric(7, 6), nullable=True)
    barrel_rate = Column(Numeric(7, 6), nullable=True)
    swing_rate = Column(Numeric(7, 6), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    contact_rate = Column(Numeric(7, 6), nullable=True)
    chase_rate = Column(Numeric(7, 6), nullable=True)
    zone_swing_rate = Column(Numeric(7, 6), nullable=True)
    zone_contact_rate = Column(Numeric(7, 6), nullable=True)
    # Turnos con situación conocida: bajo presión y en el resto (Clutch).
    pressure_pa = Column(Integer, nullable=False, default=0, server_default="0")
    pressure_woba = Column(Numeric(6, 5), nullable=True)
    regular_pa = Column(Integer, nullable=False, default=0, server_default="0")
    regular_woba = Column(Numeric(6, 5), nullable=True)
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class PitcherSeasonStats(Base):
    """Baseline de pitcheo de un PlayerSeason. Una fila por snapshot (1:1)."""

    __tablename__ = "pitcher_season_stats"
    __table_args__ = (
        UniqueConstraint("player_season_id", name="uq_pitcher_season_stats_player_season"),
        CheckConstraint("hard_hit_rate_allowed >= 0 AND hard_hit_rate_allowed <= 1", name="ck_pitcher_season_stats_hhr"),
        CheckConstraint("barrel_rate_allowed >= 0 AND barrel_rate_allowed <= 1", name="ck_pitcher_season_stats_barrel"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_pitcher_season_stats_whiff_rate"),
        CheckConstraint("swings >= 0 AND whiffs >= 0 AND whiffs <= swings", name="ck_pitcher_season_stats_whiff_counts"),
        CheckConstraint("swings <= pitches", name="ck_pitcher_season_stats_swings_pitches"),
        CheckConstraint("chase_rate >= 0 AND chase_rate <= 1", name="ck_pitcher_season_stats_chase_rate"),
        CheckConstraint("called_strike_rate >= 0 AND called_strike_rate <= 1", name="ck_pitcher_season_stats_called_strike_rate"),
        CheckConstraint("zone_rate >= 0 AND zone_rate <= 1", name="ck_pitcher_season_stats_zone_rate"),
        CheckConstraint("zone_pitches <= zone_opportunities", name="ck_pitcher_season_stats_zone_counts"),
        CheckConstraint("first_pitch_strike_rate >= 0 AND first_pitch_strike_rate <= 1", name="ck_pitcher_season_stats_first_pitch_strike_rate"),
        CheckConstraint("first_pitch_strikes <= first_pitch_opportunities", name="ck_pitcher_season_stats_first_pitch_counts"),
        CheckConstraint("hbp_rate >= 0 AND hbp_rate <= 1", name="ck_pitcher_season_stats_hbp_rate"),
        CheckConstraint("hit_by_pitches <= hbp_opportunities", name="ck_pitcher_season_stats_hbp_counts"),
        CheckConstraint("walk_rate >= 0 AND walk_rate <= 1", name="ck_pitcher_season_stats_walk_rate"),
        CheckConstraint("walk_opportunities = batters_faced", name="ck_pitcher_season_stats_walk_denom"),
        CheckConstraint("strikeout_rate >= 0 AND strikeout_rate <= 1", name="ck_pitcher_season_stats_strikeout_rate"),
        CheckConstraint("strikeout_opportunities = batters_faced", name="ck_pitcher_season_stats_strikeout_denom"),
        CheckConstraint("hbp_opportunities = batters_faced", name="ck_pitcher_season_stats_hbp_denom"),
        CheckConstraint("csw_rate >= 0 AND csw_rate <= 1", name="ck_pitcher_season_stats_csw_rate"),
        CheckConstraint("csw = called_strikes + whiffs", name="ck_pitcher_season_stats_csw_numerator"),
        CheckConstraint("csw_opportunities = pitches", name="ck_pitcher_season_stats_csw_denom"),
        CheckConstraint("zone_pitches >= 0 AND zone_opportunities >= 0", name="ck_pitcher_season_stats_zone_non_negative"),
        CheckConstraint("first_pitch_strikes >= 0 AND first_pitch_opportunities >= 0", name="ck_pitcher_season_stats_first_pitch_non_negative"),
        CheckConstraint("hit_by_pitches >= 0 AND hbp_opportunities >= 0", name="ck_pitcher_season_stats_hbp_non_negative"),
        CheckConstraint("walks >= 0 AND walk_opportunities >= 0", name="ck_pitcher_season_stats_walk_non_negative"),
        CheckConstraint("strikeouts >= 0 AND strikeout_opportunities >= 0", name="ck_pitcher_season_stats_strikeout_non_negative"),
        CheckConstraint("called_strikes >= 0 AND whiffs >= 0 AND csw >= 0 AND csw_opportunities >= 0", name="ck_pitcher_season_stats_csw_non_negative"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    games = Column(Integer, nullable=False, default=0)
    starts = Column(Integer, nullable=False, default=0)
    batters_faced = Column(Integer, nullable=False, default=0)
    pitches = Column(Integer, nullable=False, default=0)
    outs_recorded = Column(Integer, nullable=False, default=0)
    hits_allowed = Column(Integer, nullable=False, default=0)
    home_runs_allowed = Column(Integer, nullable=False, default=0)
    walks = Column(Integer, nullable=False, default=0)
    strikeouts = Column(Integer, nullable=False, default=0)
    zone_pitches = Column(Integer, nullable=False, default=0)
    zone_opportunities = Column(Integer, nullable=False, default=0)
    zone_rate = Column(Numeric(7, 6), nullable=True)
    first_pitch_strikes = Column(Integer, nullable=False, default=0)
    first_pitch_opportunities = Column(Integer, nullable=False, default=0)
    first_pitch_strike_rate = Column(Numeric(7, 6), nullable=True)
    hit_by_pitches = Column(Integer, nullable=False, default=0)
    hbp_opportunities = Column(Integer, nullable=False, default=0)
    hbp_rate = Column(Numeric(7, 6), nullable=True)
    walk_opportunities = Column(Integer, nullable=False, default=0)
    walk_rate = Column(Numeric(7, 6), nullable=True)
    strikeout_opportunities = Column(Integer, nullable=False, default=0)
    strikeout_rate = Column(Numeric(7, 6), nullable=True)
    called_strikes = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    csw = Column(Integer, nullable=False, default=0)
    csw_opportunities = Column(Integer, nullable=False, default=0)
    csw_rate = Column(Numeric(7, 6), nullable=True)
    era = Column(Numeric(7, 4), nullable=True)
    whip = Column(Numeric(7, 4), nullable=True)
    woba_allowed = Column(Numeric(6, 5), nullable=True, index=True)
    xwoba_allowed = Column(Numeric(6, 5), nullable=True, index=True)
    avg_velocity = Column(Numeric(5, 2), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    chase_rate = Column(Numeric(7, 6), nullable=True)
    called_strike_rate = Column(Numeric(7, 6), nullable=True)
    hard_hit_rate_allowed = Column(Numeric(7, 6), nullable=True)
    barrel_rate_allowed = Column(Numeric(7, 6), nullable=True)
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BatterZoneProfile(Base):
    """Perfil del bateador por zona 1-9, condicionado por mano y familia de pitch."""

    __tablename__ = "batter_zone_profiles"
    __table_args__ = (
        UniqueConstraint(
            "player_season_id",
            "zone",
            "pitcher_hand",
            "pitch_family",
            name="uq_batter_zone_profiles_dimensions",
        ),
        CheckConstraint("zone >= 1 AND zone <= 9", name="ck_batter_zone_profiles_zone_range"),
        CheckConstraint("sample_size >= 0", name="ck_batter_zone_profiles_sample_size"),
        CheckConstraint("sample_size = pitches_seen", name="ck_batter_zone_profiles_denom"),
        CheckConstraint("contact_rate >= 0 AND contact_rate <= 1", name="ck_batter_zone_profiles_contact_rate"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_batter_zone_profiles_whiff_rate"),
        CheckConstraint("hard_hit_rate >= 0 AND hard_hit_rate <= 1", name="ck_batter_zone_profiles_hhr_rate"),
        CheckConstraint("barrel_rate >= 0 AND barrel_rate <= 1", name="ck_batter_zone_profiles_barrel_rate"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    zone = Column(SmallInteger, nullable=False, index=True)
    pitcher_hand = Column(
        Enum(SplitHand, name="sorthand", create_type=False, values_callable=enum_values), nullable=False, default=SplitHand.ALL, index=True
    )
    pitch_family = Column(
        Enum(PitchFamilySplit, name="pitchfamilysplit", create_type=False), nullable=False, default=PitchFamilySplit.ALL, index=True
    )
    pitches_seen = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    takes = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    contacts = Column(Integer, nullable=False, default=0)
    balls_in_play = Column(Integer, nullable=False, default=0)
    hits = Column(Integer, nullable=False, default=0)
    home_runs = Column(Integer, nullable=False, default=0)
    avg = Column(Numeric(6, 5), nullable=True)
    slg = Column(Numeric(6, 5), nullable=True)
    woba = Column(Numeric(6, 5), nullable=True)
    xwoba = Column(Numeric(6, 5), nullable=True)
    contact_rate = Column(Numeric(7, 6), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    hard_hit_rate = Column(Numeric(7, 6), nullable=True)
    barrel_rate = Column(Numeric(7, 6), nullable=True)
    sample_size = Column(Integer, nullable=False, default=0)  # alias V1: pitches_seen
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class PitcherZoneProfile(Base):
    """Efectividad del pitcher por zona, mano del bateador y familia de pitch."""

    __tablename__ = "pitcher_zone_profiles"
    __table_args__ = (
        UniqueConstraint(
            "player_season_id",
            "zone",
            "batter_side",
            "pitch_family",
            name="uq_pitcher_zone_profiles_dimensions",
        ),
        CheckConstraint("zone >= 1 AND zone <= 9", name="ck_pitcher_zone_profiles_zone_range"),
        CheckConstraint("sample_size >= 0", name="ck_pitcher_zone_profiles_sample_size"),
        CheckConstraint("sample_size = pitches", name="ck_pitcher_zone_profiles_denom"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_pitcher_zone_profiles_whiff_rate"),
        CheckConstraint("called_strike_rate >= 0 AND called_strike_rate <= 1", name="ck_pitcher_zone_profiles_called_strike_rate"),
        CheckConstraint("hard_hit_rate_allowed >= 0 AND hard_hit_rate_allowed <= 1", name="ck_pitcher_zone_profiles_hhr_rate"),
        CheckConstraint("barrel_rate_allowed >= 0 AND barrel_rate_allowed <= 1", name="ck_pitcher_zone_profiles_barrel_rate"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    zone = Column(SmallInteger, nullable=False, index=True)
    batter_side = Column(
        Enum(SplitHand, name="sorthand", create_type=False, values_callable=enum_values), nullable=False, default=SplitHand.ALL, index=True
    )
    pitch_family = Column(
        Enum(PitchFamilySplit, name="pitchfamilysplit", create_type=False), nullable=False, default=PitchFamilySplit.ALL, index=True
    )
    pitches = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    takes = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    called_strikes = Column(Integer, nullable=False, default=0)
    balls_in_play = Column(Integer, nullable=False, default=0)
    hits_allowed = Column(Integer, nullable=False, default=0)
    home_runs_allowed = Column(Integer, nullable=False, default=0)
    woba_allowed = Column(Numeric(6, 5), nullable=True)
    xwoba_allowed = Column(Numeric(6, 5), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    called_strike_rate = Column(Numeric(7, 6), nullable=True)
    hard_hit_rate_allowed = Column(Numeric(7, 6), nullable=True)
    barrel_rate_allowed = Column(Numeric(7, 6), nullable=True)
    sample_size = Column(Integer, nullable=False, default=0)  # alias V1: pitches
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BatterPitchFamilyProfile(Base):
    """Resumen del bateador contra cada familia. Fallback cuando zona+familia tiene poca muestra."""

    __tablename__ = "batter_pitch_family_profiles"
    __table_args__ = (
        UniqueConstraint(
            "player_season_id", "pitch_family", "pitcher_hand",
            name="uq_batter_pitch_family_profiles_dimensions",
        ),
        CheckConstraint("sample_size >= 0", name="ck_batter_pitch_family_profiles_sample_size"),
        CheckConstraint("sample_size = pitches_seen", name="ck_batter_pitch_family_profiles_denom"),
        CheckConstraint("contact_rate >= 0 AND contact_rate <= 1", name="ck_batter_pitch_family_profiles_contact_rate"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_batter_pitch_family_profiles_whiff_rate"),
        CheckConstraint("hard_hit_rate >= 0 AND hard_hit_rate <= 1", name="ck_batter_pitch_family_profiles_hhr_rate"),
        CheckConstraint("barrel_rate >= 0 AND barrel_rate <= 1", name="ck_batter_pitch_family_profiles_barrel_rate"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    pitch_family = Column(
        Enum(PitchFamily, name="pitchfamily", create_type=False), nullable=False, index=True
    )
    pitcher_hand = Column(
        Enum(SplitHand, name="sorthand", create_type=False, values_callable=enum_values), nullable=False, default=SplitHand.ALL, index=True
    )
    pitches_seen = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    balls_in_play = Column(Integer, nullable=False, default=0)
    hits = Column(Integer, nullable=False, default=0)
    home_runs = Column(Integer, nullable=False, default=0)
    woba = Column(Numeric(6, 5), nullable=True)
    xwoba = Column(Numeric(6, 5), nullable=True)
    contact_rate = Column(Numeric(7, 6), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    hard_hit_rate = Column(Numeric(7, 6), nullable=True)
    barrel_rate = Column(Numeric(7, 6), nullable=True)
    sample_size = Column(Integer, nullable=False, default=0)  # pitches_seen
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class PitcherPitchProfile(Base):
    """Estadística real por lanzamiento; pfx se conserva en pies Statcast SOURCE."""

    __tablename__ = "pitcher_pitch_profiles"
    __table_args__ = (
        UniqueConstraint(
            "player_season_id", "pitch_type", "batter_side",
            name="uq_pitcher_pitch_profiles_dimensions",
        ),
        CheckConstraint("pitch_count >= 0", name="ck_pitcher_pitch_profiles_pitch_count"),
        CheckConstraint("usage_rate >= 0 AND usage_rate <= 1", name="ck_pitcher_pitch_profiles_usage"),
        CheckConstraint("sample_size >= 0", name="ck_pitcher_pitch_profiles_sample_size"),
        CheckConstraint("sample_size = pitch_count", name="ck_pitcher_pitch_profiles_denom"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_pitcher_pitch_profiles_whiff_rate"),
        CheckConstraint("chase_rate >= 0 AND chase_rate <= 1", name="ck_pitcher_pitch_profiles_chase_rate"),
        CheckConstraint("called_strike_rate >= 0 AND called_strike_rate <= 1", name="ck_pitcher_pitch_profiles_called_strike_rate"),
        CheckConstraint("hard_hit_rate_allowed >= 0 AND hard_hit_rate_allowed <= 1", name="ck_pitcher_pitch_profiles_hhr_rate"),
        CheckConstraint("barrel_rate_allowed >= 0 AND barrel_rate_allowed <= 1", name="ck_pitcher_pitch_profiles_barrel_rate"),
        CheckConstraint("avg_pfx_x >= -10 AND avg_pfx_x <= 10", name="ck_pitcher_pitch_profiles_pfx_x"),
        CheckConstraint("avg_pfx_z >= -10 AND avg_pfx_z <= 10", name="ck_pitcher_pitch_profiles_pfx_z"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    pitch_type = Column(String(12), nullable=False, index=True)
    pitch_family = Column(
        Enum(PitchFamily, name="pitchfamily", create_type=False), nullable=False, index=True
    )
    batter_side = Column(
        Enum(SplitHand, name="sorthand", create_type=False, values_callable=enum_values), nullable=False, default=SplitHand.ALL, index=True
    )
    pitch_count = Column(Integer, nullable=False, default=0)
    sample_size = Column(Integer, nullable=False, default=0)  # alias V1: pitch_count
    usage_rate = Column(Numeric(7, 6), nullable=True)
    avg_velocity = Column(Numeric(5, 2), nullable=True)
    max_velocity = Column(Numeric(5, 2), nullable=True)
    avg_spin_rate = Column(Numeric(7, 2), nullable=True)
    # Unidad canónica de Analytics para esta fase: pies, tal como llega de
    # Statcast. Cualquier presentación en pulgadas debe multiplicar por 12.
    avg_pfx_x = Column(Numeric(7, 4), nullable=True, comment="Statcast pfx_x promedio, en pies")
    avg_pfx_z = Column(Numeric(7, 4), nullable=True, comment="Statcast pfx_z promedio, en pies")
    avg_extension = Column(Numeric(5, 2), nullable=True)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    called_strikes = Column(Integer, nullable=False, default=0)
    balls_in_play = Column(Integer, nullable=False, default=0)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    chase_rate = Column(Numeric(7, 6), nullable=True)
    called_strike_rate = Column(Numeric(7, 6), nullable=True)
    woba_allowed = Column(Numeric(6, 5), nullable=True)
    xwoba_allowed = Column(Numeric(6, 5), nullable=True)
    hard_hit_rate_allowed = Column(Numeric(7, 6), nullable=True)
    barrel_rate_allowed = Column(Numeric(7, 6), nullable=True)
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BatterHandednessSplit(Base):
    """Resumen del bateador vs pitcher L/R."""

    __tablename__ = "batter_handedness_splits"
    __table_args__ = (
        UniqueConstraint("player_season_id", "pitcher_hand", name="uq_batter_handedness_splits_hand"),
        CheckConstraint("hard_hit_rate >= 0 AND hard_hit_rate <= 1", name="ck_batter_handedness_splits_hhr"),
        CheckConstraint("sample_size >= 0", name="ck_batter_handedness_splits_sample_size"),
        CheckConstraint("sample_size = pa", name="ck_batter_handedness_splits_denom"),
        CheckConstraint("contact_rate >= 0 AND contact_rate <= 1", name="ck_batter_handedness_splits_contact_rate"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_batter_handedness_splits_whiff_rate"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    pitcher_hand = Column(
        Enum(ThrowHand, name="throwhand", create_type=False, values_callable=enum_values), nullable=False, index=True
    )
    pa = Column(Integer, nullable=False, default=0)
    sample_size = Column(Integer, nullable=False, default=0)  # alias V1: pa
    pitches_seen = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    hits = Column(Integer, nullable=False, default=0)
    home_runs = Column(Integer, nullable=False, default=0)
    walks = Column(Integer, nullable=False, default=0)
    strikeouts = Column(Integer, nullable=False, default=0)
    avg = Column(Numeric(6, 5), nullable=True)
    slg = Column(Numeric(6, 5), nullable=True)
    woba = Column(Numeric(6, 5), nullable=True)
    xwoba = Column(Numeric(6, 5), nullable=True)
    contact_rate = Column(Numeric(7, 6), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    hard_hit_rate = Column(Numeric(7, 6), nullable=True)
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class PitcherHandednessSplit(Base):
    """Resumen del pitcher vs bateador L/R (side efectivo observado)."""

    __tablename__ = "pitcher_handedness_splits"
    __table_args__ = (
        UniqueConstraint("player_season_id", "batter_side", name="uq_pitcher_handedness_splits_side"),
        CheckConstraint("whiff_rate >= 0 AND whiff_rate <= 1", name="ck_pitcher_handedness_splits_whiff"),
        CheckConstraint("hard_hit_rate_allowed >= 0 AND hard_hit_rate_allowed <= 1", name="ck_pitcher_handedness_splits_hhr"),
        CheckConstraint("sample_size >= 0", name="ck_pitcher_handedness_splits_sample_size"),
        CheckConstraint("sample_size = batters_faced", name="ck_pitcher_handedness_splits_denom"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    player_season_id = Column(
        String(36), ForeignKey("player_seasons.id"), nullable=False, index=True
    )
    batter_side = Column(
        Enum(BatterSide, name="batter_side_enum", create_type=False, values_callable=enum_values), nullable=False, index=True
    )
    batters_faced = Column(Integer, nullable=False, default=0)
    sample_size = Column(Integer, nullable=False, default=0)  # alias V1: batters_faced
    pitches = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    hits_allowed = Column(Integer, nullable=False, default=0)
    home_runs_allowed = Column(Integer, nullable=False, default=0)
    walks = Column(Integer, nullable=False, default=0)
    strikeouts = Column(Integer, nullable=False, default=0)
    woba_allowed = Column(Numeric(6, 5), nullable=True)
    xwoba_allowed = Column(Numeric(6, 5), nullable=True)
    whiff_rate = Column(Numeric(7, 6), nullable=True)
    hard_hit_rate_allowed = Column(Numeric(7, 6), nullable=True)
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class BatterPitcherMatchup(Base):
    """Historial agregado entre dos jugadores reales.

    Señal contextual, NUNCA sustituto del perfil global: el engine pondera su
    importancia por sample_size. Puede faltar sin provocar error.
    """

    __tablename__ = "batter_pitcher_matchups"
    __table_args__ = (
        UniqueConstraint(
            "batter_id", "pitcher_id", "season_start", "season_end", "data_end_date",
            name="uq_batter_pitcher_matchups_window",
        ),
        CheckConstraint("hard_hit_rate >= 0 AND hard_hit_rate <= 1", name="ck_batter_pitcher_matchups_hhr"),
        CheckConstraint("sample_size >= 0", name="ck_batter_pitcher_matchups_sample_size"),
        CheckConstraint("sample_size = plate_appearances", name="ck_batter_pitcher_matchups_denom"),
    )

    id = Column(String(36), primary_key=True, default=_new_id)
    batter_id = Column(String(36), ForeignKey("players.id"), nullable=False, index=True)
    pitcher_id = Column(String(36), ForeignKey("players.id"), nullable=False, index=True)
    season_start = Column(SmallInteger, nullable=False, index=True)
    season_end = Column(SmallInteger, nullable=False, index=True)
    data_end_date = Column(Date, nullable=False, index=True)
    plate_appearances = Column(Integer, nullable=False, default=0)
    at_bats = Column(Integer, nullable=False, default=0)
    pitches = Column(Integer, nullable=False, default=0)
    hits = Column(Integer, nullable=False, default=0)
    singles = Column(Integer, nullable=False, default=0)
    doubles = Column(Integer, nullable=False, default=0)
    triples = Column(Integer, nullable=False, default=0)
    home_runs = Column(Integer, nullable=False, default=0)
    walks = Column(Integer, nullable=False, default=0)
    strikeouts = Column(Integer, nullable=False, default=0)
    swings = Column(Integer, nullable=False, default=0)
    whiffs = Column(Integer, nullable=False, default=0)
    avg = Column(Numeric(6, 5), nullable=True)
    slg = Column(Numeric(6, 5), nullable=True)
    woba = Column(Numeric(6, 5), nullable=True)
    xwoba = Column(Numeric(6, 5), nullable=True)
    hard_hit_rate = Column(Numeric(7, 6), nullable=True)
    sample_size = Column(Integer, nullable=False, default=0)  # convención V1: plate_appearances
    calculated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
