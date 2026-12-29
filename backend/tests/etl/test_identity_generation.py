"""Tests del servicio de identidades GAME v2.1 (§72, §80, §83, §85).

Cubre: persistencia gana, dry-run sin escrituras, validación y una integración
de 300 identidades únicas con rerun estable.
"""

from datetime import date

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import GamePlayerIdentity, Player, PlayerSeason
from etl.dto import PlayerSourceRecord
from etl.loaders.core import upsert_player
from etl.services.identity_generation import (
    generate_identity_batch,
    render_report,
    validate_game_identities,
)
from etl.services.names import DEFAULT_POOLS


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    yield session
    session.close()
    engine.dispose()


def _player(db, mlb_id, first, last):
    player = upsert_player(
        db,
        PlayerSourceRecord(mlb_id=mlb_id, full_name=f"{first} {last}", first_name=first, last_name=last),
    )
    db.commit()
    return player


def test_persistencia_gana_y_rerun_estable(db):
    player = _player(db, 660271, "Shohei", "Ohtani")
    first = generate_identity_batch(db, missing_only=True)
    assert first.created == 1
    identity = db.query(GamePlayerIdentity).one()
    assert identity.player_id == player.id
    assert identity.display_name != "Shohei Ohtani"
    assert identity.name_profile in ("UNKNOWN", "JAPANESE")
    assert identity.generator_version == "names-1.0"

    second = generate_identity_batch(db, missing_only=True)
    assert second.created == 0
    assert second.unchanged == 1
    assert db.query(GamePlayerIdentity).count() == 1
    assert db.query(GamePlayerIdentity).one().display_name == identity.display_name


def test_regenera_fallback_legacy_una_vez_y_luego_queda_estable(db):
    player = _player(db, 514888, "Jose", "Example")
    db.add(
        GamePlayerIdentity(
            player_id=player.id,
            display_first_name="Player",
            display_last_name="18006",
            display_name="Player 18006",
            name_profile="UNKNOWN",
            generator_version="names-1.0",
        )
    )
    db.commit()

    regenerated = generate_identity_batch(db, missing_only=True)
    identity = db.query(GamePlayerIdentity).one()

    assert regenerated.created == 0
    assert regenerated.regenerated == 1
    assert regenerated.unchanged == 0
    assert identity.display_name != "Player 18006"
    assert not identity.display_name.startswith("Player ")
    assert identity.name_profile in ("UNKNOWN", "SPANISH")
    assert validate_game_identities(db).ok is True

    repeated = generate_identity_batch(db, missing_only=True)
    assert repeated.regenerated == 0
    assert repeated.unchanged == 1
    assert db.query(GamePlayerIdentity).one().display_name == identity.display_name


def _add_fallback(db, player, number, profile="UNKNOWN"):
    db.add(
        GamePlayerIdentity(
            player_id=player.id,
            display_first_name="Player",
            display_last_name=number,
            display_name=f"Player {number}",
            name_profile=profile,
            generator_version="names-1.0",
        )
    )
    db.commit()


def test_gate_no_confunde_fallbacks_distintos_con_duplicados(db):
    _add_fallback(db, _player(db, 600011, "Alpha", "One"), "70330")
    _add_fallback(db, _player(db, 600012, "Beta", "Two"), "20408")

    result = validate_game_identities(db)

    assert result.ok is False
    assert len(result.detail) == 2
    assert all("sin nombre ficticio disponible" in issue for issue in result.detail)


def test_pool_agotado_repara_fallbacks_sin_tocar_identidades_existentes(db):
    """Base con las 900 combinaciones del pool neutral ocupadas."""
    given = DEFAULT_POOLS.given_for("UNKNOWN")
    family = DEFAULT_POOLS.family_for("UNKNOWN")
    for index, (first, last) in enumerate((g, f) for g in given for f in family):
        player = Player(id=f"lleno-{index}", mlb_id=700000 + index, full_name=f"Fuente {index}")
        db.add(player)
        db.add(
            GamePlayerIdentity(
                player_id=player.id,
                display_first_name=first.title(),
                display_last_name=last.title(),
                display_name=f"{first} {last}".title(),
                name_profile="UNKNOWN",
                generator_version="names-1.0",
            )
        )
    db.commit()
    before = {row.player_id: row.display_name for row in db.query(GamePlayerIdentity)}
    fallbacks = [
        (_player(db, 600021, "Nolan", "Example"), "70330", "UNKNOWN"),
        (_player(db, 600022, "Tyler", "Sample"), "20408", "SPANISH"),
    ]
    for player, number, profile in fallbacks:
        _add_season(db, player, 2026)
        _add_fallback(db, player, number, profile)

    result = generate_identity_batch(db, season=2026, missing_only=True)

    assert result.regenerated == 2
    gate = validate_game_identities(db, season=2026)
    assert gate.ok is True, gate.detail
    after = {row.player_id: row.display_name for row in db.query(GamePlayerIdentity)}
    assert not any(name.startswith("Player ") for name in after.values())
    assert {key: after[key] for key in before} == before


def test_gate_conserva_deteccion_de_colisiones_normalizadas(db):
    first = _player(db, 600001, "Alpha", "One")
    second = _player(db, 600002, "Beta", "Two")
    db.add_all(
        [
            GamePlayerIdentity(
                player_id=first.id,
                display_first_name="Jose",
                display_last_name="Foo",
                display_name="José Foo",
                name_profile="SPANISH",
                generator_version="names-1.0",
            ),
            GamePlayerIdentity(
                player_id=second.id,
                display_first_name="Jose",
                display_last_name="Foo",
                display_name="Jose Foo",
                name_profile="SPANISH",
                generator_version="names-1.0",
            ),
        ]
    )
    db.commit()

    result = validate_game_identities(db)

    assert result.ok is False
    assert any("display_name duplicado" in issue for issue in result.detail)


def test_dry_run_no_escribe_pero_reporta(db):
    _player(db, 660272, "Jose", "Ramirez")
    result = generate_identity_batch(db, missing_only=True, dry_run=True)
    assert result.dry_run is True
    assert result.created == 0
    assert len(result.report) == 1
    assert db.query(GamePlayerIdentity).count() == 0
    header = render_report(result)
    assert "QA report" in header
    assert "Ramirez" in header

    real = generate_identity_batch(db, missing_only=True)
    assert real.created == 1
    assert db.query(GamePlayerIdentity).count() == 1


def test_validate_ok_tras_generacion(db):
    _player(db, 660273, "Francois", "Dupont")
    generate_identity_batch(db, missing_only=True)
    result = validate_game_identities(db)
    assert result.ok is True
    assert result.detail == []


def test_validate_detecta_identidad_faltante(db):
    _player(db, 660274, "Wei", "Wang")
    result = validate_game_identities(db)
    assert result.ok is False
    assert any("sin identidad" in issue for issue in result.detail)


def test_player_id_filtra_batch(db):
    p1 = _player(db, 1111, "John", "Smith")
    _player(db, 1112, "Jose", "Ramirez")
    result = generate_identity_batch(db, missing_only=True, player_id=1111, limit=1)
    assert result.created == 1
    identity = db.query(GamePlayerIdentity).one()
    assert identity.player_id == p1.id


def test_season_sin_rosters_no_elige_a_nadie(db):
    _player(db, 660276, "Shohei", "Ohtani")
    result = generate_identity_batch(db, missing_only=True, season=2026)
    assert result.created == 0
    assert db.query(GamePlayerIdentity).count() == 0

    with_roster = generate_identity_batch(db, missing_only=True)
    assert with_roster.created == 1
    assert db.query(GamePlayerIdentity).count() == 1


def test_season_con_rosters_filtra_por_temporada(db):
    player = _player(db, 660277, "Jose", "Ramirez")
    db.add(
        PlayerSeason(
            player_id=player.id,
            season=2026,
            data_start_date=date(2026, 3, 1),
            data_end_date=date(2026, 9, 30),
            games=40,
            plate_appearances=170,
            batters_faced=0,
            outs_recorded=0,
        )
    )
    db.commit()
    result = generate_identity_batch(db, missing_only=True, season=2026)
    assert result.created == 1
    identity = db.query(GamePlayerIdentity).one()
    assert identity.player_id == player.id


def test_validacion_season_sin_rosters_ok(db):
    _player(db, 660278, "Wei", "Wang")
    result = validate_game_identities(db, season=2026)
    assert result.ok is True
    assert result.detail == []


def test_validacion_detecta_nombre_fuente(db):
    p = _player(db, 660275, "Taylor", "Swiftfied")
    identity = GamePlayerIdentity(
        player_id=p.id,
        display_first_name="Taylor",
        display_last_name="Swiftfied",
        display_name="Taylor Swiftfied",
        name_profile="ENGLISH",
        generator_version="names-1.0",
    )
    db.add(identity)
    db.commit()
    result = validate_game_identities(db)
    assert result.ok is False
    assert any("coincide con nombre fuente" in issue for issue in result.detail)


def _add_season(db, player, year):
    db.add(
        PlayerSeason(
            player_id=player.id,
            season=year,
            data_start_date=date(year, 3, 1),
            data_end_date=date(year, 9, 30),
            games=40,
            plate_appearances=170,
            batters_faced=0,
            outs_recorded=0,
        )
    )
    db.commit()


def test_validate_season_no_marca_huerfana_de_otra_temporada(db):
    player_2025 = _player(db, 660280, "Shohei", "Ohtani")
    _add_season(db, player_2025, 2025)
    player_2026 = _player(db, 660281, "Jose", "Ramirez")
    _add_season(db, player_2026, 2026)

    generate_identity_batch(db, missing_only=True)
    assert db.query(GamePlayerIdentity).count() == 2

    result = validate_game_identities(db, season=2026)
    assert result.ok is True, result.detail
    assert not any("huérfana" in issue for issue in result.detail)


def test_validate_season_detecta_huerfana_real(db):
    player_2026 = _player(db, 660282, "Wei", "Wang")
    _add_season(db, player_2026, 2026)
    generate_identity_batch(db, missing_only=True)

    db.add(
        GamePlayerIdentity(
            player_id="identidad-sin-player",
            display_first_name="Fantasma",
            display_last_name="Fantasma",
            display_name="Fantasma Fantasma",
            name_profile="UNKNOWN",
            generator_version="names-1.0",
        )
    )
    db.commit()

    result = validate_game_identities(db, season=2026)
    assert result.ok is False
    assert any("identidad huérfana" in issue for issue in result.detail)


SURNAMES = ["Ramirez", "Kim", "Wang", "Smith", "Yamamoto", "Muller", "Kovalenko", "Dupont", "De Vries", "Bell"]
GIVEN = ["Jose", "Minjae", "Wei", "John", "Haruto", "Lukas", "Petr", "Luc", "Jan", "Marcus"]


def test_integracion_300_identidades_unicas_y_estables(db):
    for i in range(300):
        first = GIVEN[i % len(GIVEN)]
        last = SURNAMES[i % len(SURNAMES)]
        _player(db, 2000 + i, first, last)

    result = generate_identity_batch(db, missing_only=True)
    assert result.created == 300

    rows = db.query(GamePlayerIdentity).all()
    assert len(rows) == 300
    displays = [r.display_name for r in rows]
    assert len(set(displays)) == 300
    assert all(r.generator_version == "names-1.0" for r in rows)
    assert all(r.name_profile and r.name_profile != "" for r in rows)
    assert all(r.display_name != f"{r.player.first_name} {r.player.last_name}" for r in rows)

    validation = validate_game_identities(db)
    assert validation.ok is True, validation.detail

    rerun = generate_identity_batch(db, missing_only=True)
    assert rerun.created == 0
    assert rerun.unchanged == 300
    assert db.query(GamePlayerIdentity).count() == 300
