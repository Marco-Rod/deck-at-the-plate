"""Operaciones explícitas sobre ediciones de cartas."""

from datetime import date

from sqlalchemy.orm import Session

from app.models import (
    CardCatalog,
    CardEdition,
    CardEditionSourceType,
    CardEditionType,
)
from etl.services.card_rating_policies import BASE_RATING_POLICY_VERSION
from etl.services.base_eligibility_policy import BASE_ELIGIBILITY_POLICY_VERSION
from etl.services.rarity_policies import RARITY_POLICY_VERSION


SYSTEM_BASE_EDITION_VERSION = "edition-1.0"


def resolve_base_edition_for_cut(
    db: Session, *, season: int, data_end_date: date
) -> CardEdition:
    """Edición BASE que corresponde a una fecha de corte estadístico.

    Una edición representa como máximo un catálogo inmutable, así que otro
    corte de la misma temporada necesita su propia edición. El primer corte usa
    ``edition-1.0``; los siguientes, una versión derivada de la fecha, para que
    repetir el mismo corte resuelva siempre la misma edición.
    """
    cut_version = f"edition-{data_end_date.isoformat()}"
    cut_edition = (
        db.query(CardEdition)
        .filter_by(season=season, code=f"{season}_BASE", version=cut_version)
        .one_or_none()
    )
    if cut_edition is None:
        first = ensure_system_base_edition(db, season=season)
        catalog = (
            db.query(CardCatalog)
            .filter(CardCatalog.card_edition_id == first.id)
            .one_or_none()
        )
        # Un catálogo FAILED nunca se publicó: se reconstruye en su edición.
        if (
            catalog is None
            or catalog.status == "FAILED"
            or catalog.data_end_date == data_end_date
        ):
            return first
    return ensure_system_base_edition(db, season=season, version=cut_version)


def ensure_system_base_edition(
    db: Session, *, season: int, version: str = SYSTEM_BASE_EDITION_VERSION
) -> CardEdition:
    """Crea/resuelve idempotentemente la edición BASE del flujo normal."""
    identity = {
        "season": season,
        "code": f"{season}_BASE",
        "version": version,
    }
    edition = db.query(CardEdition).filter_by(**identity).one_or_none()
    if edition is None:
        edition = CardEdition(
            **identity,
            name=f"{season} Base Set",
            edition_type=CardEditionType.BASE,
            is_active=True,
            source_type=CardEditionSourceType.SYSTEM,
            source_reference="card-catalog:base",
            rating_policy_version=BASE_RATING_POLICY_VERSION,
            rarity_policy_version=RARITY_POLICY_VERSION,
            eligibility_policy_version=BASE_ELIGIBILITY_POLICY_VERSION,
            metadata_payload={"policy": "SYSTEM_BASE"},
        )
        db.add(edition)
        db.flush()
    elif (
        edition.edition_type != CardEditionType.BASE
        or edition.source_type != CardEditionSourceType.SYSTEM
    ):
        raise ValueError("la identidad BASE existente tiene provenance incompatible")
    if edition.rating_policy_version is None:
        edition.rating_policy_version = BASE_RATING_POLICY_VERSION
    if edition.rarity_policy_version is None:
        edition.rarity_policy_version = RARITY_POLICY_VERSION
    return edition
