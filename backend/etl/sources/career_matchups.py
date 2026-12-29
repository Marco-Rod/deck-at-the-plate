"""Historial de carrera pitcher-bateador, agregado por Baseball Savant.

Una sola consulta por pitcher devuelve los totales de cada bateador que lo ha
enfrentado, así que no hace falta descargar los lanzamientos de otras temporadas.
"""

import csv
import io
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Optional

from etl.config import BASEBALL_SAVANT_BASE_URL
from etl.http.client import ExternalHttpClient
from etl.sources.statcast import STATCAST_SEARCH_CSV_PATH

# Primera temporada con datos de lanzamiento en Savant. Los pocos jugadores que
# debutaron antes pierden sólo esos turnos.
CAREER_FIRST_SEASON = 2008

REQUIRED_COLUMNS = frozenset(
    {
        "player_id", "pa", "abs", "pitches", "hits", "singles", "doubles", "triples",
        "hrs", "bb", "so", "swings", "whiffs", "ba", "slg", "woba", "xwoba",
        "hardhit_percent",
    }
)


@dataclass(frozen=True)
class CareerMatchupRecord:
    """Totales de carrera de un bateador contra un pitcher."""

    batter_mlb_id: int
    plate_appearances: int
    at_bats: int
    pitches: int
    hits: int
    singles: int
    doubles: int
    triples: int
    home_runs: int
    walks: int
    strikeouts: int
    swings: int
    whiffs: int
    avg: Optional[Decimal]
    slg: Optional[Decimal]
    woba: Optional[Decimal]
    xwoba: Optional[Decimal]
    hard_hit_rate: Optional[Decimal]


def _count(value: str | None) -> int:
    return int(value) if value else 0


def _rate(value: str | None) -> Optional[Decimal]:
    try:
        return Decimal(value) if value else None
    except InvalidOperation:
        return None


def parse_career_matchups(csv_text: str) -> list[CareerMatchupRecord]:
    """Convierte el CSV agrupado por bateador; omite a quien no completó un turno."""
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    missing = REQUIRED_COLUMNS - set(reader.fieldnames or [])
    if missing:
        raise ValueError(f"historial de carrera sin columnas {sorted(missing)}")
    records = []
    for row in reader:
        plate_appearances = _count(row["pa"])
        if plate_appearances <= 0:
            continue
        hard_hit = _rate(row["hardhit_percent"])
        records.append(
            CareerMatchupRecord(
                batter_mlb_id=int(row["player_id"]),
                plate_appearances=plate_appearances,
                at_bats=_count(row["abs"]),
                pitches=_count(row["pitches"]),
                hits=_count(row["hits"]),
                singles=_count(row["singles"]),
                doubles=_count(row["doubles"]),
                triples=_count(row["triples"]),
                home_runs=_count(row["hrs"]),
                walks=_count(row["bb"]),
                strikeouts=_count(row["so"]),
                swings=_count(row["swings"]),
                whiffs=_count(row["whiffs"]),
                avg=_rate(row["ba"]),
                slg=_rate(row["slg"]),
                woba=_rate(row["woba"]),
                xwoba=_rate(row["xwoba"]),
                hard_hit_rate=hard_hit / 100 if hard_hit is not None else None,
            )
        )
    return records


class CareerMatchupSource:
    def __init__(
        self, http: Optional[ExternalHttpClient] = None, base_url: Optional[str] = None
    ) -> None:
        self._http = http or ExternalHttpClient()
        self._base_url = (base_url or BASEBALL_SAVANT_BASE_URL).rstrip("/")

    def fetch_pitcher(self, mlb_id: int, *, date_to: date) -> list[CareerMatchupRecord]:
        """Todos los bateadores que enfrentó en temporada regular hasta ``date_to``."""
        seasons = "".join(
            f"{year}|" for year in range(date_to.year, CAREER_FIRST_SEASON - 1, -1)
        )
        response = self._http.get(
            f"{self._base_url}{STATCAST_SEARCH_CSV_PATH}",
            params={
                "hfGT": "R|",
                "hfSea": seasons,
                "game_date_lt": date_to.isoformat(),
                "player_type": "batter",
                "pitchers_lookup[]": str(mlb_id),
                "group_by": "name",
                "min_pitches": "0",
                "min_results": "0",
                "min_pas": "0",
            },
        )
        response.raise_for_status()
        return parse_career_matchups(response.text)
