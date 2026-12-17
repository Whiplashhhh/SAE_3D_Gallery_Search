"""
@author: WV

Tests de indexer_rendus() : parcours des manifestes du dossier des rendus,
avec un faux client (sans Ollama) et des images factices
"""
import json
from datetime import UTC, datetime

import pytest

from config import Config
from contrats import ManifesteRendu, Vue, charger_fiche, ecrire_json, lire_journal
from semantique import indexer_rendus
from semantique.pipeline import NOM_MANIFESTE, chemin_fiche

DIMENSION = 4

SORTIE_VUE = json.dumps({
    "description": "Chaise rouge.",
    "elements_visibles": ["assise"],
    "couleurs": ["rouge"],
    "materiaux": ["tissu"],
    "identifiable": True,
})

FUSION = json.dumps({
    "titre": "Chaise de bureau rouge",
    "description": "Chaise de bureau rouge à roulettes.",
    "categorie": "mobilier",
    "mots_cles": ["chaise", "bureau"],
    "etat": "intact",
    "divergences_entre_vues": [],
})


class FauxClient:
    """Décrit toute vue (appel avec images) et fusionne sinon ; vecteur fixe"""

    def __init__(self):
        self.nb_embed = 0

    def chat(self, modele, messages, schema=None, images=None):
        return SORTIE_VUE if images else FUSION

    def embed(self, textes):
        self.nb_embed += 1
        return [0.1] * DIMENSION


@pytest.fixture
def config(monkeypatch, tmp_path):
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://10.0.0.5:11434")
    monkeypatch.setenv("MODELE_VLM", "qwen3-vl:8b-instruct")
    monkeypatch.setenv("MODELE_LLM", "gemma4:26b")
    monkeypatch.setenv("MODELE_EMBEDDING", "embeddinggemma")
    monkeypatch.setenv("DIMENSION_EMBEDDING", str(DIMENSION))
    monkeypatch.setenv("OLLAMA_TENTATIVES", "1")
    monkeypatch.setenv("CHEMIN_JOURNAL", str(tmp_path / "indexation.jsonl"))
    return Config(_env_file=tmp_path / "absent.env")


def rendre(racine, config, sha256, *, avec_images=True):
    """Écrit sous racine le manifeste (et les PNG factices) que produirait le Lot A"""
    id_modele = sha256[:16]
    dossier = config.dossier_rendus / id_modele
    vues = []
    for nom in ["avant_droite_haut", "arriere_gauche_haut"]:
        chemin = dossier / f"{nom}.png"
        if avec_images:
            (racine / chemin).parent.mkdir(parents=True, exist_ok=True)
            (racine / chemin).write_bytes(b"faux png")
        vues.append(Vue(nom=nom, chemin=chemin.as_posix(), azimut=45.0, elevation=30.0))
    manifeste = ManifesteRendu(
        version="1.0",
        id_modele=id_modele,
        fichier_source=f"donnees/modeles/{id_modele}.glb",
        sha256=sha256,
        date_rendu=datetime.now(UTC),
        moteur="blender",
        resolution=(512, 512),
        nombre_vues=len(vues),
        vues=vues,
        vignette=(dossier / "vignette.png").as_posix(),
    )
    return ecrire_json(manifeste, racine / dossier / NOM_MANIFESTE)


def test_seul_le_nouveau_modele_est_indexe(config, tmp_path):
    deja = rendre(tmp_path, config, "aa" * 32)
    nouveau = rendre(tmp_path, config, "bb" * 32)
    fiche_existante = chemin_fiche("aa" * 8, config, tmp_path)
    fiche_existante.parent.mkdir(parents=True)
    fiche_existante.write_text("fiche déjà écrite", encoding="utf-8")
    client = FauxClient()

    bilan = indexer_rendus(client, config=config, racine=tmp_path)

    assert bilan.indexes == [nouveau]
    assert bilan.sautes == [deja]
    assert bilan.echecs == []
    assert client.nb_embed == 1
    # La fiche existante n'est pas réécrite, la nouvelle se relit avec FicheModele
    assert fiche_existante.read_text(encoding="utf-8") == "fiche déjà écrite"
    assert sorted(fiche_existante.parent.iterdir()) == [
        fiche_existante,
        chemin_fiche("bb" * 8, config, tmp_path),
    ]
    fiche = charger_fiche(chemin_fiche("bb" * 8, config, tmp_path))
    assert fiche.id_modele == "bb" * 8


def test_un_echec_n_arrete_pas_les_autres(config, tmp_path):
    sans_images = rendre(tmp_path, config, "aa" * 32, avec_images=False)
    invalide = tmp_path / config.dossier_rendus / "cccccccccccccccc" / NOM_MANIFESTE
    invalide.parent.mkdir(parents=True)
    invalide.write_text('{"version": "1.0"}', encoding="utf-8")
    valide = rendre(tmp_path, config, "dd" * 32)

    bilan = indexer_rendus(FauxClient(), config=config, racine=tmp_path)

    assert bilan.indexes == [valide]
    assert bilan.echecs == [sans_images, invalide]
    assert not chemin_fiche("aa" * 8, config, tmp_path).exists()
    assert chemin_fiche("dd" * 8, config, tmp_path).exists()
    erreurs = [(e.evenement, e.id_modele) for e in lire_journal(config.chemin_journal)
               if e.niveau == "erreur"]
    assert erreurs == [("indexation_abandonnee", "aa" * 8), ("manifeste_invalide", None)]


def test_dossier_des_rendus_absent(config, tmp_path):
    bilan = indexer_rendus(FauxClient(), config=config, racine=tmp_path)

    assert (bilan.indexes, bilan.sautes, bilan.echecs) == ([], [], [])


def test_les_manifestes_ignores_ne_sont_pas_retentes(config, tmp_path):
    # La surveillance continue passe ses échecs ici : un modèle en échec ne relance
    # pas le serveur Ollama à chaque passage
    deja_en_echec = rendre(tmp_path, config, "aa" * 32, avec_images=False)
    valide = rendre(tmp_path, config, "bb" * 32)
    client = FauxClient()

    bilan = indexer_rendus(client, config=config, racine=tmp_path, ignorer={deja_en_echec})

    assert (bilan.indexes, bilan.sautes, bilan.echecs) == ([valide], [], [])
    assert client.nb_embed == 1
    assert lire_journal(config.chemin_journal) == []
