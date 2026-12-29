"""Importación del historial de carrera pitcher-bateador."""

import csv
import io
from datetime import date

import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import BatterPitcherMatchup, DataImportRun, Player, PlayerCardModel
from etl.cli import _build_parser
from etl.http.client import ExternalHttpClient
from etl.services.career_matchups import import_career_matchups
from etl.sources.career_matchups import (
    CAREER_FIRST_SEASON,
    CareerMatchupSource,
    parse_career_matchups,
)

AS_OF = date(2026, 9, 27)

# Fila real de Savant: Aaron Judge contra Kevin Gausman, 2016-2026.
JUDGE = {
    "player_id": "592450", "pa": "61", "abs": "48", "pitches": "250", "hits": "17",
    "singles": "8", "doubles": "3", "triples": "0", "hrs": "6", "bb": "11", "so": "19",
    "swings": "99", "whiffs": "39", "ba": "0.354", "slg": "0.792", "woba": "0.52",
    "xwoba": "0.548", "hardhit_percent": "68.96551724137932",
}


def _csv(*rows):
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=list(JUDGE))
    writer.writeheader()
    writer.writerows(rows)
    return "\ufeff" + out.getvalue()


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _card(db, mlb_id, position, *, two_way=False):
    player = Player(mlb_id=mlb_id, full_name=str(mlb_id))
    db.add(player)
    db.flush()
    db.add(PlayerCardModel(
        id=f"card-{mlb_id}", name=str(mlb_id), position=position, overall=70,
        is_two_way=two_way, player_id=player.id, card_edition_id="edition",
    ))
    db.commit()
    return player


def _source(responses):
    """Savant simulado: ``mlb_id → CSV`` o código de error; guarda las consultas."""
    requests = []

    def handler(request):
        requests.append(request)
        body = responses[request.url.params["pitchers_lookup[]"]]
        return httpx.Response(body) if isinstance(body, int) else httpx.Response(200, text=body)

    http = ExternalHttpClient(transport=httpx.MockTransport(handler), max_retries=0)
    return CareerMatchupSource(http), requests


def test_parser_lee_totales_y_omite_turnos_incompletos():
    incomplete = {**dict.fromkeys(JUDGE, ""), "player_id": "570632", "pitches": "1"}
    [record] = parse_career_matchups(_csv(JUDGE, incomplete))
    assert (record.batter_mlb_id, record.plate_appearances, record.home_runs) == (592450, 61, 6)
    assert float(record.hard_hit_rate) == pytest.approx(0.689655, abs=1e-6)


def test_parser_rechaza_una_respuesta_sin_columnas():
    with pytest.raises(ValueError, match="sin columnas"):
        parse_career_matchups("<html>error</html>")


def test_guarda_solo_pares_con_carta_y_consulta_toda_la_carrera(db):
    pitcher, judge = _card(db, 592332, "SP"), _card(db, 592450, "RF")
    source, requests = _source({"592332": _csv(JUDGE, {**JUDGE, "player_id": "1"})})

    result = import_career_matchups(db, source, as_of_date=AS_OF)

    assert (result.pitchers_completed, result.pairs_saved, result.failures) == (1, 1, [])
    row = db.query(BatterPitcherMatchup).one()
    assert (row.batter_id, row.pitcher_id) == (judge.id, pitcher.id)
    assert (row.season_start, row.season_end, row.data_end_date) == (2008, 2026, AS_OF)
    assert row.sample_size == row.plate_appearances == 61
    params = requests[0].url.params
    assert params["hfSea"].startswith("2026|2025|") and params["hfSea"].endswith("|2008|")
    assert (params["hfGT"], params["game_date_lt"]) == ("R|", "2026-09-27")


def test_repetir_reemplaza_la_carrera_sin_tocar_la_temporada(db):
    pitcher, judge = _card(db, 592332, "SP"), _card(db, 592450, "RF")
    db.add(BatterPitcherMatchup(
        batter_id=judge.id, pitcher_id=pitcher.id, season_start=2026, season_end=2026,
        data_end_date=AS_OF, plate_appearances=4, sample_size=4,
    ))
    db.commit()
    for pa, as_of in (("60", date(2026, 9, 1)), ("61", AS_OF)):
        source, _ = _source({"592332": _csv({**JUDGE, "pa": pa})})
        import_career_matchups(db, source, as_of_date=as_of)

    rows = {r.season_start: r.plate_appearances for r in db.query(BatterPitcherMatchup)}
    assert rows == {2026: 4, CAREER_FIRST_SEASON: 61}


def test_un_pitcher_fallido_no_detiene_a_los_demas_ni_borra_su_historial(db):
    _card(db, 100, "SP")
    _card(db, 200, "RP")
    _card(db, 592450, "RF")
    source, _ = _source({"100": _csv(JUDGE), "200": _csv(JUDGE)})
    import_career_matchups(db, source, as_of_date=AS_OF)

    source, _ = _source({"100": 500, "200": _csv({**JUDGE, "pa": "62"})})
    result = import_career_matchups(db, source, as_of_date=AS_OF)

    assert (result.pitchers_completed, len(result.failures)) == (1, 1)
    assert sorted(r.plate_appearances for r in db.query(BatterPitcherMatchup)) == [61, 62]
    assert {run.status.value for run in db.query(DataImportRun)} == {"SUCCESS", "FAILED"}


def test_jugador_de_dos_vias_cuenta_como_pitcher_y_como_bateador(db):
    ohtani = _card(db, 592450, "TWP", two_way=True)
    pitcher = _card(db, 592332, "SP")
    source, requests = _source({"592450": _csv(), "592332": _csv(JUDGE)})
    import_career_matchups(db, source, as_of_date=AS_OF)
    assert len(requests) == 2
    row = db.query(BatterPitcherMatchup).one()
    assert (row.batter_id, row.pitcher_id) == (ohtani.id, pitcher.id)


def test_cli_registra_el_comando():
    args = _build_parser().parse_args(["import-career-matchups", "--as-of", "2026-09-27"])
    assert (args.command, args.as_of_date) == ("import-career-matchups", AS_OF)
