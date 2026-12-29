from pydantic import BaseModel, ConfigDict, Field
from typing import List, Optional
from app.models.card import CardRarity


class TeamBaseSchema(BaseModel):
    id: str
    name: str
    city: str
    primary_color: str
    secondary_color: str

    model_config = ConfigDict(from_attributes=True)


class TacticCardSchema(BaseModel):
    id: str
    name: str
    target_role: str
    description: Optional[str] = None

    model_config = ConfigDict(from_attributes=True)


class PitchAttributeSchema(BaseModel):
    pitch_type: str = Field(..., example="4-SEAM")
    # El repertorio V1 identifica los pitcheos reales y su uso, pero todavía
    # no calcula atributos por pitcheo. Los atributos globales de la carta
    # siguen siendo la fuente de verdad del motor hasta que exista esa
    # política. Mantenerlos opcionales permite servir tanto cartas legacy
    # (con atributos específicos) como cartas generadas por el ETL V1.
    velocity: Optional[int] = Field(default=None, ge=50, le=102)
    control: Optional[int] = Field(default=None, ge=1, le=99)
    movement: Optional[int] = Field(default=None, ge=1, le=99)

    model_config = ConfigDict(from_attributes=True)


class PlayerCardSchema(BaseModel):
    id: str
    team_id: Optional[str] = None
    team_abbreviation: Optional[str] = None
    team_name: Optional[str] = None
    team_primary_color: Optional[str] = None
    team_secondary_color: Optional[str] = None
    name: str
    number: str
    position: str
    overall: int
    rarity: CardRarity
    is_two_way: bool
    # Identidad física para UI y futuras reglas de matchup. ``S`` significa
    # switch hitter; las cartas legacy pueden no tener todavía estos datos.
    bat_side: Optional[str] = None
    throw_hand: Optional[str] = None
    
    # Atributos de Bateo
    power: int
    contact: int
    
    # Atributos de Pitcheo
    velocity: int
    control: int
    movement: int = 50
    # Overall sólo de pitcheo, para elegir pitcher. ``None`` en bateadores.
    pitching_overall: Optional[int] = None
    # Overall sólo de bateo, para elegir DH. ``None`` en pitchers puros.
    batting_overall: Optional[int] = None
    
    # Repertorio de lanzamientos (opcional para bateadores puros)
    repertoire: Optional[List[PitchAttributeSchema]] = []

    model_config = ConfigDict(from_attributes=True)


class TeamRosterResponseSchema(BaseModel):
    team: TeamBaseSchema
    total_players: int
    roster: List[PlayerCardSchema]
