"""Clutch situacional de batter ratings-2.0, desde el CSV hasta el rating."""

import csv
import datetime as dt
import io
from types import SimpleNamespace

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import (
    BatterSeasonStats,
    DataImportRun,
    LeagueMetricDistribution,
    Player,
    PlayerSeason,
    RawPitchEvent,
)
from etl.aggregators.metrics import BatterCounter, is_pressure_situation
from etl.config.ratings_2 import CLUTCH_NEUTRAL_SOURCE, CLUTCH_SOURCE
from etl.loaders.raw import upsert_raw_pitch_events
from etl.normalizers.raw_mapper import normalize_row
from etl.pipelines.analytics import AnalyticsPipeline
from etl.services.batter_clutch import calculate_batter_clutch, clutch_weight
from etl.services.league_distributions import build_league_distributions
from etl.sources.statcast import StatcastCSVParser


START = dt.date(2026, 4, 1)
END = dt.date(2026, 9, 2)
SNAPSHOT = {"season": 2026, "data_start_date": START, "data_end_date": END}


@pytest.fixture
def db():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _situation(inning=1, bat_score=0, fld_score=0, on_1b=None, on_2b=None, on_3b=None):
    return SimpleNamespace(
        inning=inning, bat_score=bat_score, fld_score=fld_score,
        on_1b=on_1b, on_2b=on_2b, on_3b=on_3b,
    )


@pytest.mark.parametrize(("situation", "expected"), [
    (_situation(inning=7, bat_score=1, fld_score=3), True),
    (_situation(inning=9, bat_score=5, fld_score=3), True),
    (_situation(inning=7, bat_score=0, fld_score=3), False),
    (_situation(inning=6), False),
    (_situation(inning=1, on_1b=10), False),
    (_situation(inning=1, on_2b=10), True),
    (_situation(inning=2, bat_score=0, fld_score=9, on_3b=10), True),
    (_situation(inning=9, bat_score=None), None),
    (_situation(inning=9, fld_score=None, on_2b=10), None),
    (_situation(inning=None), None),
])
def test_definicion_de_presion(situation, expected):
    assert is_pressure_situation(situation) is expected


def _pitch(at_bat, event, woba, *, pitch_number=1, **situation):
    return RawPitchEvent(
        game_pk=1, at_bat_number=at_bat, pitch_number=pitch_number, event=event,
        woba_value=woba, **{**vars(_situation()), **situation},
    )


def test_contador_separa_turnos_y_descarta_los_que_no_decide_el_bateador():
    counter = BatterCounter([
        # Sólo cuenta la situación del último lanzamiento del turno.
        _pitch(1, None, None),
        _pitch(1, "single", 0.9, pitch_number=2, on_2b=10),
        _pitch(2, "strikeout", 0, on_2b=10),
        _pitch(3, "home_run", 2.0),
        _pitch(4, "intent_walk", 0.7, on_2b=10),
        _pitch(5, "sac_bunt", 0, on_2b=10),
        _pitch(6, "caught_stealing_2b", 0),
        _pitch(7, "double", None, on_2b=10),
        _pitch(8, "double", 1.25, bat_score=None),
    ])

    assert (counter.pressure_pa, counter.pressure_woba) == (2, 0.45)
    assert (counter.regular_pa, counter.regular_woba) == (1, 2.0)
    assert counter.pa == 8


def _batter(db, mlb_id, pressure_pa, diff, *, regular=0.32):
    player = Player(mlb_id=mlb_id, full_name=f"Batter {mlb_id}")
    db.add(player)
    db.flush()
    snapshot = PlayerSeason(player_id=player.id, **SNAPSHOT)
    db.add(snapshot)
    db.flush()
    db.add(BatterSeasonStats(
        player_season_id=snapshot.id,
        pressure_pa=pressure_pa,
        pressure_woba=None if diff is None else regular + diff,
        regular_pa=300,
        regular_woba=regular,
    ))
    db.flush()


def _league(db):
    """Población simétrica: diferencias de -0.10 a +0.10 con la misma muestra."""
    for index in range(21):
        _batter(db, 1000 + index, 150, (index - 10) / 100)


def _rate(db, mlb_id):
    build_league_distributions(db, role="batter", **SNAPSHOT)
    return calculate_batter_clutch(db, mlb_id=mlb_id, **SNAPSHOT)


def test_mejorar_bajo_presion_sube_y_empeorar_baja(db):
    _league(db)
    high, middle, low = (_rate(db, mlb_id) for mlb_id in (1020, 1010, 1000))

    assert high.rating > 70 > low.rating
    assert middle.rating == 70
    assert high.source == CLUTCH_SOURCE
    assert high.shrinkage_weight == 0.5
    assert high.adjusted == pytest.approx(0.05)


def test_no_premia_al_buen_bateador_por_batear_siempre_bien(db):
    _league(db)
    _batter(db, 1, 150, 0.0, regular=0.42)
    _batter(db, 2, 150, 0.0, regular=0.25)

    assert _rate(db, 1).rating == _rate(db, 2).rating == 70


def test_pocos_turnos_acercan_el_valor_al_centro(db):
    _league(db)
    _batter(db, 1, 10, 0.10)
    small, large = _rate(db, 1), _rate(db, 1020)

    assert small.observed == pytest.approx(large.observed)
    assert 70 <= small.rating < large.rating
    assert small.rating <= 73


def test_muestra_media_pesa_menos_y_la_completa_no_cambia():
    assert clutch_weight(0) == 0
    assert clutch_weight(60) == pytest.approx(60 / 210 * 60 / 150)
    assert clutch_weight(150) == pytest.approx(0.5)
    assert clutch_weight(250) == pytest.approx(250 / 400)


def test_sin_datos_situacionales_queda_neutral_y_no_ausente(db):
    _batter(db, 1, 0, None)
    result = _rate(db, 1)

    assert (result.rating, result.source) == (70, CLUTCH_NEUTRAL_SOURCE)
    assert result.shrinkage_weight is None


def test_liga_sin_muestra_minima_queda_neutral(db):
    _batter(db, 1, 49, 0.3)
    result = _rate(db, 1)

    assert (result.rating, result.source, result.sample_size) == (70, CLUTCH_NEUTRAL_SOURCE, 49)
    assert db.query(LeagueMetricDistribution).filter_by(metric="clutch_woba_diff").count() == 0


def test_snapshot_inexistente_falla(db):
    with pytest.raises(ValueError, match="BatterSeasonStats"):
        calculate_batter_clutch(db, mlb_id=1, **SNAPSHOT)


def _csv_records(*, with_situation):
    fields = [
        "game_pk", "game_date", "at_bat_number", "pitch_number", "batter",
        "pitcher", "inning", "events", "woba_value",
    ]
    if with_situation:
        fields += ["bat_score", "fld_score", "on_1b", "on_2b", "on_3b"]
    base = {"game_pk": 1, "game_date": "2026-04-01", "pitch_number": 1,
            "batter": 1, "pitcher": 2, "bat_score": 3, "fld_score": 2}
    rows = [
        {**base, "at_bat_number": 1, "inning": 8, "events": "home_run", "woba_value": 2.0},
        {**base, "at_bat_number": 2, "inning": 2, "events": "strikeout", "woba_value": 0},
        {**base, "at_bat_number": 3, "inning": 2, "events": "single", "woba_value": 0.9, "on_3b": 77},
    ]
    text = io.StringIO()
    writer = csv.DictWriter(text, fields, extrasaction="ignore")
    writer.writeheader()
    writer.writerows(rows)
    return [normalize_row(r) for r in StatcastCSVParser().parse(text.getvalue())]


def test_reingerir_completa_eventos_viejos_y_llega_a_analytics(db):
    db.add(Player(mlb_id=1, full_name="Bateador"))
    run = DataImportRun(source="STATCAST", pipeline_version="t", season=2026)
    db.add(run)
    db.commit()

    def load(with_situation):
        result = upsert_raw_pitch_events(
            db, import_run_id=run.id, rows=_csv_records(with_situation=with_situation)
        )
        db.commit()
        db.expire_all()
        AnalyticsPipeline(db).rebuild(**SNAPSHOT)
        return result, db.query(BatterSeasonStats).one()

    result, stats = load(False)
    assert result.inserted == 3
    assert (stats.pressure_pa, stats.regular_pa, stats.pressure_woba) == (0, 0, None)

    result, stats = load(True)
    assert (result.inserted, result.updated) == (0, 3)
    assert (stats.pressure_pa, float(stats.pressure_woba)) == (2, 1.45)
    assert (stats.regular_pa, float(stats.regular_woba)) == (1, 0.0)
