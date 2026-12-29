"""Clutch de bateador para ratings-2.0: rendimiento bajo presión vs. lo normal.

Compara el wOBA del jugador en situaciones de presión con su propio wOBA en el
resto de los turnos, así que no premia dos veces al que siempre batea bien. La
diferencia se acerca al promedio de la liga cuando hay pocos turnos.
"""

from dataclasses import dataclass
from datetime import date

from sqlalchemy.orm import Session

from app.models import BatterSeasonStats, LeagueMetricDistribution, Player, PlayerSeason
from etl.config.league_distributions import BATTER_METRICS, default_distribution_version
from etl.config.ratings_2 import (
    CLUTCH_FULL_WEIGHT_SAMPLE,
    CLUTCH_NEUTRAL_RATING,
    CLUTCH_NEUTRAL_SOURCE,
    CLUTCH_SOURCE,
    CLUTCH_STABILIZATION,
    RATING_MODEL_VERSION,
)
from etl.services.percentiles import distribution_percentile_rank, percentile_rating


CLUTCH_METRIC = "clutch_woba_diff"


@dataclass(frozen=True)
class BatterClutchRating:
    rating: int
    source: str
    sample_size: int
    model_version: str
    distribution_id: str | None = None
    observed: float | None = None
    league_baseline: float | None = None
    shrinkage_weight: float | None = None
    adjusted: float | None = None
    percentile: float | None = None


def clutch_woba_diff(row: BatterSeasonStats) -> float | None:
    """wOBA bajo presión menos wOBA normal; None si falta alguno de los dos."""
    if row.pressure_woba is None or row.regular_woba is None:
        return None
    return float(row.pressure_woba) - float(row.regular_woba)


def clutch_weight(sample_size: int) -> float:
    """Cuánto pesa lo observado frente al promedio de la liga (0..1)."""
    shrinkage = sample_size / (sample_size + CLUTCH_STABILIZATION)
    return shrinkage * min(1.0, sample_size / CLUTCH_FULL_WEIGHT_SAMPLE)


def neutral_batter_clutch(sample_size: int = 0) -> BatterClutchRating:
    return BatterClutchRating(
        rating=CLUTCH_NEUTRAL_RATING,
        source=CLUTCH_NEUTRAL_SOURCE,
        sample_size=sample_size,
        model_version=RATING_MODEL_VERSION,
    )


def calculate_batter_clutch(
    db: Session,
    *,
    mlb_id: int,
    season: int,
    data_start_date: date,
    data_end_date: date,
    distribution_version: str | None = None,
) -> BatterClutchRating:
    """Nunca devuelve un rating ausente: sin datos usa el neutral.

    Un Clutch None dejaría al bateador fuera del catálogo por una estadística
    que muchos jugadores todavía no acumulan.
    """
    batter = (
        db.query(BatterSeasonStats)
        .join(PlayerSeason, PlayerSeason.id == BatterSeasonStats.player_season_id)
        .join(Player, Player.id == PlayerSeason.player_id)
        .filter(
            Player.mlb_id == mlb_id,
            PlayerSeason.season == season,
            PlayerSeason.data_start_date == data_start_date,
            PlayerSeason.data_end_date == data_end_date,
        )
        .one_or_none()
    )
    if batter is None:
        raise ValueError(f"sin BatterSeasonStats para mlb_id={mlb_id} en el snapshot solicitado")

    config = BATTER_METRICS[CLUTCH_METRIC]
    sample_size = int(getattr(batter, config.sample_field))
    observed = clutch_woba_diff(batter)
    distribution = db.query(LeagueMetricDistribution).filter_by(
        season=season,
        role="BATTER",
        metric=CLUTCH_METRIC,
        pitch_type=None,
        pitch_family=None,
        distribution_version=distribution_version or default_distribution_version(),
        data_start_date=data_start_date,
        data_end_date=data_end_date,
    ).one_or_none()
    if observed is None or distribution is None:
        return neutral_batter_clutch(sample_size)

    baseline = float(distribution.league_baseline)
    weight = clutch_weight(sample_size)
    adjusted = weight * observed + (1 - weight) * baseline
    percentile = distribution_percentile_rank(
        adjusted, distribution, direction=config.direction
    )
    return BatterClutchRating(
        rating=percentile_rating(percentile),
        source=CLUTCH_SOURCE,
        sample_size=sample_size,
        model_version=RATING_MODEL_VERSION,
        distribution_id=distribution.id,
        observed=observed,
        league_baseline=baseline,
        shrinkage_weight=weight,
        adjusted=adjusted,
        percentile=percentile,
    )
