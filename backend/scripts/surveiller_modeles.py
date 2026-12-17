"""
Surveillance continue de dossier_modeles (Lots A puis B) : c'est le service
indexeur du docker compose.

Toutes les INTERVALLE_S secondes, rend les nouveaux modèles (Lot A) puis écrit
les fiches des nouveaux rendus (Lot B) ; chaque lot saute ce qui est déjà fait.
Un modèle téléversé depuis la galerie est donc traité sans redémarrage, et
l'API l'indexe dès que sa fiche existe.

Un modèle en échec n'est pas retenté avant le redémarrage du service : on
n'occupe pas le serveur Ollama partagé avec un modèle qui échoue à chaque fois.

Usage (depuis la racine du dépôt) :
    python backend/scripts/surveiller_modeles.py
"""

import asyncio
import json
import re
import shutil
import sys
import traceback
from collections.abc import Awaitable, Callable, Collection
from dataclasses import dataclass
from pathlib import Path

# Le script est exécuté depuis /app, tandis que les modules utilisent les deux
# formes d'import (`rendu` et `src.recherche`).
RACINE_BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RACINE_BACKEND))
sys.path.insert(0, str(RACINE_BACKEND / "src"))

from config import RACINE, obtenir_config
from contrats import journaliser
from contrats.schemas.recherche import ImportationProgression
from ollama.client import AsyncClientOllama
from rendu.FileHandler import EXTENSIONS_MODELES, FileHandler
from rendu.orchestrateur import (
    ErreurRendu,
    calculer_sha256,
    rendre_modele_depuis_config,
)
from semantique import BilanIndexation, indexer_rendus_async

INTERVALLE_S = 10
"""Délai entre deux passages : négligeable devant le temps de traitement d'un modèle."""
_ID_IMPORTATION = re.compile(r"import-[0-9a-f]{32}\Z")
_ID_MODELE = re.compile(r"[0-9a-f]{16}\Z")


@dataclass(frozen=True)
class Echecs:
    """Ce qui a échoué depuis le démarrage, et n'est donc plus retenté."""

    modeles: frozenset[Path] = frozenset()
    manifestes: frozenset[Path] = frozenset()


def modeles_presents(dossier: Path) -> list[Path]:
    """Modèles 3D du dossier, sous-dossiers compris, hors dossiers et fichiers cachés.

    Les chemins cachés sont ceux en cours d'écriture par l'API (import groupé dans
    .import-*, téléversement dans .*.tmp) : les rendre donnerait un rendu d'un fichier
    incomplet, ou d'un chemin qui va disparaître.

    Une archive n'est dézippée qu'une fois : la réextraire à chaque passage
    réécrirait des fichiers que Blender est peut-être en train de lire.
    """
    if not dossier.is_dir():
        return []
    for archive in sorted(dossier.glob("*.zip")):
        if not archive.with_suffix("").exists():
            FileHandler.unzip_folder(str(archive))
    modeles = (Path(chemin) for chemin in FileHandler.extract_files(str(dossier)))
    return [
        modele for modele in modeles
        if not any(partie.startswith(".") for partie in modele.relative_to(dossier).parts)
    ]


def importations_a_supprimer(dossier_modeles: Path) -> set[str]:
    importations = set()
    actions_dir = dossier_modeles / ".actions"
    if actions_dir.is_dir():
        importations.update(
            action.stem
            for action in actions_dir.glob("import-*.delete")
            if _ID_IMPORTATION.fullmatch(action.stem)
        )

    imports_dir = dossier_modeles / ".imports"
    if imports_dir.is_dir():
        for etat_file in imports_dir.glob("import-*.json"):
            if not _ID_IMPORTATION.fullmatch(etat_file.stem):
                continue
            importation = ImportationProgression.model_validate_json(
                etat_file.read_text(encoding="utf-8")
            )
            if importation.suppression_demandee:
                importations.add(importation.id)
    return importations


def _importation_du_modele(modele: Path, dossier_modeles: Path) -> str | None:
    try:
        relative = modele.relative_to(dossier_modeles)
    except ValueError:
        return None
    if relative.parts and _ID_IMPORTATION.fullmatch(relative.parts[0]):
        return relative.parts[0]
    return None


def _supprimer_chemin_specifique(chemin: Path) -> None:
    if chemin.is_symlink():
        chemin.unlink()
    elif chemin.is_dir():
        shutil.rmtree(chemin)
    elif chemin.exists():
        chemin.unlink()


def traiter_suppressions(
    dossier_modeles: Path,
    dossier_fiches: Path,
    dossier_rendus: Path,
) -> None:
    """Finalise les suppressions demandées après la fin des traitements en cours."""
    actions_dir = dossier_modeles / ".actions"
    actions_dir.mkdir(parents=True, exist_ok=True)

    imports_dir = dossier_modeles / ".imports"
    if imports_dir.is_dir():
        for etat_file in imports_dir.glob("import-*.json"):
            if not _ID_IMPORTATION.fullmatch(etat_file.stem):
                continue
            importation = ImportationProgression.model_validate_json(
                etat_file.read_text(encoding="utf-8")
            )
            action_file = actions_dir / f"{importation.id}.delete"
            if not importation.suppression_demandee or action_file.exists():
                continue
            source_file = dossier_modeles / importation.id / ".sources.json"
            sources = json.loads(source_file.read_text(encoding="utf-8"))
            if not isinstance(sources, dict):
                raise TypeError(f"Sources d'import invalides : {source_file}")
            temporaire = actions_dir / f".{importation.id}.delete-reprise.tmp"
            temporaire.write_text(
                json.dumps({"modeles": list(sources)}), encoding="utf-8"
            )
            temporaire.replace(action_file)

    demandes = []
    for action in sorted(actions_dir.glob("import-*.delete")):
        identifiant_importation = action.stem
        if not _ID_IMPORTATION.fullmatch(identifiant_importation):
            continue
        donnees = json.loads(action.read_text(encoding="utf-8"))
        identifiants = donnees.get("modeles") if isinstance(donnees, dict) else None
        if (
            not isinstance(identifiants, list)
            or any(
                not isinstance(identifiant, str)
                or not _ID_MODELE.fullmatch(identifiant)
                for identifiant in identifiants
            )
        ):
            raise ValueError(f"Demande de suppression invalide : {action}")
        demandes.append((action, identifiant_importation, set(identifiants)))

    if not demandes:
        return

    identifiants_supprimes = set()
    for _, identifiant_importation, identifiants in demandes:
        identifiants_supprimes.update(identifiants)
        _supprimer_chemin_specifique(dossier_modeles / identifiant_importation)

    identifiants_conserves = set()
    for sources_file in dossier_modeles.glob("import-*/.sources.json"):
        donnees = json.loads(sources_file.read_text(encoding="utf-8"))
        if not isinstance(donnees, dict):
            raise TypeError(f"Sources d'import invalides : {sources_file}")
        identifiants_conserves.update(
            identifiant
            for identifiant in donnees
            if isinstance(identifiant, str) and _ID_MODELE.fullmatch(identifiant)
        )
    identifiants_conserves.update(
        fichier.stem
        for fichier in dossier_modeles.iterdir()
        if fichier.is_file()
        and fichier.suffix.lower() in EXTENSIONS_MODELES
        and _ID_MODELE.fullmatch(fichier.stem)
    )

    for identifiant in identifiants_supprimes - identifiants_conserves:
        (dossier_fiches / f"{identifiant}.json").unlink(missing_ok=True)
        _supprimer_chemin_specifique(dossier_rendus / identifiant)
        (actions_dir / f"{identifiant}.deep").unlink(missing_ok=True)

    for action, identifiant_importation, _ in demandes:
        chemin_etat = (
            dossier_modeles / ".imports" / f"{identifiant_importation}.json"
        )
        importation = ImportationProgression.model_validate_json(
            chemin_etat.read_text(encoding="utf-8")
        )
        importation.statut = "suppression_terminee"
        importation.suppression_demandee = False
        importation.actions_en_cours.clear()
        importation.message = "Importation supprimée et données associées nettoyées."
        temporaire = chemin_etat.with_suffix(".json.tmp")
        temporaire.write_text(importation.model_dump_json(indent=2), encoding="utf-8")
        temporaire.replace(chemin_etat)
        action.unlink()


def passage(
    echecs: Echecs,
    dossier_modeles: Path,
    *,
    rendre: Callable[[Path], object],
    indexer: Callable[..., BilanIndexation],
    chemin_journal: Path,
) -> Echecs:
    """Rend les modèles (Lot A) puis indexe les rendus (Lot B) ; renvoie les échecs cumulés."""
    modeles_en_echec = set(echecs.modeles)
    for modele in modeles_presents(dossier_modeles):
        if modele in modeles_en_echec:
            continue
        try:
            rendre(modele)
        except (ErreurRendu, ValueError, OSError) as erreur:
            modeles_en_echec.add(modele)
            journaliser(
                chemin_journal, "A", "rendu_abandonne", f"{modele.name} : {erreur}", niveau="erreur"
            )
            print(f"ECHEC rendu {modele.name} : {erreur}", file=sys.stderr)

    bilan = indexer(ignorer=echecs.manifestes)
    for chemin in bilan.indexes:
        print(f"Fiche écrite : {chemin.parent.name}")
    for chemin in bilan.echecs:
        print(f"ECHEC fiche {chemin.parent.name} (voir {chemin_journal})", file=sys.stderr)

    return Echecs(frozenset(modeles_en_echec), echecs.manifestes | frozenset(bilan.echecs))


async def passage_async(
    echecs: Echecs,
    dossier_modeles: Path,
    *,
    rendre: Callable[[Path], object],
    rendre_approfondi: Callable[[Path], object],
    indexer: Callable[..., Awaitable[BilanIndexation]],
    chemin_journal: Path,
) -> Echecs:
    """Rend les nouveaux modèles puis attend leur indexation asynchrone."""
    modeles_en_echec = set(echecs.modeles)
    manifestes_en_echec = set(echecs.manifestes)
    actions_dir = dossier_modeles / ".actions"
    actions_reussies: list[Path] = []
    for modele in modeles_presents(dossier_modeles):
        if _importation_du_modele(modele, dossier_modeles) in importations_a_supprimer(
            dossier_modeles
        ):
            continue
        identifiant = calculer_sha256(modele)[:16]
        action_approfondie = actions_dir / f"{identifiant}.deep"
        relance_demandee = action_approfondie.is_file()
        if modele in modeles_en_echec and not relance_demandee:
            continue
        try:
            if relance_demandee:
                rendre_approfondi(modele)
                actions_reussies.append(action_approfondie)
                modeles_en_echec.discard(modele)
                manifestes_en_echec = {
                    chemin
                    for chemin in manifestes_en_echec
                    if chemin.parent.name != identifiant
                }
            else:
                rendre(modele)
        except (ErreurRendu, ValueError, OSError) as erreur:
            if relance_demandee:
                action_approfondie.unlink(missing_ok=True)
            modeles_en_echec.add(modele)
            journaliser(
                chemin_journal,
                "A",
                "rendu_abandonne",
                f"{modele.name} : {erreur}",
                niveau="erreur",
            )
            print(f"ECHEC rendu {modele.name} : {erreur}", file=sys.stderr)

    if importations_a_supprimer(dossier_modeles):
        bilan = BilanIndexation()
    else:
        bilan = await indexer(ignorer=manifestes_en_echec)
        for action in actions_reussies:
            action.unlink(missing_ok=True)
    for chemin in bilan.indexes:
        print(f"Fiche écrite : {chemin.parent.name}")
    for chemin in bilan.echecs:
        print(f"ECHEC fiche {chemin.parent.name} (voir {chemin_journal})", file=sys.stderr)

    return Echecs(frozenset(modeles_en_echec), manifestes_en_echec | frozenset(bilan.echecs))


async def surveiller() -> None:
    config = obtenir_config()
    dossier_modeles = RACINE / config.dossier_modeles
    print(f"Surveillance de {dossier_modeles} toutes les {INTERVALLE_S} s "
          f"| Ollama : {config.ollama_base_url}")

    async with AsyncClientOllama(
        str(config.ollama_base_url),
        config.modele_embedding,
        timeout_s=config.ollama_timeout_s,
        tentatives=config.ollama_tentatives,
        num_ctx=config.ollama_num_ctx,
    ) as client:

        def indexer(*, ignorer: Collection[Path]) -> Awaitable[BilanIndexation]:
            return indexer_rendus_async(client, config=config, ignorer=ignorer)

        def rendre_approfondi(modele: Path):
            return rendre_modele_depuis_config(modele, nb_vues=4)

        echecs = Echecs()
        while True:
            try:
                echecs = await passage_async(
                    echecs,
                    dossier_modeles,
                    rendre=rendre_modele_depuis_config,
                    rendre_approfondi=rendre_approfondi,
                    indexer=indexer,
                    chemin_journal=config.chemin_journal,
                )
                traiter_suppressions(
                    dossier_modeles,
                    RACINE / config.dossier_fiches,
                    RACINE / config.dossier_rendus,
                )
            except Exception:  # noqa: BLE001
                # Service sans fin : une erreur imprévue est affichée, la surveillance continue
                traceback.print_exc()
            await asyncio.sleep(INTERVALLE_S)


def main() -> int:
    try:
        asyncio.run(surveiller())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
