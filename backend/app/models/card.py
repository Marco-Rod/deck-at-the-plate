"""
Modelos de cartas del juego
============================
Define las dos entidades principales de cartas:
  - PlayerCardModel: Carta de jugador con atributos de bateo y/o pitcheo y su repertorio.
  - TacticCard: Carta táctica con efectos JSON aplicables durante el at-bat.

Convención de atributos en el modelo (inglés, columnas DB):
  Bateo  : contact, power
  Pitcheo: velocity, control, movement

El motor del juego (engine/) usa los mismos conceptos en español.
El módulo engine/attribute_mapper.py se encarga de la traducción.
"""
from sqlalchemy import (
    Column,
    String,
    Integer,
    SmallInteger,
    Boolean,
    CheckConstraint,
    Enum,
    UniqueConstraint,
    ForeignKey,
    JSON,
    DateTime,
)
from sqlalchemy.orm import relationship
import enum
from app.database import Base
from app.core.card_ratings import batting_overall, pitching_overall
from app.core.enums import PITCHER_POSITIONS
from app.core.time import utcnow
from app.models.player import Player


class CardRarity(str, enum.Enum):
    COMMON = "COMMON"
    BRONZE = "BRONZE"
    SILVER = "SILVER"
    GOLD = "GOLD"
    DIAMOND = "DIAMOND"


class PlayerCardModel(Base):
    __tablename__ = "player_cards"
    __table_args__ = (
        CheckConstraint("vision >= 0 AND vision <= 99", name="ck_player_cards_vision_range"),
        CheckConstraint("clutch >= 0 AND clutch <= 99", name="ck_player_cards_clutch_range"),
        CheckConstraint("stuff >= 0 AND stuff <= 99", name="ck_player_cards_stuff_range"),
        # Catálogo versionado: una misma persona puede tener varias ediciones,
        # pero (player_id, season, edition_type, edition_version) es único.
        UniqueConstraint(
            "player_id", "card_edition_id", name="uq_player_cards_player_edition"
        ),
        CheckConstraint("season IS NULL OR (season >= 1900 AND season <= 2100)", name="ck_player_cards_season_range"),
        CheckConstraint("edition_version >= 1", name="ck_player_cards_edition_version"),
    )

    id = Column(String, primary_key=True, index=True)
    # Franquicia GAME (Team público, UUID). Legacy apunta al equipo de origen.
    team_id = Column(String(36), ForeignKey("teams.id"), nullable=True, index=True)
    name = Column(String, nullable=False)
    number = Column(String, default="00")
    position = Column(String, nullable=False)  # "SP", "RP", "TWP", "DH", "CF", etc.
    overall = Column(Integer, nullable=False)   # 58 a 99
    rarity = Column(Enum(CardRarity), default=CardRarity.COMMON, nullable=False)

    # Flag para jugadores con atributos dobles (Bateo + Pitcheo, ej. Shohei Ohtani)
    is_two_way = Column(Boolean, default=False)

    # Atributos de Bateo (0-99)
    power = Column(Integer, default=50)
    contact = Column(Integer, default=50)
    # Atributos de Bateo — nuevos (0-99), persistidos tras el backfill (migración).
    # Columnas persistidas; el mapper las consume directo (backfill completado).
    vision = Column(Integer, nullable=False, default=50)
    clutch = Column(Integer, nullable=False, default=50)

    # Atributos de Pitcheo (0-99)
    velocity = Column(Integer, default=50)
    control = Column(Integer, default=50)
    movement = Column(Integer, default=50)  # Movimiento/quiebre del lanzamiento
    # Stuff del pitcher (0-99): contact-quality suppression (GAMEPLAY-ENGINE-003B).
    # Columna persistida desde ratings-2.0 (player_ratings.stuff_rating) vía
    # app/seeds/backfill_cards.py. server_default = STUFF_BASELINE (70) para que
    # una carta sin Stuff publicado sea exactamente neutra (delta = 0).
    stuff = Column(Integer, nullable=False, default=70)

    # Repertorio de pitcheos (Solo para pitchers y two-way players)
    # Estructura JSON guardada en DB:
    # [
    #   {"pitch_type": "4-SEAM", "velocity": 96, "control": 92, "movement": 88},
    #   {"pitch_type": "SLIDER", "velocity": 85, "control": 88, "movement": 94},
    #   {"pitch_type": "CURVE", "velocity": 78, "control": 80, "movement": 90}
    # ]
    repertoire = Column(JSON, nullable=True, default=list)

    # --- Campos de migración (additivos; No-borrar name/team/number/position en V1) ---
    # Snapshot estadístico/fuente usado al generar la carta. Nullable para legacy/manuales.
    player_id = Column(String(36), ForeignKey("players.id"), nullable=True, index=True)
    player_season_id = Column(String(36), ForeignKey("player_seasons.id"), nullable=True, index=True)
    generation_profile_id = Column(String(36), ForeignKey("card_generation_profiles.id"), nullable=True, index=True)
    # Tipo de edición: "BASE", "ALL_STAR", etc. Legado: columna `edition`.
    edition_type = Column(String(50), nullable=False, default="BASE", index=True)
    # Versión de la edición dentro del mismo tipo (inmutable al publicar).
    edition_version = Column(Integer, nullable=False, default=1)
    # Temporada del catálogo. Nullable por compatibilidad con cartas legacy sin Player.
    season = Column(SmallInteger, nullable=True, index=True)
    # Publicación: activas en el catálogo actual y elegibles para packs/starter.
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    is_pack_eligible = Column(Boolean, nullable=False, default=True, index=True)
    published_at = Column(DateTime(timezone=True), nullable=True, index=True)
    # Snapshot legible del algoritmo de ratings (duplicación deliberada para auditoría).
    rating_model_version = Column(String(30), nullable=True, index=True)
    # V2: identidad pública del pelotero (cara del jugador en el juego) y
    # catálogo publicado que originó la carta (NULL en legacy/semilla).
    game_identity_id = Column(
        String(36),
        ForeignKey("game_player_identities.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    catalog_id = Column(
        String(36),
        ForeignKey("card_catalogs.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    card_edition_id = Column(
        String(36),
        ForeignKey("card_editions.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    # Fuente autoritativa de atributos del rating de la carta. Nullable:
    # legacy (ratings-1.0) y cortes sin CardRatingProfile publican desde
    # CardGenerationProfile.
    card_rating_profile_id = Column(
        String(36),
        ForeignKey("card_rating_profiles.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )

    # Relaciones
    team = relationship("Team", back_populates="cards")
    inventories = relationship("UserCardInventory", back_populates="card")
    player = relationship("Player")
    game_identity = relationship("GamePlayerIdentity", back_populates="cards")
    catalog = relationship("CardCatalog", back_populates="cards")
    card_edition = relationship("CardEdition", back_populates="cards")
    card_rating_profile = relationship("CardRatingProfile")

    @property
    def is_pitcher(self) -> bool:
        """Determina si la carta puede lanzar en el juego."""
        return self.position in PITCHER_POSITIONS or self.is_two_way

    @property
    def is_batter(self) -> bool:
        """Determina si la carta puede batear en el juego."""
        return self.position not in PITCHER_POSITIONS or self.is_two_way

    @property
    def pitching_overall(self) -> int | None:
        """Overall como lanzador; ``None`` si la carta no puede lanzar."""
        return pitching_overall(self) if self.is_pitcher else None

    @property
    def batting_overall(self) -> int | None:
        """Overall como bateador; ``None`` si la carta no puede batear."""
        return batting_overall(self) if self.is_batter else None

    @property
    def team_abbreviation(self) -> str | None:
        """Abreviatura pública para presentar la franquicia sin exponer su UUID."""
        return self.team.abbreviation if self.team is not None else None

    @property
    def team_name(self) -> str | None:
        """Nombre público de la franquicia de la carta."""
        return self.team.name if self.team is not None else None

    @property
    def team_primary_color(self) -> str | None:
        """Color primario de la franquicia para renderizar la carta."""
        return self.team.primary_color if self.team is not None else None

    @property
    def team_secondary_color(self) -> str | None:
        """Color secundario de la franquicia para renderizar la carta."""
        return self.team.secondary_color if self.team is not None else None

    @property
    def bat_side(self) -> str | None:
        """Mano declarada al batear (L/R/S) de la identidad del jugador."""
        bats = self.player.bats if self.player is not None else None
        return bats.value if bats is not None else None

    @property
    def throw_hand(self) -> str | None:
        """Mano declarada al lanzar (L/R) de la identidad del jugador."""
        throws = self.player.throws if self.player is not None else None
        return throws.value if throws is not None else None

    def get_pitch_stats(self, pitch_type_name: str) -> dict | None:
        """
        Retorna las estadísticas individuales de un picheo específico del repertorio.
        Si es IBB (Base intencional) otorga un objeto por defecto.
        """
        if pitch_type_name == "IBB":
            return {"pitch_type": "IBB", "velocity": 60, "control": 99, "movement": 0}

        if not self.repertoire:
            return None

        for pitch in self.repertoire:
            if pitch.get("pitch_type") == pitch_type_name:
                return pitch
        return None
    
    def validate_repertoire(self) -> bool:
        """
        Valida que el repertorio no tenga más de 4 pitcheos únicos.
        Retorna True si es válido, False si excede el límite.
        """
        if not self.repertoire:
            return True
        
        # Limitar a máximo 4 pitcheos únicos
        if len(self.repertoire) > 4:
            return False
        
        # Verificar que no hay duplicados
        pitch_types = [p.get("pitch_type") for p in self.repertoire]
        return len(pitch_types) == len(set(pitch_types))

    @staticmethod
    def get_rarity_by_overall(overall: int) -> "CardRarity":
        """
        Asigna rareza automáticamente basada en el overall del jugador.
        
        Mapeo:
        - 90-99: DIAMOND (Élite)
        - 85-89: GOLD (Estelar)
        - 80-84: SILVER (Muy Bueno)
        - 75-79: BRONZE (Bueno)
        - < 75: COMMON (Base)
        """
        if overall >= 90:
            return CardRarity.DIAMOND
        elif overall >= 85:
            return CardRarity.GOLD
        elif overall >= 80:
            return CardRarity.SILVER
        elif overall >= 75:
            return CardRarity.BRONZE
        else:
            return CardRarity.COMMON


class TacticCard(Base):
    __tablename__ = "tactic_cards"

    id = Column(String, primary_key=True, index=True)
    name = Column(String, nullable=False)
    category = Column(String, nullable=False)  # "BUFF", "DEBUFF", "INFO"
    target_role = Column(String, nullable=False)  # "BATTER", "PITCHER"
    effects = Column(JSON, nullable=False)
    description = Column(String, nullable=True)
    # Versión del contrato de `effects`. Permite evolucionar sin romper cartas tácticas.
    effect_schema_version = Column(Integer, nullable=False, default=1)
