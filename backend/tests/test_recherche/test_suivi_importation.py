import json
from pathlib import Path

from src.contrats.schemas.recherche import EtapeImportation, ImportationProgression
from src.ollama.client import StatistiquesTokens
from src.recherche.suivi_importation import mettre_a_jour_etape

ID_MODELE = "a3f1c2d4e5b60789"
ID_LOT = "import-00000000000000000000000000000001"


def _creer_lot(models_dir: Path, importation: ImportationProgression) -> None:
    dossier_lot = models_dir / ID_LOT
    dossier_lot.mkdir(parents=True)
    (dossier_lot / ".sources.json").write_text(
        json.dumps(
            {
                ID_MODELE: {
                    "date_creation": "2026-01-01T00:00:00+00:00",
                    "fichier_source": f"{ID_LOT}/chaise.obj",
                    "fichier_archive": None,
                }
            }
        ),
        encoding="utf-8",
    )
    dossier_etats = models_dir / ".imports"
    dossier_etats.mkdir()
    (dossier_etats / f"{ID_LOT}.json").write_text(
        importation.model_dump_json(),
        encoding="utf-8",
    )


def _importation(etapes: list[EtapeImportation]) -> ImportationProgression:
    return ImportationProgression(
        id=ID_LOT,
        date_creation="2026-01-01T00:00:00+00:00",
        statut="en_attente_traitement",
        nombre_modeles=1,
        fichiers_modeles=["chaise.obj"],
        etapes=etapes,
        message="En attente",
    )


def _charger_etat(models_dir: Path) -> ImportationProgression:
    return ImportationProgression.model_validate_json(
        (models_dir / ".imports" / f"{ID_LOT}.json").read_text(encoding="utf-8")
    )


def test_suivi_compatibilite_ancien_lot_b_agrege_les_sous_etapes(tmp_path: Path):
    models_dir = tmp_path / "models"
    importation = _importation(
        [
            EtapeImportation(id="import", titre="Import", statut="terminee"),
            EtapeImportation(id="lot-a", titre="Lot A", statut="terminee"),
            EtapeImportation(id="lot-b", titre="Lot B", statut="en_attente"),
            EtapeImportation(id="lot-c", titre="Lot C", statut="a_venir"),
        ]
    )
    _creer_lot(models_dir, importation)

    for identifiant, duree, tokens in [
        ("lot-b-vlm", 10, StatistiquesTokens(3, 2)),
        ("lot-b-llm", 20, StatistiquesTokens(5, 7)),
        ("lot-b-embedding", 3, StatistiquesTokens(11, 0)),
    ]:
        assert mettre_a_jour_etape(
            models_dir,
            ID_MODELE,
            identifiant,
            "terminee",
            duree_ms=duree,
            tokens=tokens,
        )

    assert mettre_a_jour_etape(
        models_dir,
        ID_MODELE,
        "lot-c",
        "terminee",
        duree_ms=4,
    )
    resultat = _charger_etat(models_dir)
    lot_b = next(etape for etape in resultat.etapes if etape.id == "lot-b")
    lot_c = next(etape for etape in resultat.etapes if etape.id == "lot-c")
    assert resultat.statut == "terminee"
    assert lot_b.statut == "terminee"
    assert lot_b.duree_ms == 33
    assert (lot_b.tokens_entree, lot_b.tokens_sortie, lot_b.tokens_total) == (19, 9, 28)
    assert lot_c.statut == "terminee"


def test_suivi_marque_les_tokens_indisponibles_si_ollama_ne_les_renvoie_pas(
    tmp_path: Path,
):
    models_dir = tmp_path / "models"
    importation = _importation(
        [
            EtapeImportation(id="import", titre="Import", statut="terminee"),
            EtapeImportation(id="lot-a", titre="Lot A", statut="terminee"),
            EtapeImportation(id="lot-b-vlm", titre="VLM", statut="en_cours"),
            EtapeImportation(id="lot-b-llm", titre="LLM", statut="a_venir"),
            EtapeImportation(id="lot-b-embedding", titre="Embedding", statut="a_venir"),
            EtapeImportation(id="lot-c", titre="Lot C", statut="a_venir"),
        ]
    )
    _creer_lot(models_dir, importation)

    mettre_a_jour_etape(
        models_dir,
        ID_MODELE,
        "lot-b-vlm",
        "terminee",
        tokens=StatistiquesTokens(None, None),
    )

    etape = next(
        etape for etape in _charger_etat(models_dir).etapes if etape.id == "lot-b-vlm"
    )
    assert etape.statut == "terminee"
    assert etape.tokens_complets is False
    assert etape.tokens_entree is None
    assert etape.tokens_sortie is None
    assert etape.tokens_total is None
