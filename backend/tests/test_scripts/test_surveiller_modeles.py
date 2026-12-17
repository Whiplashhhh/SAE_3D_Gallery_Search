"""
Tests d'un passage de la surveillance continue (Lots A puis B), avec un faux
rendu et une fausse indexation (sans Blender ni Ollama)
"""
import asyncio
import zipfile
from pathlib import Path

from contrats import lire_journal
from rendu.orchestrateur import ErreurRendu
from scripts.surveiller_modeles import (
    Echecs,
    modeles_presents,
    passage,
    passage_async,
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
            indexer=indexer,
            chemin_journal=tmp_path / "journal.jsonl",
        )
    )

    assert rendu_appels == [modele]
    assert resultat == Echecs()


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
