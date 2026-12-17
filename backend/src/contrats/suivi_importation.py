import json
import logging
import re
from pathlib import Path
from typing import Literal

from contrats.schemas.recherche import ImportationProgression
from ollama.client import StatistiquesTokens

logger = logging.getLogger(__name__)
_ETAPES_ORDRE = (
    "import",
    "lot-a",
    "lot-b-vlm",
    "lot-b-llm",
    "lot-b-embedding",
    "lot-c",
)


def charger_sources_importees(models_dir: Path) -> dict[str, dict[str, str | None]]:
    sources: dict[str, dict[str, str | None]] = {}
    for chemin in models_dir.glob("import-*/.sources.json"):
        try:
            donnees = json.loads(chemin.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.exception("Impossible de lire les sources importées %s", chemin)
            raise
        if not isinstance(donnees, dict):
            raise TypeError(f"Métadonnées de source invalides : {chemin}")
        for identifiant, source in donnees.items():
            if (
                not isinstance(identifiant, str)
                or not re.fullmatch(r"[0-9a-f]{16}", identifiant)
                or not isinstance(source, dict)
                or not isinstance(source.get("date_creation"), str)
                or not isinstance(source.get("fichier_source"), str)
                or (
                    source.get("fichier_archive") is not None
                    and not isinstance(source.get("fichier_archive"), str)
                )
            ):
                raise ValueError(f"Métadonnées de source invalides : {chemin}")
            precedente = sources.get(identifiant)
            if (
                precedente is None
                or source["date_creation"] > precedente["date_creation"]
            ):
                sources[identifiant] = source
    return sources


def dossier_modeles_depuis_chemin(chemin: Path) -> Path | None:
    for parent in Path(chemin).resolve().parents:
        if re.fullmatch(r"import-[0-9a-f]{32}", parent.name):
            return parent.parent
    return None


def mettre_a_jour_etape(
    models_dir: Path,
    identifiant_modele: str,
    identifiant_etape: str,
    statut: Literal["en_cours", "terminee", "echec"],
    *,
    duree_ms: int | None = None,
    tokens: StatistiquesTokens | None = None,
    code_erreur: Literal[
        "description_vlm_impossible", "modele_non_identifiable", "erreur_technique"
    ] | None = None,
) -> bool:
    """Met à jour les métriques agrégées d'une étape pour le lot du modèle."""
    for chemin_sources in models_dir.glob("import-*/.sources.json"):
        try:
            sources = json.loads(chemin_sources.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            logger.exception(
                "Impossible de lire les sources importées %s", chemin_sources
            )
            raise
        if not isinstance(sources, dict) or identifiant_modele not in sources:
            continue

        chemin_etat = models_dir / ".imports" / f"{chemin_sources.parent.name}.json"
        if not chemin_etat.is_file():
            return False
        try:
            importation = ImportationProgression.model_validate_json(
                chemin_etat.read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            logger.exception("Impossible de lire l'état d'importation %s", chemin_etat)
            raise

        etape = next(
            (etape for etape in importation.etapes if etape.id == identifiant_etape),
            None,
        )
        suivi_lot_b_ancien = etape is None and identifiant_etape.startswith("lot-b-")
        if suivi_lot_b_ancien:
            etape = next(
                (item for item in importation.etapes if item.id == "lot-b"), None
            )
        if etape is None:
            raise ValueError(f"Étape {identifiant_etape} absente de {chemin_etat}")
        etape.nombre_modeles_total = len(sources)

        if duree_ms is not None:
            etape.duree_ms = (etape.duree_ms or 0) + max(0, duree_ms)
        if tokens is not None:
            if tokens.entree is None or tokens.sortie is None or tokens.total is None:
                etape.tokens_complets = False
                etape.tokens_entree = None
                etape.tokens_sortie = None
                etape.tokens_total = None
            elif etape.tokens_complets:
                etape.tokens_entree = (etape.tokens_entree or 0) + tokens.entree
                etape.tokens_sortie = (etape.tokens_sortie or 0) + tokens.sortie
                etape.tokens_total = (etape.tokens_total or 0) + tokens.total

        if statut == "terminee":
            etape.codes_erreur.pop(identifiant_modele, None)
            if suivi_lot_b_ancien and identifiant_etape != "lot-b-embedding":
                etape.statut = "en_cours"
            else:
                if identifiant_modele not in etape.modeles_termines:
                    etape.modeles_termines.append(identifiant_modele)
                etape.nombre_modeles_termines = len(etape.modeles_termines)
                if etape.codes_erreur:
                    etape.statut = "echec"
                else:
                    etape.statut = (
                        "terminee"
                        if etape.nombre_modeles_termines >= etape.nombre_modeles_total
                        else "en_cours"
                    )
        elif statut == "en_cours":
            etape.codes_erreur.pop(identifiant_modele, None)
            etape.statut = "echec" if etape.codes_erreur else "en_cours"
        else:
            etape.codes_erreur[identifiant_modele] = code_erreur or "erreur_technique"
            etape.statut = "echec"

        if statut == "echec" or (
            identifiant_etape == "lot-c" and statut == "terminee"
        ):
            importation.actions_en_cours = [
                modele
                for modele in importation.actions_en_cours
                if modele != identifiant_modele
            ]

        if etape.statut == "terminee":
            position = _ETAPES_ORDRE.index(identifiant_etape)
            if position + 1 < len(_ETAPES_ORDRE):
                suivante = next(
                    (
                        item
                        for item in importation.etapes
                        if item.id == _ETAPES_ORDRE[position + 1]
                    ),
                    None,
                )
                if suivante is not None and suivante.statut == "a_venir":
                    suivante.statut = "en_attente"

        etapes_traitement = [item for item in importation.etapes if item.id != "import"]
        if importation.actions_en_cours:
            importation.statut = "en_cours"
            importation.message = "Reprise du traitement en cours."
        elif any(item.statut == "echec" for item in etapes_traitement):
            importation.statut = "echec"
            importation.message = f"Échec de l’étape : {etape.titre}."
        elif all(item.statut == "terminee" for item in etapes_traitement):
            importation.statut = "terminee"
            importation.message = "Indexation terminée."
        elif any(item.statut == "en_cours" for item in etapes_traitement):
            importation.statut = "en_cours"
            importation.message = f"Traitement en cours : {etape.titre}."
        else:
            importation.statut = "en_attente_traitement"
            importation.message = "En attente de l’étape suivante, qui démarre automatiquement."

        temporaire = chemin_etat.with_suffix(".json.tmp")
        try:
            temporaire.write_text(
                importation.model_dump_json(indent=2), encoding="utf-8"
            )
            temporaire.replace(chemin_etat)
        except OSError:
            if temporaire.exists():
                temporaire.unlink()
            logger.exception(
                "Impossible de sauvegarder l'état d'importation %s", chemin_etat
            )
            raise
        return True
    return False
