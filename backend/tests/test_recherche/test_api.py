import io
import json
import zipfile
from collections.abc import Iterator
from copy import deepcopy
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.ia.service_embedding import ServiceEmbedding
from src.recherche.chargeur_fiches import ChargeurFiches
from src.recherche.router import router
from src.recherche.service_chroma import ServiceChroma
from src.recherche.service_indexation import ServiceIndexation
from src.recherche.service_recherche import ServiceRecherche

FICHE_CHAISE = Path(__file__).parents[2] / "seed" / "fiches" / "chaise_bureau.json"
ID_CHAISE = "a3f1c2d4e5b60789"


class FauxOllama:
    def est_joignable(self) -> bool:
        return False


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    fiches_dir = tmp_path / "fiches"
    fiches_dir.mkdir()
    fiche_chaise = json.loads(FICHE_CHAISE.read_text(encoding="utf-8"))
    fiches = [
        (
            deepcopy(fiche_chaise),
            ID_CHAISE,
            "Chaise de bureau",
            "mobilier",
            [1.0, 0.0, 0.0],
        ),
        (
            deepcopy(fiche_chaise),
            "b4e2d6f8a1c30579",
            "Maison de campagne",
            "architecture",
            [0.0, 1.0, 0.0],
        ),
        (
            deepcopy(fiche_chaise),
            "c5f3e7a9b2d41680",
            "Voiture compacte",
            "vehicule",
            [0.6, 0.8, 0.0],
        ),
    ]

    for donnees, identifiant, titre, categorie, vecteur in fiches:
        donnees["id_modele"] = identifiant
        donnees["titre"] = titre
        donnees["categorie"] = categorie
        donnees["embedding"]["vecteur"] = vecteur
        (fiches_dir / f"{identifiant}.json").write_text(
            json.dumps(donnees),
            encoding="utf-8",
        )

    chargeur = ChargeurFiches(fiches_dir)
    chroma = ServiceChroma(tmp_path / "chroma")
    indexation = ServiceIndexation(chroma)
    indexation.indexer_fiches(chargeur)

    embeddings = ServiceEmbedding(encodeur=lambda _: [1.0, 0.0, 0.0])
    app = FastAPI()
    app.state.chroma = chroma
    app.state.chargeur_fiches = chargeur
    app.state.models_dir = tmp_path / "models"
    app.state.ollama = FauxOllama()
    app.state.recherche = ServiceRecherche(chroma, embeddings, chargeur)
    app.include_router(router, prefix="/api")

    with TestClient(app) as test_client:
        yield test_client


def test_api_sante_repond_sans_ollama(client: TestClient):
    response = client.get("/api/sante")

    assert response.status_code == 200
    assert response.json() == {
        "ollama_joignable": False,
        "fiches_indexees": 3,
        "vecteurs_indexes": 3,
    }


def test_api_modele_existant_repond_200(client: TestClient):
    response = client.get(f"/api/modeles/{ID_CHAISE}")

    assert response.status_code == 200
    assert response.json()["id"] == ID_CHAISE
    assert response.json()["nom"] == "Chaise de bureau"


def test_api_modele_absent_repond_404(client: TestClient):
    response = client.get("/api/modeles/ffffffffffffffff")

    assert response.status_code == 404


def test_api_recherche_trie_les_resultats_par_score(client: TestClient):
    response = client.get("/api/recherche", params={"q": "chaise", "k": 3})

    assert response.status_code == 200
    donnees = response.json()
    resultats = donnees["resultats"]
    scores = [resultat["score"] for resultat in resultats]

    assert donnees["nb_total"] == 3
    assert len(resultats) == 3
    assert resultats[0]["id"] == ID_CHAISE
    assert scores == sorted(scores, reverse=True)


def test_api_post_recherche_renvoie_un_extrait_de_description(client: TestClient):
    description = json.loads(FICHE_CHAISE.read_text(encoding="utf-8"))["description"]

    response = client.post(
        "/api/recherche",
        json={"texte": "chaise", "top_k": 3},
    )

    assert response.status_code == 200
    resultats = response.json()["resultats"]
    assert len(resultats) == 3
    assert resultats[0]["id"] == ID_CHAISE
    assert resultats[0]["extrait"] == description
    assert len(resultats[0]["extrait"]) <= 200


def test_api_post_recherche_limite_la_taille_de_l_extrait(client: TestClient):
    chemin_fiche = client.app.state.chargeur_fiches.dossier / f"{ID_CHAISE}.json"
    fiche = json.loads(chemin_fiche.read_text(encoding="utf-8"))
    fiche["description"] = "description pertinente " * 20
    chemin_fiche.write_text(json.dumps(fiche), encoding="utf-8")

    response = client.post("/api/recherche", json={"texte": "chaise"})

    assert response.status_code == 200
    extrait = response.json()["resultats"][0]["extrait"]
    assert len(extrait) <= 200
    assert extrait.startswith("description pertinente")
    assert extrait.endswith("…")


def test_api_post_recherche_filtre_par_categorie(client: TestClient):
    response = client.post(
        "/api/recherche",
        json={"texte": "modele", "top_k": 10, "categorie": "mobilier"},
    )

    assert response.status_code == 200
    donnees = response.json()
    assert donnees["nb_total"] == 1
    assert [resultat["id"] for resultat in donnees["resultats"]] == [ID_CHAISE]


def test_api_importe_plusieurs_modeles_et_leurs_fichiers_associes(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        files=[
            ("fichiers", ("atelier/chaise.obj", b"v 0 0 0", "application/octet-stream")),
            ("fichiers", ("atelier/chaise.mtl", b"newmtl bois", "text/plain")),
            ("fichiers", ("atelier/maison.stl", b"solid maison", "application/octet-stream")),
        ],
    )

    assert response.status_code == 201
    modeles = response.json()
    assert [modele["nom"] for modele in modeles] == ["chaise", "maison"]
    lot = modeles[0]["metadonnees"]["lot_import"]
    assert all(modele["metadonnees"]["lot_import"] == lot for modele in modeles)
    dossier_lot = client.app.state.models_dir / lot
    assert (dossier_lot / "atelier" / "chaise.obj").read_bytes() == b"v 0 0 0"
    assert (dossier_lot / "atelier" / "chaise.mtl").read_bytes() == b"newmtl bois"


def test_api_importe_chaque_modele_d_un_zip(client: TestClient):
    contenu_zip = io.BytesIO()
    with zipfile.ZipFile(contenu_zip, "w") as archive:
        archive.writestr("maison/maison.gltf", b'{"asset":{"version":"2.0"}}')
        archive.writestr("maison/scene.bin", b"geometrie")
        archive.writestr("voiture/voiture.obj", b"v 0 0 0")

    response = client.post(
        "/api/models/uploads",
        files=[
            ("fichiers", ("lot.zip", contenu_zip.getvalue(), "application/zip")),
        ],
    )

    assert response.status_code == 201
    modeles = response.json()
    assert [modele["nom"] for modele in modeles] == ["maison", "voiture"]
    lot = modeles[0]["metadonnees"]["lot_import"]
    dossier_lot = client.app.state.models_dir / lot
    assert (dossier_lot / "lot" / "maison" / "scene.bin").read_bytes() == b"geometrie"


def test_api_refuse_un_lot_sans_modele_3d(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("notes.txt", b"pas un modele", "text/plain"))],
    )

    assert response.status_code == 400
    assert list(client.app.state.models_dir.iterdir()) == []


def test_api_refuse_un_zip_invalide_sans_ecrire_de_fichier(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("modele.zip", b"ceci n'est pas un zip", "application/zip"))],
    )

    assert response.status_code == 400
    assert list(client.app.state.models_dir.iterdir()) == []


def test_api_refuse_une_archive_qui_tente_de_sortir_du_dossier(client: TestClient):
    contenu_zip = io.BytesIO()
    with zipfile.ZipFile(contenu_zip, "w") as archive:
        archive.writestr("../hors_archive.obj", b"ne pas extraire")

    response = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("lot.zip", contenu_zip.getvalue(), "application/zip"))],
    )

    assert response.status_code == 400
    assert not (client.app.state.models_dir.parent / "hors_archive.obj").exists()
    assert list(client.app.state.models_dir.iterdir()) == []
