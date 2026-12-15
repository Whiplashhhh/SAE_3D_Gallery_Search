"""
@author: WV

Indexation d'un modèle rendu (Lot B) : manifeste du Lot A -> fiche pour le Lot C

Enchaîne decrire_vue() pour chaque vue, fusionner_descriptions() puis
vectoriser(). La fiche n'est écrite qu'à la toute fin, de façon atomique : un
échec à n'importe quelle étape est journalisé et ne laisse aucune fiche partielle

indexer_rendus() fait de même pour tous les manifestes du dossier des rendus,
en sautant les modèles qui ont déjà leur fiche
"""

import time
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from pathlib import Path

from config import RACINE, Config, obtenir_config
from contrats import (
    VERSION_CONTRATS,
    ContratInvalide,
    DescriptionVue,
    DureeMs,
    Embedding,
    FicheModele,
    ManifesteRendu,
    charger_manifeste,
    deja_traite,
    ecrire_json,
    journaliser,
)
from ollama.client import ClientOllama, OllamaErreur
from semantique.fusion import FusionImpossible, fusionner_descriptions
from semantique.vectorisation import DimensionEmbeddingInvalide, vectoriser
from semantique.vue import DescriptionImpossible, decrire_vue

NB_MAX_COULEURS = 10
"""Limite de couleurs_dominantes dans FicheModele."""

NOM_MANIFESTE = "manifeste_rendu.json"
"""Nom du manifeste écrit par le Lot A dans donnees/rendus/<id_modele>/."""

ERREURS_INDEXATION = (
    DescriptionImpossible,
    FusionImpossible,
    DimensionEmbeddingInvalide,
    OllamaErreur,
    OSError,  # image de vue absente ou illisible
)


@dataclass
class BilanIndexation:
    """Chemins des manifestes traités par indexer_rendus(), selon leur issue."""

    indexes: list[Path] = field(default_factory=list)
    sautes: list[Path] = field(default_factory=list)
    echecs: list[Path] = field(default_factory=list)


def chemin_fiche(id_modele: str, config: Config, racine: Path = RACINE) -> Path:
    """Chemin de la fiche du modèle, dans le dossier lu par le Lot C."""
    return racine / config.dossier_fiches / f"{id_modele}.json"


def _sans_doublon(valeurs: Iterable[str]) -> list[str]:
    """Retire les doublons (sans tenir compte de la casse) en gardant l'ordre."""
    return list(dict.fromkeys(valeur.strip().lower() for valeur in valeurs))


def _ms_depuis(debut: float) -> int:
    return round((time.perf_counter() - debut) * 1000)


def indexer_modele(
    manifeste: ManifesteRendu,
    client: ClientOllama,
    *,
    config: Config | None = None,
    racine: Path = RACINE,
) -> Path:
    """Produit la fiche du modèle décrit par le manifeste et renvoie son chemin.

    Les chemins du manifeste et dossier_fiches sont relatifs à `racine`.
    throw DescriptionImpossible, FusionImpossible, DimensionEmbeddingInvalide
    ou OllamaErreur si une étape échoue, après avoir écrit l'abandon dans le
    journal. Aucune fiche n'est alors écrite.
    """
    config = config or obtenir_config()
    id_modele = manifeste.id_modele

    try:
        debut = time.perf_counter()
        descriptions = [
            decrire_vue(racine / vue.chemin, client, id_modele=id_modele, config=config)
            for vue in manifeste.vues
        ]
        duree_vlm = _ms_depuis(debut)

        debut = time.perf_counter()
        fusion = fusionner_descriptions(descriptions, client, id_modele=id_modele, config=config)
        duree_llm = _ms_depuis(debut)

        debut = time.perf_counter()
        vecteur = vectoriser(fusion.description, client, config=config)
        duree_embedding = _ms_depuis(debut)
    except ERREURS_INDEXATION as erreur:
        journaliser(
            config.chemin_journal,
            "B",
            "indexation_abandonnee",
            f"{type(erreur).__name__} : {erreur}",
            niveau="erreur",
            id_modele=id_modele,
        )
        raise

    toutes_les_couleurs: list[str] = []
    for description in descriptions:
        toutes_les_couleurs.extend(description.couleurs)
    couleurs = _sans_doublon(toutes_les_couleurs)

    par_vue: list[DescriptionVue] = []
    for vue, description in zip(manifeste.vues, descriptions, strict=True):
        par_vue.append(DescriptionVue(nom=vue.nom, description=description.description))

    fiche = FicheModele(
        version=VERSION_CONTRATS,
        id_modele=id_modele,
        titre=fusion.titre,
        description=fusion.description,
        categorie=fusion.categorie,
        mots_cles=_sans_doublon(fusion.mots_cles),
        couleurs_dominantes=couleurs[:NB_MAX_COULEURS],
        etat=fusion.etat,
        par_vue=par_vue,
        divergences_entre_vues=fusion.divergences_entre_vues,
        embedding=Embedding(
            modele=config.modele_embedding,
            dimension=len(vecteur),
            vecteur=vecteur,
        ),
        duree_ms=DureeMs(vlm=duree_vlm, llm=duree_llm, embedding=duree_embedding),
    )
    return ecrire_json(fiche, chemin_fiche(id_modele, config, racine))


def indexer_rendus(
    client: ClientOllama,
    *,
    config: Config | None = None,
    racine: Path = RACINE,
    ignorer: Collection[Path] = (),
) -> BilanIndexation:
    """Indexe chaque manifeste de dossier_rendus qui n'a pas encore de fiche.

    Un manifeste illisible ou un modèle en échec est journalisé puis compté
    dans le bilan : il n'arrête pas les autres. Les manifestes de ignorer
    (échecs d'un passage précédent) ne sont ni retentés ni comptés.
    """
    config = config or obtenir_config()
    bilan = BilanIndexation()

    for chemin_manifeste in sorted((racine / config.dossier_rendus).glob(f"*/{NOM_MANIFESTE}")):
        if chemin_manifeste in ignorer:
            continue
        try:
            manifeste = charger_manifeste(chemin_manifeste)
        except (ContratInvalide, OSError) as erreur:
            journaliser(
                config.chemin_journal,
                "B",
                "manifeste_invalide",
                f"{chemin_manifeste} : {type(erreur).__name__} : {erreur}",
                niveau="erreur",
            )
            bilan.echecs.append(chemin_manifeste)
            continue

        if deja_traite(chemin_fiche(manifeste.id_modele, config, racine)):
            bilan.sautes.append(chemin_manifeste)
            continue

        try:
            indexer_modele(manifeste, client, config=config, racine=racine)
        except ERREURS_INDEXATION:
            # Déjà journalisé par indexer_modele()
            bilan.echecs.append(chemin_manifeste)
            continue
        bilan.indexes.append(chemin_manifeste)

    return bilan
