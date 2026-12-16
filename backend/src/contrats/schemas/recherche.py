from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class RechercheRequete(BaseModel):
    texte: str = Field(min_length=1)
    top_k: int = Field(default=10, ge=1, le=100)
    seuil: float | None = Field(default=None, ge=0, le=1)
    categorie: str | None = None
    couleur: str | None = None
    format_fichier: str | None = None


class ResultatRecherche(BaseModel):
    id: str
    score: float
    extrait: str
    metadonnees: dict


class RechercheReponse(BaseModel):
    resultats: list[ResultatRecherche]
    nb_total: int
    temps_ms: float


class ModeleInfo(BaseModel):
    id: str
    nom: str
    metadonnees: dict


class EtapeImportation(BaseModel):
    id: str
    titre: str
    statut: Literal["terminee", "en_attente", "a_venir", "en_cours", "echec"]
    duree_ms: int | None = Field(default=None, ge=0)
    tokens_entree: int | None = Field(default=None, ge=0)
    tokens_sortie: int | None = Field(default=None, ge=0)
    tokens_total: int | None = Field(default=None, ge=0)
    tokens_complets: bool = True
    nombre_modeles_termines: int = Field(default=0, ge=0)
    nombre_modeles_total: int = Field(default=0, ge=0)
    modeles_termines: list[str] = Field(default_factory=list)


class ImportationProgression(BaseModel):
    id: str
    date_creation: datetime
    statut: Literal["en_attente_traitement", "en_cours", "terminee", "echec"]
    nombre_modeles: int
    fichiers_modeles: list[str]
    etapes: list[EtapeImportation]
    message: str


class ImportationReponse(BaseModel):
    importation: ImportationProgression
    modeles: list[ModeleInfo]


class DescriptionVueInfo(BaseModel):
    nom: str
    description: str


class ModeleDetail(ModeleInfo):
    par_vue: list[DescriptionVueInfo]
    divergences_entre_vues: list[str]
    fichier_3d_disponible: bool


class StatsReponse(BaseModel):
    nb_modeles_indexes: int
    taille_collection: int
    ollama_actif: bool
    derniere_indexation: str | None = None
