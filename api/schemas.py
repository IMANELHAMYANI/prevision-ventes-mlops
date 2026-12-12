"""Contrat de l'API : schemas d'entree (valides strictement) et de sortie."""
from datetime import date
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


def verifier_lundi(v: date) -> date:
    if v.weekday() != 0:
        raise ValueError("la semaine doit commencer un lundi")
    return v


class Scenario(BaseModel):
    """Hypotheses optionnelles pour simuler une semaine differente de celle prevue."""
    model_config = ConfigDict(extra="forbid")
    promo_moy: Optional[float] = Field(None, ge=0, le=1000, description="nombre moyen d'articles en promotion")
    part_jours_promo: Optional[float] = Field(None, ge=0, le=1, description="part des jours ouverts en promotion")
    n_jours_ouverts: Optional[int] = Field(None, ge=0, le=7, description="jours d'ouverture prevus")
    nb_feries: Optional[int] = Field(None, ge=0, le=7, description="jours feries dans la semaine")


class DemandePrevision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store_nbr: int = Field(..., ge=1, le=54, examples=[44])
    family: str = Field(..., min_length=2, max_length=40, examples=["PRODUCE"])
    semaine: date = Field(..., description="lundi de la semaine a prevoir", examples=["2017-06-05"])
    scenario: Optional[Scenario] = None

    @field_validator("family")
    @classmethod
    def majuscules(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("semaine")
    @classmethod
    def lundi(cls, v: date) -> date:
        return verifier_lundi(v)


class DemandeMagasin(BaseModel):
    model_config = ConfigDict(extra="forbid")
    store_nbr: int = Field(..., ge=1, le=54, examples=[44])
    semaine: date = Field(..., examples=["2017-06-05"])

    @field_validator("semaine")
    @classmethod
    def lundi(cls, v: date) -> date:
        return verifier_lundi(v)


class Prevision(BaseModel):
    store_nbr: int
    family: str
    semaine: date
    prevision: float = Field(..., description="ventes les plus probables de la semaine")
    commande_conseillee: float = Field(..., description="prevision x coefficient de commande du rayon")
    coefficient_commande: float
    regle_actuelle: float = Field(..., description="moyenne des 4 dernieres semaines (regle de l'enseigne)")
    ventes_reelles: Optional[float] = Field(None, description="connues seulement pour une semaine passee")
    ecart_cout_mad: Optional[float] = Field(None, description="cout regle - cout commande conseillee (MAD), si ventes connues")
    perissable: bool
    scenario_applique: bool
    promo_prevue: float = Field(..., description="nombre moyen d'articles en promotion prevu cette semaine")
    jours_ouverts: int
    feries: int


class ReponsePrevision(Prevision):
    version_modele: str
    id_requete: str


class ReponseMagasin(BaseModel):
    store_nbr: int
    semaine: date
    lignes: list[Prevision]
    total_commande: float
    total_regle_actuelle: float
    ecart_cout_total_mad: Optional[float]
    version_modele: str
    id_requete: str


class PointHistorique(BaseModel):
    semaine: date
    ventes_reelles: Optional[float]
    prevision: float
    regle_actuelle: float
