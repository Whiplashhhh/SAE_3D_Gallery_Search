"""
@author: WV

Indexe tous les modèles rendus par le Lot A (Lot B) : pour chaque manifeste de
dossier_rendus sans fiche, lance indexer_modele() contre l'Ollama du .env.

Usage (depuis backend/) :
    uv run python scripts/indexer_rendus.py

Les modèles qui ont déjà leur fiche sont sautés. Un échec est journalisé dans
chemin_journal et n'arrête pas les autres ; le code de sortie vaut 1 s'il y en a eu.
"""

import asyncio
import sys
from pathlib import Path

# Mêmes imports que les tests (pythonpath = src), pas de préfixe "src."
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import obtenir_config
from ollama.client import AsyncClientOllama
from semantique import indexer_rendus_async


async def indexer() -> int:
    config = obtenir_config()
    print(f"Ollama : {config.ollama_base_url} | rendus : {config.dossier_rendus} "
          f"| fiches : {config.dossier_fiches}")

    async with AsyncClientOllama(
        str(config.ollama_base_url),
        config.modele_embedding,
        timeout_s=config.ollama_timeout_s,
        tentatives=config.ollama_tentatives,
        num_ctx=config.ollama_num_ctx,
    ) as client:
        bilan = await indexer_rendus_async(client, config=config)

    print(f"Indexés : {len(bilan.indexes)} | déjà indexés : {len(bilan.sautes)} "
          f"| échecs : {len(bilan.echecs)}")
    for chemin in bilan.echecs:
        print(f"  échec : {chemin} (voir {config.chemin_journal})")
    return 1 if bilan.echecs else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(indexer()))
