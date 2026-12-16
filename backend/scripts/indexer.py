from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.config import RACINE, obtenir_config
from src.recherche.chargeur_fiches import ChargeurFiches
from src.recherche.service_chroma import ServiceChroma
from src.recherche.service_indexation import ServiceIndexation


def indexer_demo() -> None:
    configuration = obtenir_config()
    chemin_chroma = configuration.chemin_chroma
    dossier_fiches = configuration.dossier_fiches
    dossier_modeles = configuration.dossier_modeles
    if not chemin_chroma.is_absolute():
        chemin_chroma = RACINE / chemin_chroma
    if not dossier_fiches.is_absolute():
        dossier_fiches = RACINE / dossier_fiches
    if not dossier_modeles.is_absolute():
        dossier_modeles = RACINE / dossier_modeles

    service = ServiceIndexation(ServiceChroma(chemin_chroma), dossier_modeles)
    fiches_dir = dossier_fiches
    nombre_fiches = service.indexer_fiches(ChargeurFiches(fiches_dir))
    print(f"Fiches indexées : {nombre_fiches}")
    print(f"Vecteurs ChromaDB : {service.chroma.compter()}")


if __name__ == "__main__":
    indexer_demo()
