"""
@author: WV

Indexation d'un modèle rendu (Lot B) : manifeste du Lot A -> fiche pour le Lot C

Enchaîne decrire_vue() pour chaque vue, fusionner_descriptions() puis
vectoriser(). La fiche n'est écrite qu'à la toute fin, de façon atomique : un
échec à n'importe quelle étape est journalisé et ne laisse aucune fiche partielle

indexer_rendus() fait de même pour tous les manifestes du dossier des rendus,
en sautant les modèles qui ont déjà leur fiche
"""

import asyncio
import logging
import time
from collections.abc import Awaitable, Callable, Collection, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import TypeVar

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
    dossier_modeles_depuis_chemin,
    ecrire_json,
    journaliser,
    mettre_a_jour_etape,
)
from ollama.client import (
    AccumulateurTokens,
    AsyncClientOllama,
    ClientOllama,
    OllamaErreur,
    StatistiquesTokens,
)
from semantique.fusion import (
    FusionImpossible,
    fusionner_descriptions,
    fusionner_descriptions_async,
)
from semantique.modeles import SortieVueVlm
from semantique.vectorisation import (
    DimensionEmbeddingInvalide,
    vectoriser,
    vectoriser_async,
)
from semantique.vue import (
    DescriptionImpossible,
    ModeleNonIdentifiable,
    decrire_vue,
    decrire_vue_async,
)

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
logger = logging.getLogger(__name__)
_ResultatEtape = TypeVar("_ResultatEtape")


def _code_erreur_etape(id_etape: str, erreur: Exception) -> str:
    if id_etape == "lot-b-vlm":
        if isinstance(erreur, ModeleNonIdentifiable):
            return "modele_non_identifiable"
        if isinstance(erreur, DescriptionImpossible):
            return "description_vlm_impossible"
    return "erreur_technique"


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


def _executer_etape(
    action: Callable[[Callable[[StatistiquesTokens], None]], _ResultatEtape],
    *,
    models_dir: Path | None,
    id_modele: str,
    id_etape: str,
) -> tuple[_ResultatEtape, int]:
    if models_dir is not None:
        mettre_a_jour_etape(models_dir, id_modele, id_etape, "en_cours")

    compteurs = AccumulateurTokens()
    debut = time.perf_counter()
    try:
        resultat = action(compteurs.ajouter)
    except Exception as erreur:
        if models_dir is not None:
            try:
                mettre_a_jour_etape(
                    models_dir,
                    id_modele,
                    id_etape,
                    "echec",
                    duree_ms=_ms_depuis(debut),
                    tokens=compteurs.resultat(),
                    code_erreur=_code_erreur_etape(id_etape, erreur),
                )
            except Exception as erreur_suivi:
                logger.exception(
                    "Impossible de sauvegarder l'échec de l'étape %s", id_etape
                )
                raise erreur_suivi from erreur
        raise

    duree_ms = _ms_depuis(debut)
    if models_dir is not None:
        mettre_a_jour_etape(
            models_dir,
            id_modele,
            id_etape,
            "terminee",
            duree_ms=duree_ms,
            tokens=compteurs.resultat(),
        )
    return resultat, duree_ms


async def _executer_etape_async(
    action: Callable[
        [Callable[[StatistiquesTokens], None]], Awaitable[_ResultatEtape]
    ],
    *,
    models_dir: Path | None,
    id_modele: str,
    id_etape: str,
) -> tuple[_ResultatEtape, int]:
    if models_dir is not None:
        mettre_a_jour_etape(models_dir, id_modele, id_etape, "en_cours")

    compteurs = AccumulateurTokens()
    debut = time.perf_counter()
    try:
        resultat = await action(compteurs.ajouter)
    except Exception as erreur:
        if models_dir is not None:
            try:
                mettre_a_jour_etape(
                    models_dir,
                    id_modele,
                    id_etape,
                    "echec",
                    duree_ms=_ms_depuis(debut),
                    tokens=compteurs.resultat(),
                    code_erreur=_code_erreur_etape(id_etape, erreur),
                )
            except Exception as erreur_suivi:
                logger.exception(
                    "Impossible de sauvegarder l'échec de l'étape %s", id_etape
                )
                raise erreur_suivi from erreur
        raise

    duree_ms = _ms_depuis(debut)
    if models_dir is not None:
        mettre_a_jour_etape(
            models_dir,
            id_modele,
            id_etape,
            "terminee",
            duree_ms=duree_ms,
            tokens=compteurs.resultat(),
        )
    return resultat, duree_ms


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
    fichier_source = racine / manifeste.fichier_source
    models_dir = dossier_modeles_depuis_chemin(fichier_source)

    try:
        def decrire_vues(on_usage: Callable[[StatistiquesTokens], None]):
            descriptions = [
                decrire_vue(
                    racine / vue.chemin,
                    client,
                    id_modele=id_modele,
                    couleurs_artificielles=manifeste.couleurs_artificielles,
                    config=config,
                    on_usage=on_usage,
                )
                for vue in manifeste.vues
            ]
            if not any(description.identifiable for description in descriptions):
                raise ModeleNonIdentifiable(id_modele)
            return descriptions

        descriptions, duree_vlm = _executer_etape(
            decrire_vues,
            models_dir=models_dir,
            id_modele=id_modele,
            id_etape="lot-b-vlm",
        )

        fusion, duree_llm = _executer_etape(
            lambda on_usage: fusionner_descriptions(
                descriptions,
                client,
                id_modele=id_modele,
                config=config,
                on_usage=on_usage,
            ),
            models_dir=models_dir,
            id_modele=id_modele,
            id_etape="lot-b-llm",
        )

        vecteur, duree_embedding = _executer_etape(
            lambda on_usage: vectoriser(
                fusion.description,
                client,
                config=config,
                on_usage=on_usage,
            ),
            models_dir=models_dir,
            id_modele=id_modele,
            id_etape="lot-b-embedding",
        )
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


async def indexer_modele_async(
    manifeste: ManifesteRendu,
    client: AsyncClientOllama,
    *,
    config: Config | None = None,
    racine: Path = RACINE,
) -> Path:
    """Indexe un modèle en lançant les requêtes Ollama de façon asynchrone."""
    config = config or obtenir_config()
    id_modele = manifeste.id_modele
    fichier_source = racine / manifeste.fichier_source
    models_dir = dossier_modeles_depuis_chemin(fichier_source)

    try:
        async def decrire_vues(
            on_usage: Callable[[StatistiquesTokens], None],
        ) -> list[SortieVueVlm]:
            resultats = await asyncio.gather(
                *(
                    decrire_vue_async(
                        racine / vue.chemin,
                        client,
                        id_modele=id_modele,
                        couleurs_artificielles=manifeste.couleurs_artificielles,
                        config=config,
                        on_usage=on_usage,
                    )
                    for vue in manifeste.vues
                ),
                return_exceptions=True,
            )
            descriptions: list[SortieVueVlm] = []
            for resultat in resultats:
                if isinstance(resultat, BaseException):
                    raise resultat
                descriptions.append(resultat)
            if not any(description.identifiable for description in descriptions):
                raise ModeleNonIdentifiable(id_modele)
            return descriptions

        descriptions, duree_vlm = await _executer_etape_async(
            decrire_vues,
            models_dir=models_dir,
            id_modele=id_modele,
            id_etape="lot-b-vlm",
        )
        fusion, duree_llm = await _executer_etape_async(
            lambda on_usage: fusionner_descriptions_async(
                descriptions,
                client,
                id_modele=id_modele,
                config=config,
                on_usage=on_usage,
            ),
            models_dir=models_dir,
            id_modele=id_modele,
            id_etape="lot-b-llm",
        )
        vecteur, duree_embedding = await _executer_etape_async(
            lambda on_usage: vectoriser_async(
                fusion.description,
                client,
                config=config,
                on_usage=on_usage,
            ),
            models_dir=models_dir,
            id_modele=id_modele,
            id_etape="lot-b-embedding",
        )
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

    fiche = FicheModele(
        version=VERSION_CONTRATS,
        id_modele=id_modele,
        titre=fusion.titre,
        description=fusion.description,
        categorie=fusion.categorie,
        mots_cles=_sans_doublon(fusion.mots_cles),
        couleurs_dominantes=_sans_doublon(toutes_les_couleurs)[:NB_MAX_COULEURS],
        etat=fusion.etat,
        par_vue=[
            DescriptionVue(nom=vue.nom, description=description.description)
            for vue, description in zip(manifeste.vues, descriptions, strict=True)
        ],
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

    for chemin_manifeste in sorted(
        (racine / config.dossier_rendus).glob(f"*/{NOM_MANIFESTE}")
    ):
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


async def indexer_rendus_async(
    client: AsyncClientOllama,
    *,
    config: Config | None = None,
    racine: Path = RACINE,
    ignorer: Collection[Path] = (),
) -> BilanIndexation:
    """Indexe les manifestes en utilisant les appels Ollama asynchrones."""
    config = config or obtenir_config()
    bilan = BilanIndexation()

    for chemin_manifeste in sorted(
        (racine / config.dossier_rendus).glob(f"*/{NOM_MANIFESTE}")
    ):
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
            await indexer_modele_async(
                manifeste, client, config=config, racine=racine
            )
        except ERREURS_INDEXATION:
            bilan.echecs.append(chemin_manifeste)
            continue
        bilan.indexes.append(chemin_manifeste)

    return bilan
