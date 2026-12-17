"""
Tests d'un passage de la surveillance continue (Lots A puis B), avec un faux
rendu et une fausse indexation (sans Blender ni Ollama)
"""
import asyncio
import hashlib
import json
import zipfile
from pathlib import Path

from contrats import lire_journal
from contrats.schemas.recherche import EtapeImportation, ImportationProgression
from rendu.orchestrateur import ErreurRendu
from scripts.surveiller_modeles import (
    Echecs,
    modeles_presents,
    passage,
    passage_async,
    traiter_suppressions,
)
from semantique import BilanIndexation


class FausseChaine:
    """Garde les appels ; rend en échec les modèles nommés et renvoie le bilan donné"""

    def __init__(self, *, rendus_en_echec=(), bilan=None):
        self.rendus_en_echec = set(rendus_en_echec)
        self.bilan = bilan or BilanIndexation()
        self.rendus = []
        self.ignores = []

    def rendre(self, modele: Path) -> None:
        self.rendus.append(modele.name)
        if modele.name in self.rendus_en_echec:
            raise ErreurRendu("Blender a planté")

    def indexer(self, *, ignorer) -> BilanIndexation:
        self.ignores.append(set(ignorer))
        return self.bilan


def lancer(chaine, echecs, dossier, journal):
    return passage(
        echecs, dossier, rendre=chaine.rendre, indexer=chaine.indexer, chemin_journal=journal
    )


def test_rend_chaque_modele_puis_indexe(tmp_path):
    (tmp_path / "chaise.obj").write_text("o chaise")
    (tmp_path / "sous").mkdir()
    (tmp_path / "sous" / "maison.fbx").write_text("fbx")
    (tmp_path / "notes.txt").write_text("pas un modèle")
    chaine = FausseChaine()

    echecs = lancer(chaine, Echecs(), tmp_path, tmp_path / "journal.jsonl")

    assert chaine.rendus == ["chaise.obj", "maison.fbx"]
    assert chaine.ignores == [set()]
    assert echecs == Echecs()


def test_un_rendu_en_echec_est_journalise_et_n_est_pas_retente(tmp_path):
    (tmp_path / "casse.obj").write_text("o casse")
    (tmp_path / "bon.obj").write_text("o bon")
    journal = tmp_path / "journal.jsonl"
    chaine = FausseChaine(rendus_en_echec={"casse.obj"})

    echecs = lancer(chaine, Echecs(), tmp_path, journal)
    lancer(chaine, echecs, tmp_path, journal)

    # bon.obj est redemandé (le Lot A saute lui-même ce qui est fait), casse.obj non
    assert chaine.rendus == ["bon.obj", "casse.obj", "bon.obj"]
    assert echecs.modeles == {tmp_path / "casse.obj"}
    entrees = lire_journal(journal)
    assert [(e.lot, e.evenement, e.niveau) for e in entrees] == [("A", "rendu_abandonne", "erreur")]


def test_les_echecs_du_lot_b_sont_ignores_au_passage_suivant(tmp_path):
    manifeste = tmp_path / "rendus" / "aaaa" / "manifeste_rendu.json"
    chaine = FausseChaine(bilan=BilanIndexation(echecs=[manifeste]))

    echecs = lancer(chaine, Echecs(), tmp_path / "modeles", tmp_path / "journal.jsonl")
    lancer(chaine, echecs, tmp_path / "modeles", tmp_path / "journal.jsonl")

    assert chaine.ignores == [set(), {manifeste}]


def test_passage_asynchrone_attend_l_indexation(tmp_path):
    modele = tmp_path / "chaise.obj"
    modele.write_text("o chaise")
    manifeste = tmp_path / "rendus" / "chaise" / "manifeste_rendu.json"
    rendu_appels = []

    async def indexer(*, ignorer):
        await asyncio.sleep(0)
        assert ignorer == set()
        return BilanIndexation(indexes=[manifeste])

    resultat = asyncio.run(
        passage_async(
            Echecs(),
            tmp_path,
            rendre=lambda chemin: rendu_appels.append(chemin),
            rendre_approfondi=lambda chemin: rendu_appels.append(chemin),
            indexer=indexer,
            chemin_journal=tmp_path / "journal.jsonl",
        )
    )

    assert rendu_appels == [modele]
    assert resultat == Echecs()


def test_une_action_approfondie_rend_quatre_vues_et_retraite_le_manifeste_en_echec(
    tmp_path,
):
    modele = tmp_path / "chaise.obj"
    modele.write_text("o chaise")
    identifiant = hashlib.sha256(modele.read_bytes()).hexdigest()[:16]
    action = tmp_path / ".actions" / f"{identifiant}.deep"
    action.parent.mkdir()
    action.write_text("import-abc")
    manifeste = tmp_path / "rendus" / identifiant / "manifeste_rendu.json"
    rendus_normaux = []
    rendus_approfondis = []
    ignores = []

    async def indexer(*, ignorer):
        ignores.append(set(ignorer))
        return BilanIndexation(indexes=[manifeste])

    resultat = asyncio.run(
        passage_async(
            Echecs(manifestes=frozenset({manifeste})),
            tmp_path,
            rendre=lambda chemin: rendus_normaux.append(chemin),
            rendre_approfondi=lambda chemin: rendus_approfondis.append(chemin),
            indexer=indexer,
            chemin_journal=tmp_path / "journal.jsonl",
        )
    )

    assert rendus_normaux == []
    assert rendus_approfondis == [modele]
    assert ignores == [set()]
    assert not action.exists()
    assert resultat == Echecs()


def test_une_action_approfondie_echouee_n_est_pas_retentee_automatiquement(tmp_path):
    modele = tmp_path / "chaise.obj"
    modele.write_text("o chaise")
    identifiant = hashlib.sha256(modele.read_bytes()).hexdigest()[:16]
    action = tmp_path / ".actions" / f"{identifiant}.deep"
    action.parent.mkdir()
    action.write_text("import-abc")
    manifeste = tmp_path / "rendus" / identifiant / "manifeste_rendu.json"
    rendus_approfondis = []
    rendus_normaux = []
    appels_indexeur = []

    async def indexer(*, ignorer):
        appels_indexeur.append(set(ignorer))
        if len(appels_indexeur) == 1:
            return BilanIndexation(echecs=[manifeste])
        return BilanIndexation()

    premiere_erreur = asyncio.run(
        passage_async(
            Echecs(),
            tmp_path,
            rendre=lambda chemin: rendus_normaux.append(chemin),
            rendre_approfondi=lambda chemin: rendus_approfondis.append(chemin),
            indexer=indexer,
            chemin_journal=tmp_path / "journal.jsonl",
        )
    )
    asyncio.run(
        passage_async(
            premiere_erreur,
            tmp_path,
            rendre=lambda chemin: rendus_normaux.append(chemin),
            rendre_approfondi=lambda chemin: rendus_approfondis.append(chemin),
            indexer=indexer,
            chemin_journal=tmp_path / "journal.jsonl",
        )
    )

    assert rendus_approfondis == [modele]
    assert rendus_normaux == [modele]
    assert appels_indexeur == [set(), {manifeste}]
    assert not action.exists()


def test_passage_asynchrone_ignore_un_lot_avec_suppression_demandee(tmp_path):
    identifiant_importation = "import-0123456789abcdef0123456789abcdef"
    dossier_lot = tmp_path / identifiant_importation
    dossier_lot.mkdir()
    (dossier_lot / "chaise.obj").write_text("o chaise")
    autre_importation = "import-fedcba9876543210fedcba9876543210"
    autre_dossier_lot = tmp_path / autre_importation
    autre_dossier_lot.mkdir()
    autre_modele = autre_dossier_lot / "maison.obj"
    autre_modele.write_text("o maison")
    actions = tmp_path / ".actions"
    actions.mkdir()
    (actions / f"{identifiant_importation}.delete").write_text(
        json.dumps({"modeles": ["0123456789abcdef"]})
    )
    id_autre_modele = hashlib.sha256(autre_modele.read_bytes()).hexdigest()[:16]
    action_approfondie = actions / f"{id_autre_modele}.deep"
    action_approfondie.write_text(autre_importation)
    rendus = []
    indexations = []

    async def indexer(*, ignorer):
        indexations.append(ignorer)
        return BilanIndexation()

    resultat = asyncio.run(
        passage_async(
            Echecs(),
            tmp_path,
            rendre=lambda chemin: rendus.append(chemin),
            rendre_approfondi=lambda chemin: rendus.append(chemin),
            indexer=indexer,
            chemin_journal=tmp_path / "journal.jsonl",
        )
    )

    assert rendus == [autre_modele]
    assert indexations == []
    assert action_approfondie.is_file()
    assert resultat == Echecs()


def test_traiter_suppression_efface_le_lot_et_conserve_son_etat_final(tmp_path):
    identifiant_importation = "import-0123456789abcdef0123456789abcdef"
    identifiant_modele = "0123456789abcdef"
    models_dir = tmp_path / "models"
    dossier_lot = models_dir / identifiant_importation
    dossier_lot.mkdir(parents=True)
    (dossier_lot / ".sources.json").write_text(
        json.dumps({identifiant_modele: {"fichier_source": f"{identifiant_importation}/chaise.obj"}})
    )
    (dossier_lot / "chaise.obj").write_text("o chaise")
    fiches = tmp_path / "fiches"
    fiches.mkdir()
    (fiches / f"{identifiant_modele}.json").write_text("{}")
    rendus = tmp_path / "rendus"
    dossier_rendus = rendus / identifiant_modele
    dossier_rendus.mkdir(parents=True)
    (dossier_rendus / "manifeste_rendu.json").write_text("{}")
    imports = models_dir / ".imports"
    imports.mkdir()
    etat = ImportationProgression(
        id=identifiant_importation,
        date_creation="2026-01-01T00:00:00+00:00",
        statut="en_cours",
        nombre_modeles=1,
        fichiers_modeles=["chaise.obj"],
        etapes=[EtapeImportation(id="import", titre="Import", statut="terminee")],
        message="Suppression demandée.",
        suppression_demandee=True,
    )
    chemin_etat = imports / f"{identifiant_importation}.json"
    chemin_etat.write_text(etat.model_dump_json())
    actions = models_dir / ".actions"
    actions.mkdir()
    marqueur = actions / f"{identifiant_importation}.delete"
    marqueur.write_text(json.dumps({"modeles": [identifiant_modele]}))

    traiter_suppressions(models_dir, fiches, rendus)

    resultat = ImportationProgression.model_validate_json(
        chemin_etat.read_text(encoding="utf-8")
    )
    assert not dossier_lot.exists()
    assert not (fiches / f"{identifiant_modele}.json").exists()
    assert not dossier_rendus.exists()
    assert not marqueur.exists()
    assert resultat.statut == "suppression_terminee"


def test_traiter_suppression_preserve_un_modele_partage_avec_un_autre_lot(tmp_path):
    identifiant_importation = "import-0123456789abcdef0123456789abcdef"
    identifiant_autre_importation = "import-fedcba9876543210fedcba9876543210"
    identifiant_modele = "0123456789abcdef"
    models_dir = tmp_path / "models"
    premier_lot = models_dir / identifiant_importation
    second_lot = models_dir / identifiant_autre_importation
    premier_lot.mkdir(parents=True)
    second_lot.mkdir(parents=True)
    (premier_lot / ".sources.json").write_text(json.dumps({identifiant_modele: {}}))
    (second_lot / ".sources.json").write_text(json.dumps({identifiant_modele: {}}))
    fiches = tmp_path / "fiches"
    fiches.mkdir()
    fiche = fiches / f"{identifiant_modele}.json"
    fiche.write_text("{}")
    rendus = tmp_path / "rendus"
    dossier_rendus = rendus / identifiant_modele
    dossier_rendus.mkdir(parents=True)
    imports = models_dir / ".imports"
    imports.mkdir()
    etat = ImportationProgression(
        id=identifiant_importation,
        date_creation="2026-01-01T00:00:00+00:00",
        statut="en_cours",
        nombre_modeles=1,
        fichiers_modeles=["chaise.obj"],
        etapes=[EtapeImportation(id="import", titre="Import", statut="terminee")],
        message="Suppression demandée.",
        suppression_demandee=True,
    )
    (imports / f"{identifiant_importation}.json").write_text(etat.model_dump_json())
    actions = models_dir / ".actions"
    actions.mkdir()
    (actions / f"{identifiant_importation}.delete").write_text(
        json.dumps({"modeles": [identifiant_modele]})
    )

    traiter_suppressions(models_dir, fiches, rendus)

    assert not premier_lot.exists()
    assert second_lot.is_dir()
    assert fiche.is_file()
    assert dossier_rendus.is_dir()


def test_traiter_suppression_reprend_un_etat_sauvegarde_sans_marqueur(tmp_path):
    identifiant_importation = "import-0123456789abcdef0123456789abcdef"
    identifiant_modele = "0123456789abcdef"
    models_dir = tmp_path / "models"
    dossier_lot = models_dir / identifiant_importation
    dossier_lot.mkdir(parents=True)
    (dossier_lot / ".sources.json").write_text(
        json.dumps({identifiant_modele: {"fichier_source": f"{identifiant_importation}/chaise.obj"}})
    )
    (dossier_lot / "chaise.obj").write_text("o chaise")
    fiches = tmp_path / "fiches"
    fiches.mkdir()
    (fiches / f"{identifiant_modele}.json").write_text("{}")
    rendus = tmp_path / "rendus"
    (rendus / identifiant_modele).mkdir(parents=True)
    imports = models_dir / ".imports"
    imports.mkdir()
    etat = ImportationProgression(
        id=identifiant_importation,
        date_creation="2026-01-01T00:00:00+00:00",
        statut="en_cours",
        nombre_modeles=1,
        fichiers_modeles=["chaise.obj"],
        etapes=[EtapeImportation(id="import", titre="Import", statut="terminee")],
        message="Suppression demandée.",
        suppression_demandee=True,
    )
    chemin_etat = imports / f"{identifiant_importation}.json"
    chemin_etat.write_text(etat.model_dump_json())
    (models_dir / ".actions").mkdir()

    traiter_suppressions(models_dir, fiches, rendus)

    assert not dossier_lot.exists()
    assert not (fiches / f"{identifiant_modele}.json").exists()
    assert not (models_dir / ".actions" / f"{identifiant_importation}.delete").exists()
    resultat = ImportationProgression.model_validate_json(
        chemin_etat.read_text(encoding="utf-8")
    )
    assert resultat.statut == "suppression_terminee"


def test_une_archive_n_est_dezippee_qu_une_fois(tmp_path):
    with zipfile.ZipFile(tmp_path / "pack.zip", "w") as archive:
        archive.writestr("tonneau.obj", "o tonneau")

    assert modeles_presents(tmp_path) == [tmp_path / "pack" / "tonneau.obj"]
    extrait = tmp_path / "pack" / "tonneau.obj"
    extrait.write_text("modifié après extraction")

    # Une nouvelle extraction réécrirait le fichier, peut-être pendant que Blender le lit
    assert modeles_presents(tmp_path) == [extrait]
    assert extrait.read_text() == "modifié après extraction"


def test_dossier_des_modeles_absent(tmp_path):
    assert modeles_presents(tmp_path / "absent") == []


def test_les_dossiers_caches_sont_ignores(tmp_path):
    # L'import groupé de l'API écrit d'abord dans un dossier temporaire caché du dossier
    # surveillé : un modèle encore en cours d'écriture ne doit pas être rendu
    (tmp_path / ".import-abc" / "contenu").mkdir(parents=True)
    (tmp_path / ".import-abc" / "contenu" / "chaise.obj").write_text("o chai")
    (tmp_path / "import-final").mkdir()
    (tmp_path / "import-final" / "maison.obj").write_text("o maison")

    assert modeles_presents(tmp_path) == [tmp_path / "import-final" / "maison.obj"]
