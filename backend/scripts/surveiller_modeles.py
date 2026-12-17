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
from ollama.client import AsyncClientOllama
from rendu.FileHandler import FileHandler
from rendu.orchestrateur import ErreurRendu, rendre_modele_depuis_config
from semantique import BilanIndexation, indexer_rendus_async

INTERVALLE_S = 10
"""Délai entre deux passages : négligeable devant le temps de traitement d'un modèle."""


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
    indexer: Callable[..., Awaitable[BilanIndexation]],
    chemin_journal: Path,
) -> Echecs:
    """Rend les nouveaux modèles puis attend leur indexation asynchrone."""
    modeles_en_echec = set(echecs.modeles)
    for modele in modeles_presents(dossier_modeles):
        if modele in modeles_en_echec:
            continue
        try:
            rendre(modele)
        except (ErreurRendu, ValueError, OSError) as erreur:
            modeles_en_echec.add(modele)
            journaliser(
                chemin_journal,
                "A",
                "rendu_abandonne",
                f"{modele.name} : {erreur}",
                niveau="erreur",
            )
            print(f"ECHEC rendu {modele.name} : {erreur}", file=sys.stderr)

    bilan = await indexer(ignorer=echecs.manifestes)
    for chemin in bilan.indexes:
        print(f"Fiche écrite : {chemin.parent.name}")
    for chemin in bilan.echecs:
        print(f"ECHEC fiche {chemin.parent.name} (voir {chemin_journal})", file=sys.stderr)

    return Echecs(frozenset(modeles_en_echec), echecs.manifestes | frozenset(bilan.echecs))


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

        echecs = Echecs()
        while True:
            try:
                echecs = await passage_async(
                    echecs,
                    dossier_modeles,
                    rendre=rendre_modele_depuis_config,
                    indexer=indexer,
                    chemin_journal=config.chemin_journal,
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
