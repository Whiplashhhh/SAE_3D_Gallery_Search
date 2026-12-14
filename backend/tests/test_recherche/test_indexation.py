import json
from pathlib import Path

from src.recherche.chargeur_fiches import ChargeurFiches
from src.recherche.service_chroma import ServiceChroma
from src.recherche.service_indexation import ServiceIndexation

FICHE_EXEMPLE = Path(__file__).parents[2] / "seed" / "fiches" / "chaise_bureau.json"


def _ecrire_fiche(dossier: Path, identifiant: str, titre: str) -> None:
    donnees = json.loads(FICHE_EXEMPLE.read_text(encoding="utf-8"))
    donnees["id_modele"] = identifiant
    donnees["titre"] = titre
    (dossier / f"{identifiant}.json").write_text(
        json.dumps(donnees),
        encoding="utf-8",
    )


def test_indexer_fiches_ajoute_seulement_les_nouvelles_fiches(tmp_path: Path):
    dossier_fiches = tmp_path / "fiches"
    dossier_fiches.mkdir()
    _ecrire_fiche(dossier_fiches, "1111111111111111", "Premier modèle")
    _ecrire_fiche(dossier_fiches, "2222222222222222", "Deuxième modèle")
    chargeur = ChargeurFiches(dossier_fiches)
    chroma = ServiceChroma(tmp_path / "chroma")
    indexation = ServiceIndexation(chroma)

    assert indexation.indexer_fiches(chargeur) == 2
    assert chroma.compter() == 2

    fiche_existante = json.loads(
        (dossier_fiches / "1111111111111111.json").read_text(encoding="utf-8")
    )
    fiche_existante["titre"] = "Titre modifié"
    (dossier_fiches / "1111111111111111.json").write_text(
        json.dumps(fiche_existante),
        encoding="utf-8",
    )
    _ecrire_fiche(dossier_fiches, "3333333333333333", "Troisième modèle")

    assert indexation.indexer_fiches(chargeur) == 1
    assert chroma.compter() == 3
    assert set(chroma.lister_identifiants()) == {
        "1111111111111111",
        "2222222222222222",
        "3333333333333333",
    }
    modele_existant = chroma.collection.get(
        ids=["1111111111111111"],
        include=["metadatas"],
    )
    assert modele_existant["metadatas"][0]["titre"] == "Premier modèle"
