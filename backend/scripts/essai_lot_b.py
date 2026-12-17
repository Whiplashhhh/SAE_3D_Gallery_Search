"""
@author: WV

Essai réel du Lot B, sans le Lot A : lance indexer_modele() contre l'Ollama
configuré dans le .env, avec des images PNG données à la main.

Usage (depuis backend/) :
    uv run python scripts/essai_lot_b.py vue1.png vue2.png [--sortie DOSSIER]

Les images sont copiées dans un dossier de travail (temporaire par défaut, hors
du dépôt) avec un manifeste écrit à la main, comme le ferait le Lot A. La fiche
produite est affichée, sans le vecteur.
"""

import argparse
import asyncio
import hashlib
import json
import re
import shutil
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

# Mêmes imports que les tests (pythonpath = src), pas de préfixe "src."
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import obtenir_config
from contrats import VERSION_CONTRATS, ManifesteRendu, Vue, charger_fiche
from ollama.client import AsyncClientOllama
from semantique import indexer_modele_async


def nom_de_vue(chemin: Path, rang: int) -> str:
    """Nom de vue valide (a-z, 0-9, _) tiré du nom du fichier."""
    nom = re.sub(r"[^a-z0-9_]", "_", chemin.stem.lower())[:32].strip("_")
    return nom or f"vue_{rang}"


def preparer_manifeste(images: list[Path], racine: Path) -> ManifesteRendu:
    """Copie les images sous racine et écrit le manifeste que produirait le Lot A."""
    empreinte = hashlib.sha256()
    for image in images:
        empreinte.update(image.read_bytes())
    sha256 = empreinte.hexdigest()
    id_modele = sha256[:16]

    dossier = Path("donnees/rendus") / id_modele
    (racine / dossier).mkdir(parents=True, exist_ok=True)
    vues = []
    for rang, image in enumerate(images, start=1):
        nom = nom_de_vue(image, rang)
        chemin = dossier / f"{nom}.png"
        shutil.copyfile(image, racine / chemin)
        vues.append(Vue(nom=nom, chemin=chemin.as_posix(), azimut=0.0, elevation=0.0))

    return ManifesteRendu(
        version=VERSION_CONTRATS,
        id_modele=id_modele,
        fichier_source="essai/images_a_la_main",
        sha256=sha256,
        date_rendu=datetime.now(UTC),
        moteur="essai_manuel",
        resolution=(0, 0),
        nombre_vues=len(vues),
        vues=vues,
        vignette=vues[0].chemin,
    )


async def main() -> None:
    parseur = argparse.ArgumentParser(description=__doc__.split("\n\n")[1])
    parseur.add_argument("images", nargs="+", type=Path, help="vues PNG de l'objet")
    parseur.add_argument("--sortie", type=Path, help="dossier de travail (temporaire sinon)")
    arguments = parseur.parse_args()

    manquantes = [str(image) for image in arguments.images if not image.is_file()]
    if manquantes:
        parseur.error(f"image introuvable : {', '.join(manquantes)}")

    racine = (arguments.sortie or Path(tempfile.mkdtemp(prefix="essai_lot_b_"))).resolve()
    config = obtenir_config()
    manifeste = preparer_manifeste(arguments.images, racine)
    print(f"Ollama : {config.ollama_base_url} | VLM {config.modele_vlm} | "
          f"LLM {config.modele_llm} | embedding {config.modele_embedding}")
    print(f"{len(manifeste.vues)} vue(s), id_modele {manifeste.id_modele}, dossier {racine}")

    async with AsyncClientOllama(
        str(config.ollama_base_url),
        config.modele_embedding,
        timeout_s=config.ollama_timeout_s,
        tentatives=config.ollama_tentatives,
        num_ctx=config.ollama_num_ctx,
    ) as client:
        chemin = await indexer_modele_async(
            manifeste, client, config=config, racine=racine
        )

    fiche = charger_fiche(chemin).model_dump(mode="json")
    fiche["embedding"]["vecteur"] = f"[{fiche['embedding']['dimension']} valeurs]"
    print(f"\nFiche écrite : {chemin}")
    print(json.dumps(fiche, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
