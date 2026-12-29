"""Publicación del catálogo de cartas (plan V2 §22-§27).

publish_card_catalog genera las cartas jugables (PlayerCardModel) a partir de
los CardGenerationProfile válidos, con transiciones de estado:

    BUILDING -> VALIDATING -> ACTIVE   (o FAILED/RETIRED)

Reglas:
    - Inmutabilidad (§22): re-publicar la misma edición ya ACTIVE es un no-op;
      el no-op es POR EDICIÓN (card_catalogs.card_edition_id), no por
      (season, edition_type).
    - Publicación atómica (§23-§24): un solo ACTIVE por (season, edition_type);
      las cartas solo marcan published_at/catálogo cuando el catálogo sube
      ACTIVE.
    - Lifecycle v1 -> v2 (dos fases): si ya existe un ACTIVE de OTRA edición,
      publish deja el candidato en VALIDATING (nunca reemplaza un ACTIVE
      implícitamente). La sustitución es un swap EXPLÍCITO y atómico con
      promote_card_catalog (gates + retiro del predecesor), y reversible con
      retract_card_catalog (vuelve ACTIVE al predecesor).
    - Legacy NUNCA entra al pool (§25): solo cartas con game_identity_id y
      catalog_id son pack-eligible.
"""
import logging
import uuid
from dataclasses import dataclass, field
from datetime import date
from typing import Iterable

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.time import utcnow
from app.engine.stuff_policy import STUFF_BASELINE
from app.engine.lineup_builder import FIELD_SLOT_ORDER, build_batting_lineup
from app.models import (
    CardCatalog,
    CardEdition,
    CardEditionType,
    CardGenerationProfile,
    CardRarity,
    CardRatingProfile,
    PlayerCardModel,
    PlayerSeason,
    PitcherSeasonStats,
    RatingDistribution,
    SourceTeamGameTeamMapping,
    SourceTeamRosterMember,
    SourceTeamRosterSnapshot,
)
from app.core.enums import PITCHER_POSITIONS, Position
from etl.services.rarity_policies import (
    final_performance_tier,
    resolve_card_rarity,
)
from etl.services.base_eligibility_policy import (
    ELIGIBLE,
    INELIGIBLE,
    PROVISIONAL,
)
from etl.services.eligibility_policies import ELIGIBILITY_POLICIES
from etl.config.ratings_2 import CLUTCH_NEUTRAL_RATING
from etl.services.pitcher_roles import classify_pitcher_role
from etl.validators.catalog_gameplay import (
    ValidationResult,
    validate_cpu_roster_coverage,
    validate_pitcher_repertoires,
    validate_starter_pack_coverage,
)

logger = logging.getLogger("etl.services.card_catalog")

_CARD_STATUSES = CardCatalog.STATUSES

# La API MLB usa códigos numéricos en el roster activo. Para una edición BASE,
# el rol de ese snapshot es más preciso que la posición global del jugador.
_ROSTER_POSITION_CODES = {
    "1": "P", "2": "C", "3": "1B", "4": "2B", "5": "3B",
    "6": "SS", "7": "LF", "8": "CF", "9": "RF", "10": "DH",
}
_COVERAGE_DONORS = {
    "1B": ("3B", "DH"), "2B": ("SS", "3B"), "3B": ("1B", "2B", "SS", "DH"),
    "SS": ("2B", "3B"), "LF": ("CF", "RF"), "CF": ("LF", "RF"),
    "RF": ("LF", "CF"),
}


def _new_id() -> str:
    return str(uuid.uuid4())


def profile_publish_order(profile):
    """Orden de publicación de un perfil de generación (determinista).

    Two-way (BATTER + PITCHER para el mismo jugador): gana el perfil cuyo rol
    coincide con la posición primaria — PITCHER si lanzador (SP/RP/P/...),
    BATTER si posición jugada. Legacy (role NULL) se trata como BATTER.

    POLÍTICA: si no existe posición primaria confiable (NULL), BASE publica el
    perfil BATTER. La decisión se basa en Player.primary_position, no en el
    mejor rol estadístico de la temporada: la carta representa el rol primario
    del jugador.

    Excepción: MLB designa a los jugadores de dos vías como ``TWP``. Su carta
    combina ambos perfiles (ver ``_role_profiles``) y el PITCHER va primero.

    Desempates por player_season_id y role: orden completo estable para todo el
    catálogo, sin depender del plan de ejecución de postgres.
    """
    player = profile.player_season.player
    position = player.primary_position or "UT"
    wants_pitcher = position in PITCHER_POSITIONS
    role = profile.role or "BATTER"
    matches = (role == "PITCHER") == wants_pitcher
    return (0 if matches else 1, profile.player_season_id, role)


def _is_two_way_player(player) -> bool:
    return player.primary_position == Position.TWO_WAY.value


def _role_profiles(profile, player, profiles_by_snapshot) -> list:
    """Perfiles que forman la carta: ambos roles sólo para un ``TWP``.

    Un pitcher que bateó ocasionalmente, o un jugador de campo que lanzó una
    entrada, conserva únicamente el perfil de su posición primaria.
    """
    if not _is_two_way_player(player) or profile.role is None:
        return [profile]
    return [profile] + [
        other
        for other in profiles_by_snapshot.get(profile.player_season_id, ())
        if other.role is not None and other.role != profile.role
    ]


@dataclass
class CatalogRunResult:
    catalog_id: str = ""
    catalog_version: int = 1
    status: str = "FAILED"
    created: int = 0
    skipped_unresolved: int = 0
    skipped_ineligible: int = 0
    issues: list[str] = field(default_factory=list)


def _latest_catalog(db: Session, *, season: int, edition_type: str) -> CardCatalog | None:
    return (
        db.query(CardCatalog)
        .filter(
            CardCatalog.season == season,
            CardCatalog.edition_type == edition_type,
        )
        .order_by(CardCatalog.version.desc())
        .first()
    )


def _active_catalog(db: Session, *, season: int, edition_type: str) -> CardCatalog | None:
    return (
        db.query(CardCatalog)
        .filter(
            CardCatalog.season == season,
            CardCatalog.edition_type == edition_type,
            CardCatalog.status == "ACTIVE",
        )
        .first()
    )


def _acquire_catalog_lifecycle_lock(
    db: Session,
    *,
    season: int,
    edition_type: str,
) -> None:
    """Serializa promote/retract para un scope lógico de catálogo.

    El índice parcial protege el resultado final (un ACTIVE por scope), pero
    este advisory lock transaccional también serializa las decisiones y gates
    de lifecycle. SQLite se conserva como entorno unitario sin advisory locks;
    PostgreSQL toma el lock hasta el commit o rollback de la transacción.
    """
    if db.get_bind().dialect.name != "postgresql":
        return
    db.execute(
        text(
            "SELECT pg_advisory_xact_lock("
            "hashtext(:namespace), hashtext(:scope))"
        ),
        {
            "namespace": "card_catalog_lifecycle",
            "scope": f"{season}:{edition_type}",
        },
    )


def publish_card_catalog(
    db: Session,
    *,
    season: int,
    card_edition_id: str,
    rating_model_version: str | None = None,
    data_end_date: date | None = None,
    activate_if_first: bool = True,
) -> CatalogRunResult:
    card_edition = db.get(CardEdition, card_edition_id)
    if card_edition is None:
        raise ValueError(f"CardEdition inexistente: {card_edition_id}")
    if card_edition.season != season:
        raise ValueError("CardEdition no pertenece a la temporada solicitada")
    edition_type = card_edition.edition_type.value
    existing_catalog = (
        db.query(CardCatalog)
        .filter(CardCatalog.card_edition_id == card_edition.id)
        .one_or_none()
    )
    if existing_catalog is not None:
        existing = (
            db.query(PlayerCardModel)
            .filter(PlayerCardModel.catalog_id == existing_catalog.id)
            .count()
        )
        if existing_catalog.status in {"VALIDATING", "ACTIVE"}:
            # Una misma edición no se reconstruye: VALIDATING conserva el
            # candidato exactamente auditado y ACTIVE es el no-op histórico.
            result = CatalogRunResult(
                catalog_id=existing_catalog.id,
                catalog_version=existing_catalog.version,
                status=existing_catalog.status,
                created=existing,
            )
            result.issues.append("catálogo existente para la edición (no-op)")
            return result
        if existing_catalog.status == "FAILED":
            # Un catálogo FAILED nunca llega a ACTIVE: sus cartas no pueden
            # entrar a sobres ni a inventarios desde el flujo normal. Al
            # corregir el insumo (perfiles, distribución o política), se
            # reconstruye el mismo candidato y su mismo número de versión.
            # Borramos las cartas inactivas antes de recalcularlas para que no
            # sobrevivan atributos o rarezas de la tentativa rechazada.
            if existing:
                db.query(PlayerCardModel).filter(
                    PlayerCardModel.catalog_id == existing_catalog.id
                ).delete(synchronize_session=False)
            catalog = existing_catalog
            catalog.status = "BUILDING"
            catalog.rating_model_version = rating_model_version
            catalog.data_end_date = data_end_date
            db.flush()
        else:
            raise ValueError(
                "CardEdition ya tiene un catálogo en estado no reutilizable: "
                f"{existing_catalog.status} ({existing_catalog.id})"
            )
    else:
        latest = _latest_catalog(db, season=season, edition_type=edition_type)
        next_version = (latest.version + 1) if latest else 1
        catalog = CardCatalog(
            season=season,
            edition_type=edition_type,
            version=next_version,
            status="BUILDING",
            rating_model_version=rating_model_version,
            data_end_date=data_end_date,
            card_edition_id=card_edition.id,
        )
        db.add(catalog)
        db.flush()

    active = _active_catalog(db, season=season, edition_type=edition_type)

    # ------ BUILDING: candidatos = perfiles válidos del corte ----------
    profile_query = (
        db.query(CardGenerationProfile)
        .join(PlayerSeason, CardGenerationProfile.player_season_id == PlayerSeason.id)
        .filter(PlayerSeason.season == season)
    )
    if data_end_date is not None:
        profile_query = profile_query.filter(PlayerSeason.data_end_date == data_end_date)
    if rating_model_version is not None:
        profile_query = profile_query.filter(CardGenerationProfile.rating_model_version == rating_model_version)
    # Orden determinista (§two-way): un jugador aporta UNA carta; para los
    # two-way gana el rol de su posición primaria (ver profile_publish_order).
    profiles = sorted(profile_query.all(), key=profile_publish_order)
    player_season_ids = [profile.player_season_id for profile in profiles]
    profiles_by_snapshot: dict[str, list[CardGenerationProfile]] = {}
    for profile in profiles:
        profiles_by_snapshot.setdefault(profile.player_season_id, []).append(profile)
    pitcher_stats_by_season = {}
    if player_season_ids:
        pitcher_stats_by_season = {
            stats.player_season_id: stats
            for stats in db.query(PitcherSeasonStats)
            .filter(PitcherSeasonStats.player_season_id.in_(player_season_ids))
            .all()
        }
    jersey_numbers = _jersey_numbers_for_catalog(
        db, season=season, as_of_date=data_end_date
    )
    roster_positions = _roster_positions_for_catalog(
        db, season=season, as_of_date=data_end_date
    )

    rows_to_insert: list[PlayerCardModel] = []
    seen_players: set[str] = set()
    skipped_unresolved = 0
    skipped_ineligible = 0
    eligibility_failures: list[str] = []
    rarity_failures: list[str] = []

    for profile in profiles:
        player = profile.player_season.player
        if player is None or player.game_identity is None:
            skipped_unresolved += 1
            continue
        game_team = _game_team_for_player(db, player.id)
        if game_team is None:
            skipped_unresolved += 1
            continue
        if player.id in seen_players:
            continue
        seen_players.add(player.id)
        eligible = []
        try:
            for candidate in _role_profiles(profile, player, profiles_by_snapshot):
                rating_profile = _resolve_rating_profile(
                    db, card_edition, candidate, player.id
                )
                eligibility = _resolve_published_eligibility(
                    card_edition, rating_profile
                )
                if eligibility != INELIGIBLE:
                    eligible.append((candidate, rating_profile))
        except ValueError as exc:
            eligibility_failures.append(f"mlb_id={player.mlb_id}: {exc}")
            continue
        if not eligible:
            skipped_ineligible += 1
            continue
        # Un TWP con evidencia en un solo rol se publica sólo con ese rol.
        profile, rating_profile = eligible[0]
        batting_source = None
        if len(eligible) > 1:
            batter_profile, batter_rating_profile = eligible[1]
            batting_source = batter_rating_profile or batter_profile
        try:
            overall, rarity = _best_role_overall(db, card_edition, eligible)
        except ValueError as exc:
            rarity_failures.append(f"mlb_id={player.mlb_id}: {exc}")
            continue
        payload = _card_from_profile(
            catalog,
            card_edition,
            profile,
            player,
            game_team,
            rating_profile,
            rarity=rarity,
            overall_rating=overall,
            pitcher_stats=pitcher_stats_by_season.get(profile.player_season_id),
            jersey_number=jersey_numbers.get((player.id, game_team)),
            roster_position=roster_positions.get((player.id, game_team)),
            batting_source=batting_source,
        )
        if payload is None:
            skipped_unresolved += 1
            continue
        rows_to_insert.append(payload)

    _balance_cpu_roster_positions(rows_to_insert)

    # ------ VALIDATING: gates de calidad (§52) --------------------------
    issues = eligibility_failures + rarity_failures + _validate_rows(rows_to_insert)
    if issues:
        catalog.status = "FAILED"
        db.commit()
        result = CatalogRunResult(
            catalog_id=catalog.id,
            catalog_version=catalog.version,
            status="FAILED",
            skipped_unresolved=skipped_unresolved,
            skipped_ineligible=skipped_ineligible,
            issues=issues,
        )
        return result

    # Se materializan las cartas SOLO si la validación pasó.
    db.add_all(rows_to_insert)
    catalog.status = "VALIDATING"
    db.commit()

    # ------ Lifecycle de dos fases -------------------------------------
    # Candidato validado. Sin ACTIVE previo, publicación fresca: promoción
    # inmediata (comportamiento histórico). Con un ACTIVE de OTRA edición, el
    # candidato queda VALIDATING y la sustitución es EXPLÍCITA vía
    # promote_card_catalog: nunca se reemplaza un ACTIVE implícitamente.
    if active is not None or not activate_if_first:
        logger.info(
            "candidato VALIDATING season=%s edition=%s version=%s cards=%s "
            "ineligible=%s (activar con promote)",
            season,
            edition_type,
            catalog.version,
            len(rows_to_insert),
            skipped_ineligible,
        )
        return CatalogRunResult(
            catalog_id=catalog.id,
            catalog_version=catalog.version,
            status="VALIDATING",
            created=len(rows_to_insert),
            skipped_unresolved=skipped_unresolved,
            skipped_ineligible=skipped_ineligible,
        )

    # ------ ACTIVE: publicación atómica --------------------------------
    catalog.status = "ACTIVE"
    catalog.published_at = utcnow()
    for card in rows_to_insert:
        card.is_active = True
        card.is_pack_eligible = True
    db.commit()

    logger.info(
        "catalog ACTIVE season=%s edition=%s version=%s cards=%s ineligible=%s",
        season,
        edition_type,
        catalog.version,
        len(rows_to_insert),
        skipped_ineligible,
    )
    return CatalogRunResult(
        catalog_id=catalog.id,
        catalog_version=catalog.version,
        status="ACTIVE",
        created=len(rows_to_insert),
        skipped_unresolved=skipped_unresolved,
        skipped_ineligible=skipped_ineligible,
    )


def promote_card_catalog(
    db: Session, *, catalog_id: str, enforce_gameplay_gates: bool = False
) -> CatalogRunResult:
    """Promoción atómica y explícita de un catálogo VALIDATING.

    El candidato debe estar VALIDATING. Re-ejecuta los gates de calidad sobre SUS cartas
    (quality §52 + pack pool §54 + franquicias §53) y, si pasan, realiza el
    swap en UNA transacción:

        activo previo -> RETIRED (si existe; sus cartas dejan de ser activas/elegibles)
        candidato     -> ACTIVE  (published_at, cartas activas + pack)

    Orden cuidadoso: se retira el predecesor ANTES de promover al candidato
    para respetar el índice único de un ACLIVE por (season, edition_type).
    """
    candidate = db.get(CardCatalog, catalog_id)
    if candidate is None:
        raise ValueError(f"CardCatalog inexistente: {catalog_id}")
    _acquire_catalog_lifecycle_lock(
        db,
        season=candidate.season,
        edition_type=candidate.edition_type,
    )
    # El candidate pudo cambiar mientras se esperaba el lock. Expirarlo obliga
    # a reevaluar el estado real antes de tomar una decisión de lifecycle.
    db.expire(candidate)
    candidate = db.get(CardCatalog, catalog_id)
    if candidate is None:
        raise ValueError(f"CardCatalog inexistente tras adquirir lock: {catalog_id}")
    if candidate.status == "ACTIVE":
        existing = (
            db.query(PlayerCardModel)
            .filter(PlayerCardModel.catalog_id == candidate.id)
            .count()
        )
        result = CatalogRunResult(
            catalog_id=candidate.id,
            catalog_version=candidate.version,
            status="ACTIVE",
            created=existing,
        )
        result.issues.append("catálogo ya ACTIVE (no-op)")
        return result
    if candidate.status != "VALIDATING":
        raise ValueError(
            f"candidato {catalog_id} está en {candidate.status}; "
            "solo un VALIDATING es promovible"
        )

    active = _active_catalog(
        db, season=candidate.season, edition_type=candidate.edition_type
    )
    candidate_cards = (
        db.query(PlayerCardModel)
        .filter(PlayerCardModel.catalog_id == candidate.id)
        .all()
    )

    issues = _validate_rows(candidate_cards)
    if not issues:
        pack = validate_pack_pool(
            db,
            season=candidate.season,
            edition_type=candidate.edition_type,
            catalog_id=candidate.id,
            require_pack_eligible=False,
        )
        if not pack.ok:
            issues.extend(pack.detail)
    if not issues and enforce_gameplay_gates:
        rosters = validate_cpu_rosters(
            db,
            season=candidate.season,
            edition_type=candidate.edition_type,
            catalog_id=candidate.id,
        )
        if not rosters.ok:
            issues.extend(rosters.detail)
    if not issues and enforce_gameplay_gates:
        starter_packs = validate_starter_packs(
            db,
            season=candidate.season,
            edition_type=candidate.edition_type,
            catalog_id=candidate.id,
        )
        if not starter_packs.ok:
            issues.extend(starter_packs.detail)
    if not issues and enforce_gameplay_gates:
        repertoires = validate_pitcher_repertoires(candidate_cards)
        if not repertoires.ok:
            issues.extend(repertoires.detail)

    if issues:
        candidate.status = "FAILED"
        db.commit()
        logger.warning(
            "promote rechazado catalog=%s cards=%s issues=%s",
            catalog_id,
            len(candidate_cards),
            issues,
        )
        return CatalogRunResult(
            catalog_id=candidate.id,
            catalog_version=candidate.version,
            status="FAILED",
            created=len(candidate_cards),
            issues=issues,
        )

    # Swap atómico: se retira el predecesor ANTES de promover al candidato.
    if active is not None:
        active.status = "RETIRED"
        db.query(PlayerCardModel).filter_by(
            catalog_id=active.id
        ).update({"is_active": False, "is_pack_eligible": False})
        db.flush()
    candidate.supersedes_catalog_id = active.id if active is not None else None
    candidate.status = "ACTIVE"
    candidate.published_at = utcnow()
    db.query(PlayerCardModel).filter_by(
        catalog_id=candidate.id
    ).update({"is_active": True, "is_pack_eligible": True})
    db.commit()

    logger.info(
        "catalog promoted ACTIVE id=%s version=%s cards=%s supersedes=%s",
        candidate.id,
        candidate.version,
        len(candidate_cards),
        active.id if active is not None else None,
    )
    return CatalogRunResult(
        catalog_id=candidate.id,
        catalog_version=candidate.version,
        status="ACTIVE",
        created=len(candidate_cards),
    )


def retract_card_catalog(db: Session, *, catalog_id: str) -> CatalogRunResult:
    """Reversión: devuelve ACTIVE al predecesor que este catálogo sustituyó.

    Solo retractable el ACTIVE actual y solo si tiene supersedes_catalog_id
    (cadena reversible). Las cartas del predecesor están intactas (el swap solo
    alterna flags), así que restaurarlo no re-ejecuta gates: es exactamente el
    estado válido que ya fue ACTIVE antes de la promoción.
    """
    target = db.get(CardCatalog, catalog_id)
    if target is None:
        raise ValueError(f"CardCatalog inexistente: {catalog_id}")
    _acquire_catalog_lifecycle_lock(
        db,
        season=target.season,
        edition_type=target.edition_type,
    )
    # Igual que promote: no decidir sobre un estado leído antes de esperar.
    db.expire(target)
    target = db.get(CardCatalog, catalog_id)
    if target is None:
        raise ValueError(f"CardCatalog inexistente tras adquirir lock: {catalog_id}")
    if target.status != "ACTIVE":
        raise ValueError(
            f"solo se retracta el ACTIVE actual; {catalog_id} está en "
            f"{target.status}"
        )
    predecessor_id = target.supersedes_catalog_id
    if predecessor_id is None:
        raise ValueError(
            "catálogo sin predecesor restaurable (supersedes_catalog_id NULL)"
        )
    predecessor = db.get(CardCatalog, predecessor_id)
    if predecessor is None:
        raise ValueError(f"predecesor inexistente: {predecessor_id}")
    if predecessor.status == "ACTIVE":
        raise ValueError("cadena corrupta: el predecesor ya está ACTIVE")

    # Swap atómico inverso: se retira el objetivo antes de reactivar el previo.
    db.query(PlayerCardModel).filter_by(
        catalog_id=target.id
    ).update({"is_active": False, "is_pack_eligible": False})
    target.status = "RETIRED"
    db.flush()
    predecessor.status = "ACTIVE"
    db.query(PlayerCardModel).filter_by(
        catalog_id=predecessor.id
    ).update({"is_active": True, "is_pack_eligible": True})
    db.commit()

    restored = (
        db.query(PlayerCardModel)
        .filter(PlayerCardModel.catalog_id == predecessor.id)
        .count()
    )
    logger.info(
        "catalog retracted to ACTIVE id=%s version=%s cards=%s (from=%s)",
        predecessor.id,
        predecessor.version,
        restored,
        target.id,
    )
    return CatalogRunResult(
        catalog_id=predecessor.id,
        catalog_version=predecessor.version,
        status="ACTIVE",
        created=restored,
    )


def reopen_card_catalog(db: Session, *, catalog_id: str) -> CatalogRunResult:
    """Prepara explícitamente un catálogo retirado para promoverlo de nuevo.

    Es la recuperación controlada de un rollback: no reconstruye ratings ni
    cartas; solo permite ``RETIRED -> VALIDATING`` si el ACTIVE actual es
    precisamente el predecesor al que el catálogo había sustituido. Promote
    volverá a correr todos los gates antes de hacer un nuevo swap.
    """
    candidate = db.get(CardCatalog, catalog_id)
    if candidate is None:
        raise ValueError(f"CardCatalog inexistente: {catalog_id}")
    _acquire_catalog_lifecycle_lock(
        db,
        season=candidate.season,
        edition_type=candidate.edition_type,
    )
    db.expire(candidate)
    candidate = db.get(CardCatalog, catalog_id)
    if candidate is None:
        raise ValueError(f"CardCatalog inexistente tras adquirir lock: {catalog_id}")
    if candidate.status != "RETIRED":
        raise ValueError(
            f"solo un catálogo RETIRED es reabrible; {catalog_id} está en "
            f"{candidate.status}"
        )

    active = _active_catalog(
        db, season=candidate.season, edition_type=candidate.edition_type
    )
    if active is None:
        raise ValueError("no hay catálogo ACTIVE en el scope del candidato")
    if candidate.supersedes_catalog_id != active.id:
        raise ValueError(
            "el ACTIVE actual no es el predecesor del catálogo retirado; "
            "reopen solo admite recuperación directa de rollback"
        )

    cards = (
        db.query(PlayerCardModel)
        .filter(PlayerCardModel.catalog_id == candidate.id)
        .all()
    )
    if not cards:
        raise ValueError("catálogo RETIRED sin cartas; no se puede reabrir")

    candidate.status = "VALIDATING"
    candidate.published_at = None
    db.query(PlayerCardModel).filter_by(catalog_id=candidate.id).update(
        {"is_active": False, "is_pack_eligible": False}
    )
    db.commit()

    logger.info(
        "catalog reopened VALIDATING id=%s version=%s cards=%s active=%s",
        candidate.id,
        candidate.version,
        len(cards),
        active.id,
    )
    return CatalogRunResult(
        catalog_id=candidate.id,
        catalog_version=candidate.version,
        status="VALIDATING",
        created=len(cards),
    )


def _game_team_for_player(db: Session, player_id: str) -> str | None:
    # Stint vigente -> SourceTeam -> mapping activa -> Team público.
    row = (
        db.query(
            SourceTeamGameTeamMapping.team_id,
            SourceTeamRosterMember.player_id,
        )
        .join(SourceTeamRosterSnapshot, SourceTeamRosterSnapshot.source_team_id == SourceTeamGameTeamMapping.source_team_id)
        .join(SourceTeamRosterMember, SourceTeamRosterMember.roster_snapshot_id == SourceTeamRosterSnapshot.id)
        .filter(SourceTeamGameTeamMapping.valid_to.is_(None))
        .filter(SourceTeamRosterMember.player_id == player_id)
        .order_by(SourceTeamRosterSnapshot.as_of_date.desc())
        .first()
    )
    return row[0] if row else None


def _jersey_numbers_for_catalog(
    db: Session, *, season: int, as_of_date: date | None
) -> dict[tuple[str, str], str]:
    """Resuelve dorsales SOURCE por jugador/franquicia GAME para una edición.

    El dorsal pertenece al roster de una temporada, no a GamePlayerIdentity:
    una misma persona puede cambiar de número o de equipo entre catálogos.
    Se elige el snapshot ACTIVE más reciente hasta la fecha de corte.
    """
    query = (
        db.query(
            SourceTeamRosterMember.player_id,
            SourceTeamGameTeamMapping.team_id,
            SourceTeamRosterMember.jersey_number,
        )
        .join(
            SourceTeamRosterSnapshot,
            SourceTeamRosterSnapshot.id
            == SourceTeamRosterMember.roster_snapshot_id,
        )
        .join(
            SourceTeamGameTeamMapping,
            SourceTeamGameTeamMapping.source_team_id
            == SourceTeamRosterSnapshot.source_team_id,
        )
        .filter(SourceTeamRosterSnapshot.season == season)
        .filter(SourceTeamRosterSnapshot.roster_type == "ACTIVE")
        .filter(SourceTeamGameTeamMapping.valid_to.is_(None))
    )
    if as_of_date is not None:
        query = query.filter(SourceTeamRosterSnapshot.as_of_date <= as_of_date)

    numbers: dict[tuple[str, str], str] = {}
    rows = query.order_by(SourceTeamRosterSnapshot.as_of_date.desc()).all()
    for player_id, team_id, jersey_number in rows:
        number = str(jersey_number or "").strip()
        if number:
            numbers.setdefault((player_id, team_id), number)
    return numbers


def _roster_positions_for_catalog(
    db: Session, *, season: int, as_of_date: date | None
) -> dict[tuple[str, str], str]:
    """Posición del roster activo, normalizada al vocabulario GAME."""
    query = (
        db.query(
            SourceTeamRosterMember.player_id,
            SourceTeamGameTeamMapping.team_id,
            SourceTeamRosterMember.position,
            SourceTeamRosterSnapshot.as_of_date,
        )
        .join(SourceTeamRosterSnapshot, SourceTeamRosterMember.roster_snapshot_id == SourceTeamRosterSnapshot.id)
        .join(SourceTeamGameTeamMapping, SourceTeamGameTeamMapping.source_team_id == SourceTeamRosterSnapshot.source_team_id)
        .filter(SourceTeamRosterSnapshot.season == season)
        .filter(SourceTeamRosterSnapshot.roster_type == "ACTIVE")
        .filter(SourceTeamGameTeamMapping.valid_to.is_(None))
    )
    if as_of_date is not None:
        query = query.filter(SourceTeamRosterSnapshot.as_of_date <= as_of_date)
    positions: dict[tuple[str, str], str] = {}
    for player_id, team_id, source_position, _ in query.order_by(SourceTeamRosterSnapshot.as_of_date.desc()).all():
        normalized = _ROSTER_POSITION_CODES.get(str(source_position or "").strip())
        if normalized:
            positions.setdefault((player_id, team_id), normalized)
    return positions


def _balance_cpu_roster_positions(cards: list[PlayerCardModel]) -> None:
    """Cubre roles de juego ausentes con suplentes compatibles del mismo equipo.

    Solo opera cuando el snapshot no trae un rol de campo y nunca usa pitchers.
    Es un fallback V1 para que las 30 franquicias BASE sean jugables desde la
    primera corrida; el gate posterior continúa rechazando cualquier caso que
    no pueda resolver de forma conservadora.
    """
    by_team: dict[str, list[PlayerCardModel]] = {}
    for card in cards:
        if card.team_id:
            by_team.setdefault(card.team_id, []).append(card)
    for team_cards in by_team.values():
        for required in FIELD_SLOT_ORDER:
            if any(card.position == required and card.is_batter for card in team_cards):
                continue
            donors = _COVERAGE_DONORS.get(required, ())
            candidates = [
                card for card in team_cards
                if card.is_batter and card.position in donors
                and sum(1 for peer in team_cards if peer.position == card.position and peer.is_batter) > 1
            ]
            if candidates:
                min(candidates, key=lambda card: (card.overall, card.id)).position = required
        # No se inventa una alineación: si no quedó completa, el gate de
        # promoción la reportará junto con la franquicia afectada.
        if build_batting_lineup([card for card in team_cards if card.is_batter]) is None:
            logger.warning("roster CPU sin cobertura suficiente para equipo=%s", team_cards[0].team_id)


_BATTING_FIELDS = (
    "contact_rating",
    "power_rating",
    "vision_rating",
    "clutch_rating",
)
_RATING_FIELDS = (
    "contact_rating",
    "power_rating",
    "vision_rating",
    "clutch_rating",
    "velocity_rating",
    "control_rating",
    "movement_rating",
    "stuff_rating",
    "overall_rating",
)


def _resolve_rating_profile(
    db: Session,
    card_edition: CardEdition,
    profile: CardGenerationProfile,
    player_id: str,
) -> CardRatingProfile | None:
    """CardRatingProfile autoritativo, determinista y del mismo snapshot.

    Identidad = (player, edición, role) + rating_policy_version que la edición
    declara. La uq_card_rating_profiles_identity garantiza a lo sumo un perfil
    por esa tupla, sin depender de orden temporal de inserción. Si la edición
    no declara política (legacy) se devuelve None y la publicación usa el
    CardGenerationProfile como puente de compatibilidad (frontera a revisar).
    """
    if profile.player_ratings_id is None or profile.role is None:
        return None
    if card_edition.rating_policy_version is None:
        return None
    return (
        db.query(CardRatingProfile)
        .filter(
            CardRatingProfile.player_id == player_id,
            CardRatingProfile.card_edition_id == card_edition.id,
            CardRatingProfile.role == profile.role,
            CardRatingProfile.rating_policy_version
            == card_edition.rating_policy_version,
            CardRatingProfile.source_player_ratings_id == profile.player_ratings_id,
        )
        .one_or_none()
    )


def _resolve_published_eligibility(
    card_edition: CardEdition,
    rating_profile: CardRatingProfile | None,
) -> str | None:
    """Lee la decisión materializada que una edición moderna declaró.

    La publicación nunca recalcula evidencia: una policy declarada exige un
    CardRatingProfile con la misma versión y un estado conocido. ``None`` se
    reserva exclusivamente para ediciones legacy sin policy de eligibility.

    Fail-closed: solo reconoce políticas registradas y el contrato BASE-only
    de eligibility_policies.py. Una versión desconocida, o asignada a un tipo
    de edición incompatible, es error aunque la metadata coincida literalmente.
    """
    declared_version = card_edition.eligibility_policy_version
    if declared_version is None:
        return None
    if card_edition.edition_type != CardEditionType.BASE:
        raise ValueError(
            "eligibility_policy_version sólo está implementada para edición BASE"
        )
    if ELIGIBILITY_POLICIES.get(declared_version) is None:
        raise ValueError(f"sin política de elegibilidad para {declared_version}")
    if rating_profile is None:
        raise ValueError(
            "edición declara eligibility policy pero no existe CardRatingProfile"
        )
    metadata = rating_profile.metadata_payload or {}
    if not isinstance(metadata, dict):
        raise ValueError("CardRatingProfile con metadata de eligibility inválida")
    eligibility = metadata.get("eligibility")
    if not isinstance(eligibility, dict):
        raise ValueError("CardRatingProfile sin eligibility materializada")
    if eligibility.get("policy_version") != declared_version:
        raise ValueError(
            "eligibility materializada no coincide con la policy de CardEdition"
        )
    status = eligibility.get("status")
    if status not in {ELIGIBLE, PROVISIONAL, INELIGIBLE}:
        raise ValueError(f"estado de eligibility inválido: {status}")
    return status


def _resolve_published_rarity(
    db: Session,
    card_edition: CardEdition,
    profile: CardGenerationProfile,
    final_overall: int,
):
    """Rareza publicada: legacy si la edición no declara política; si la
    declara, resolución obligatoria sobre el OVR final publicado (nunca COMMON
    silencioso). El tier se recalcula sobre la población del mismo snapshot
    (rating_distribution_id persistido en generación); el tier histórico de
    metadata solo queda como provenance.
    """
    if card_edition.rarity_policy_version is None:
        return profile.calculated_rarity
    distribution_id = (profile.calculation_metadata or {}).get(
        "rating_distribution_id"
    )
    if distribution_id is None:
        raise ValueError(
            "generation profile sin rating_distribution_id; "
            "no se puede resolver el tier final"
        )
    distribution = db.get(RatingDistribution, distribution_id)
    if distribution is None:
        raise ValueError(f"rating_distribution inexistente: {distribution_id}")
    tier = final_performance_tier(final_overall, distribution)
    return resolve_card_rarity(
        card_edition,
        final_overall=final_overall,
        performance_tier=tier.performance_tier,
    )


def _best_role_overall(db: Session, card_edition: CardEdition, eligible: list):
    """``(overall, rareza)`` del mejor rol entre los que forman la carta.

    Ambos valores salen siempre del mismo rol: la rareza compara ese overall
    con la población de su rol. Gana el overall más alto y, si empatan, la
    rareza mayor. Con un solo rol devuelve los suyos.
    """
    options = []
    for profile, rating_profile in eligible:
        source = rating_profile if rating_profile is not None else profile
        rarity = _resolve_published_rarity(
            db, card_edition, profile, source.overall_rating
        )
        options.append((source.overall_rating, rarity))
    return max(
        options, key=lambda option: (option[0], _POOL_RARITIES.index(option[1]))
    )


def _card_from_profile(
    catalog,
    card_edition: CardEdition,
    profile,
    player,
    game_team_id: str,
    rating_profile: CardRatingProfile | None = None,
    rarity=None,
    pitcher_stats: PitcherSeasonStats | None = None,
    jersey_number: str | None = None,
    roster_position: str | None = None,
    batting_source: CardRatingProfile | CardGenerationProfile | None = None,
    overall_rating: int | None = None,
) -> PlayerCardModel | None:
    source = rating_profile if rating_profile is not None else profile
    values = {field: getattr(source, field) for field in _RATING_FIELDS}
    if batting_source is not None:
        # Dos vías: el bateo sale de su propio perfil. Repertorio y
        # procedencia siguen siendo los del perfil principal (PITCHER); el
        # overall y la rareza llegan resueltos por ``_best_role_overall``.
        for field in _BATTING_FIELDS:
            values[field] = getattr(batting_source, field)
    overall = values["overall_rating"] if overall_rating is None else overall_rating
    if not 0 <= overall <= 99:
        return None
    identity = player.game_identity
    is_two_way = (
        (values["velocity_rating"] or 0) > 0
        and (values["power_rating"] or 0) > 0
        and (values["contact_rating"] or 0) > 0
    )
    position = roster_position or player.primary_position or "UT"
    if batting_source is not None:
        position = Position.TWO_WAY.value
    elif _is_two_way_player(player) and profile.role == "PITCHER":
        position = "P"
    elif (
        _is_two_way_player(player)
        and profile.role == "BATTER"
        and position in PITCHER_POSITIONS
    ):
        position = "DH"
    if is_two_way:
        position = "TWP" if position in ("SP", "RP", "P") else position
    elif position in PITCHER_POSITIONS:
        position = classify_pitcher_role(
            position,
            games=getattr(pitcher_stats, "games", None),
            starts=getattr(pitcher_stats, "starts", None),
        )
    # DATA-STUFF-001B-1 — materializar Stuff desde el perfil autoritativo.
    #
    # `stuff_rating` ya viajaba en `_RATING_FIELDS` pero nunca llegaba a la
    # carta: toda carta publicada caía en el server_default 70, es decir Stuff
    # exactamente neutro para toda la flota. El motor consumía una política
    # (k=.30 / α=.50) que el catálogo silenciaba — 392/404 pitchers ACTIVE con
    # authoritativa != 70.
    #
    # `stuff_rating` es NULL por diseño para role BATTER (CHECK de role-shape),
    # y la columna de la carta es NOT NULL: por eso el fallback es el baseline
    # exacto (delta 0, supresión 0) y no un 0, que sesgaría la flota de bateo.
    stuff = values["stuff_rating"]
    # GAMEPLAY-RATING-002 (opción A, 2026-10-01) — Clutch es un placeholder
    # explícito, no un atributo con efecto: el motor no lo lee (el `calculator`
    # sólo consume contacto/poder/visión) y `ratings-2.0` no tiene datos
    # situacionales para derivarlo (`clutch_evidence` = 0/869 filas).
    #
    # Aun así, `or 0` era incorrecto: `clutch_rating` es NULL por diseño para
    # role PITCHER (CHECK de role-shape), así que los 404 pitchers quedaban en
    # el piso del rango en vez del neutral. 0 no es "sin dato": es el peor
    # Clutch posible, y si alguna vez se cablea (dirección B, leverage
    # situacional) arrancaría con el peor valor del dominio.
    #
    # Se materializa CLUTCH_NEUTRAL_RATING (70), que es lo que ya producen los
    # batters vía `calculate_batter_clutch()`: la columna queda consistente
    # entre roles sin afirmar una señal que no existe.
    clutch = values["clutch_rating"]
    return PlayerCardModel(
        id=_new_id(),
        team_id=game_team_id,
        name=identity.display_name,
        # El roster es la fuente autoritativa del dorsal de esta edición. La
        # identidad sólo conserva un fallback legacy para cartas sin snapshot.
        number=jersey_number or identity.default_jersey_number or "00",
        position=position,
        overall=overall,
        rarity=rarity,
        is_two_way=is_two_way,
        # PlayerCard conserva el contrato numérico del motor; los N/A del
        # perfil estadístico se materializan aquí, no en el perfil.
        power=values["power_rating"] or 0,
        contact=values["contact_rating"] or 0,
        velocity=values["velocity_rating"] or 0,
        control=values["control_rating"] or 0,
        movement=values["movement_rating"] or 0,
        vision=values["vision_rating"] or 0,
        clutch=int(clutch) if clutch is not None else CLUTCH_NEUTRAL_RATING,
        stuff=int(stuff) if stuff is not None else STUFF_BASELINE,
        repertoire=profile.repertoire_payload,
        player_id=player.id,
        player_season_id=profile.player_season_id,
        generation_profile_id=profile.id,
        card_rating_profile_id=source.id if rating_profile is not None else None,
        edition_type=catalog.edition_type,
        edition_version=catalog.version,
        season=catalog.season,
        is_active=False,
        is_pack_eligible=False,
        published_at=None,
        rating_model_version=profile.rating_model_version,
        game_identity_id=identity.id,
        catalog_id=catalog.id,
        card_edition_id=card_edition.id,
    )


def _validate_rows(rows: list[PlayerCardModel]) -> list[str]:
    issues: list[str] = []
    if not rows:
        issues.append("sin candidatos válidos para publicar")
    for card in rows:
        for field_name, label in (
            ("overall", "overall"),
            ("power", "power"),
            ("contact", "contact"),
            ("velocity", "velocity"),
            ("control", "control"),
            ("movement", "movement"),
            ("vision", "vision"),
            ("clutch", "clutch"),
            ("stuff", "stuff"),
        ):
            value = getattr(card, field_name) or 0
            if not 0 <= value <= 99:
                issues.append(f"{label} fuera de rango: {value}")
        # `getattr(...) or 0` de arriba enmascararía un None como 0 (dentro de
        # rango). `player_cards.stuff` es NOT NULL y su ausencia es exactamente
        # el silent-default que DATA-STUFF-001 cerró, así que se valida aparte.
        if card.stuff is None:
            issues.append(f"stuff sin materializar: {card.name}")
        # Mismo masking para clutch (GAMEPLAY-RATING-002): debe llegar el
        # neutral explícito, nunca quedar en None ni en el piso del rango.
        if card.clutch is None:
            issues.append(f"clutch sin materializar: {card.name}")
        if card.repertoire and len(card.repertoire) > 4:
            issues.append(f"repertorio excede 4 pitches: {card.name}")
        if not card.game_identity_id or not card.team_id:
            issues.append(f"carta sin identidad pública o equipo: {card.name}")
    return issues


# ---------- Validadores derivados (plan V2 §53-§54) ----------------------

# Las drop rates activas (PackService.PACK_RATES) requieren los cinco tiers:
# BRONZE usa COMMON/BRONZE/SILVER, GOLD BRONZE/SILVER/GOLD/DIAMOND, DIAMOND
# SILVER/GOLD/DIAMOND. El pool debe proveer al menos una carta por tier.
_POOL_RARITIES = (
    CardRarity.COMMON,
    CardRarity.BRONZE,
    CardRarity.SILVER,
    CardRarity.GOLD,
    CardRarity.DIAMOND,
)


def validate_pack_pool(
    db: Session,
    *,
    season: int,
    edition_type: str = "BASE",
    required_rarities: Iterable[CardRarity] | None = None,
    catalog_id: str | None = None,
    require_pack_eligible: bool = True,
) -> ValidationResult:
    """Pack pool: catálogo ACTIVE, cartas elegibles y pool no vacío por rarity.

    Ninguna carta legacy/semilla entra al pool: solo las del catálogo ACTIVE
    con is_pack_eligible. Valida además que cada rarity requerida (por defecto
    las cinco de las drop rates activas) tenga al menos una carta elegible.

    Con catalog_id apunta a un catálogo concreto (candidato VALIDATING); con
    require_pack_eligible=False el gate se evalúa sobre todo el catálogo,
    ignorando los flags: las cartas del candidato aún no son pack-elegibles y
    lo serán al promover.
    """
    rarities = tuple(required_rarities) if required_rarities is not None else _POOL_RARITIES
    if catalog_id is not None:
        catalog = db.get(CardCatalog, catalog_id)
        if catalog is None:
            return ValidationResult(ok=False, detail=[f"catálogo inexistente: {catalog_id}"])
    else:
        active = _active_catalog(db, season=season, edition_type=edition_type)
        if active is None:
            return ValidationResult(ok=False, detail=["sin catálogo ACTIVE"])
        catalog = active
    detail = [f"catálogo {catalog.status} {catalog.id} v{catalog.version}"]
    cards = (
        db.query(PlayerCardModel)
        .filter(PlayerCardModel.catalog_id == catalog.id)
        .all()
    )
    if not cards:
        return ValidationResult(ok=False, detail=detail + ["catálogo sin cartas"])
    if require_pack_eligible:
        pack_eligible = [c for c in cards if c.is_pack_eligible]
        ineligible = len(cards) - len(pack_eligible)
        if ineligible:
            detail.append(f"{ineligible} cartas del catálogo sin is_pack_eligible")
    else:
        pack_eligible = list(cards)
    detail.append(f"cartas={len(cards)} elegibles={len(pack_eligible)}")
    rarity_counts: dict[str, int] = {}
    for rarity in rarities:
        count = sum(1 for c in pack_eligible if c.rarity == rarity)
        rarity_counts[rarity.name] = count
        if count == 0:
            detail.append(f"pool sin cartas elegibles para {rarity.name}")
    detail.append("pool por rarity: " + "; ".join(
        f"{name}={count}" for name, count in rarity_counts.items()
    ))
    return ValidationResult(
        ok=(len(pack_eligible) == len(cards)) and not any(v == 0 for v in rarity_counts.values()),
        detail=detail,
    )


def validate_cpu_rosters(
    db: Session, *, season: int, edition_type: str = "BASE", catalog_id: str | None = None
) -> ValidationResult:
    """Cada franquicia mapeada debe poder iniciar una partida contra CPU."""
    if catalog_id is not None:
        catalog = db.get(CardCatalog, catalog_id)
        if catalog is None:
            return ValidationResult(ok=False, detail=[f"catálogo inexistente: {catalog_id}"])
    else:
        active = _active_catalog(db, season=season, edition_type=edition_type)
        if active is None:
            return ValidationResult(ok=False, detail=["sin catálogo ACTIVE"])
        catalog = active
    rows = (
        db.query(SourceTeamGameTeamMapping.team_id)
        .filter(SourceTeamGameTeamMapping.valid_to.is_(None))
        .all()
    )
    cards = (
        db.query(PlayerCardModel)
        .filter(PlayerCardModel.catalog_id == catalog.id)
        .all()
    )
    return validate_cpu_roster_coverage(cards, (team_id for (team_id,) in rows))


def validate_starter_packs(
    db: Session, *, season: int, edition_type: str = "BASE", catalog_id: str | None = None
) -> ValidationResult:
    """Verifica que el onboarding pueda construir el starter pack real."""
    if catalog_id is not None:
        catalog = db.get(CardCatalog, catalog_id)
        if catalog is None:
            return ValidationResult(ok=False, detail=[f"catálogo inexistente: {catalog_id}"])
    else:
        catalog = _active_catalog(db, season=season, edition_type=edition_type)
        if catalog is None:
            return ValidationResult(ok=False, detail=["sin catálogo ACTIVE"])
    cards = (
        db.query(PlayerCardModel)
        .filter(PlayerCardModel.catalog_id == catalog.id)
        .all()
    )
    rows = (
        db.query(SourceTeamGameTeamMapping.team_id)
        .filter(SourceTeamGameTeamMapping.valid_to.is_(None))
        .all()
    )
    return validate_starter_pack_coverage(cards, (team_id for (team_id,) in rows))
