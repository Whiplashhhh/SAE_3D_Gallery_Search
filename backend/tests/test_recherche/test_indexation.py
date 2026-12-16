import json
from pathlib import Path

from src.contrats.schemas.recherche import EtapeImportation, ImportationProgression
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
    indexation = ServiceIndexation(chroma, tmp_path / "modeles")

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


def test_indexer_fiches_termine_l_etape_lot_c_du_suivi_d_import(tmp_path: Path):
    # Disposition réelle : donnees/fiches et donnees/modeles côte à côte
    identifiant, lot = "4444444444444444", "import-00000000000000000000000000000004"
    dossier_fiches, dossier_modeles = tmp_path / "fiches", tmp_path / "modeles"
    dossier_fiches.mkdir()
    _ecrire_fiche(dossier_fiches, identifiant, "Modèle importé")
    (dossier_modeles / lot).mkdir(parents=True)
    (dossier_modeles / lot / ".sources.json").write_text(json.dumps({identifiant: {
        "date_creation": "2026-01-01T00:00:00+00:00",
        "fichier_source": f"{lot}/chaise.obj",
        "fichier_archive": None,
    }}), encoding="utf-8")
    (dossier_modeles / ".imports").mkdir()
    etat = dossier_modeles / ".imports" / f"{lot}.json"
    etat.write_text(ImportationProgression(
        id=lot,
        date_creation="2026-01-01T00:00:00+00:00",
        statut="en_attente_traitement",
        nombre_modeles=1,
        fichiers_modeles=["chaise.obj"],
        etapes=[
            EtapeImportation(id="import", titre="Import", statut="terminee"),
            EtapeImportation(id="lot-c", titre="Indexation", statut="en_attente"),
        ],
        message="En attente",
    ).model_dump_json(), encoding="utf-8")

    ServiceIndexation(ServiceChroma(tmp_path / "chroma"), dossier_modeles).indexer_fiches(
        ChargeurFiches(dossier_fiches)
    )

    suivi = ImportationProgression.model_validate_json(etat.read_text(encoding="utf-8"))
    assert suivi.statut == "terminee"
    assert next(e for e in suivi.etapes if e.id == "lot-c").statut == "terminee"
