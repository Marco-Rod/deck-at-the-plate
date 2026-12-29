"""Carga el historial de carrera entre los jugadores que tienen carta.

Guarda en ``batter_pitcher_matchups`` una ventana que empieza en
``CAREER_FIRST_SEASON``; las filas de una sola temporada que crea Analytics no se
tocan. Es opcional: una partida se resuelve igual si nunca se ejecuta.
"""

import logging
from dataclasses import asdict, dataclass, field
from datetime import date

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.enums import PITCHER_POSITIONS, ImportStatus
from app.core.time import utcnow
from app.models import BatterPitcherMatchup, DataImportRun, Player, PlayerCardModel
from etl.config import ETL_PIPELINE_VERSION
from etl.sources.career_matchups import CAREER_FIRST_SEASON, CareerMatchupSource

logger = logging.getLogger("etl.services.career_matchups")

SOURCE = "SAVANT_CAREER_MATCHUPS"


@dataclass
class CareerMatchupsResult:
    pitchers_selected: int = 0
    pitchers_completed: int = 0
    pairs_saved: int = 0
    plate_appearances: int = 0
    failures: list[str] = field(default_factory=list)


def _carded_players(db: Session) -> tuple[list[Player], dict[int, str]]:
    """Pitchers y bateadores (``mlb_id → player_id``) que tienen alguna carta."""
    is_pitcher = PlayerCardModel.position.in_(PITCHER_POSITIONS)
    two_way = PlayerCardModel.is_two_way.is_(True)

    def with_card(condition):
        carded = db.query(PlayerCardModel.player_id).filter(
            PlayerCardModel.player_id.isnot(None), condition
        )
        return db.query(Player).filter(Player.id.in_(carded)).order_by(Player.mlb_id)

    pitchers = with_card(or_(is_pitcher, two_way)).all()
    batters = with_card(or_(~is_pitcher, two_way)).all()
    return pitchers, {player.mlb_id: player.id for player in batters}


def import_career_matchups(
    db: Session, source: CareerMatchupSource, *, as_of_date: date
) -> CareerMatchupsResult:
    """Reemplaza el historial de carrera de cada pitcher con carta.

    Cada pitcher se confirma por separado: si uno falla, los demás quedan
    guardados y ese conserva su historial anterior.
    """
    pitchers, batter_ids = _carded_players(db)
    result = CareerMatchupsResult(pitchers_selected=len(pitchers))
    run = DataImportRun(
        source=SOURCE,
        pipeline_version=ETL_PIPELINE_VERSION,
        season=as_of_date.year,
        date_from=date(CAREER_FIRST_SEASON, 1, 1),
        date_to=as_of_date,
        status=ImportStatus.RUNNING,
    )
    db.add(run)
    db.commit()
    run_id = run.id

    for position, (pitcher_id, mlb_id) in enumerate(
        [(pitcher.id, pitcher.mlb_id) for pitcher in pitchers], start=1
    ):
        try:
            records = [
                record
                for record in source.fetch_pitcher(mlb_id, date_to=as_of_date)
                if record.batter_mlb_id in batter_ids
            ]
            db.query(BatterPitcherMatchup).filter(
                BatterPitcherMatchup.pitcher_id == pitcher_id,
                BatterPitcherMatchup.season_start == CAREER_FIRST_SEASON,
            ).delete(synchronize_session=False)
            for record in records:
                values = asdict(record)
                db.add(
                    BatterPitcherMatchup(
                        batter_id=batter_ids[values.pop("batter_mlb_id")],
                        pitcher_id=pitcher_id,
                        season_start=CAREER_FIRST_SEASON,
                        season_end=as_of_date.year,
                        data_end_date=as_of_date,
                        sample_size=record.plate_appearances,
                        **values,
                    )
                )
            db.commit()
        except Exception as exc:
            db.rollback()
            result.failures.append(f"{mlb_id}: {str(exc)[:300]}")
            logger.warning("historial de carrera falló mlb_id=%s error=%s", mlb_id, exc)
            continue
        result.pitchers_completed += 1
        result.pairs_saved += len(records)
        result.plate_appearances += sum(r.plate_appearances for r in records)
        if position % 25 == 0:
            logger.info("historial de carrera: %s de %s pitchers", position, len(pitchers))

    run = db.get(DataImportRun, run_id)
    run.status = ImportStatus.FAILED if result.failures else ImportStatus.SUCCESS
    run.rows_inserted = result.pairs_saved
    run.error_summary = "\n".join(result.failures)[:2000] or None
    run.finished_at = utcnow()
    db.commit()
    return result
