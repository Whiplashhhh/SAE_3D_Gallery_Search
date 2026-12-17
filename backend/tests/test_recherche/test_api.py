import hashlib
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


def _ajouter_fiche_indexee(client: TestClient, identifiant: str) -> None:
    donnees = json.loads(FICHE_CHAISE.read_text(encoding="utf-8"))
    donnees["id_modele"] = identifiant
    (client.app.state.chargeur_fiches.dossier / f"{identifiant}.json").write_text(
        json.dumps(donnees),
        encoding="utf-8",
    )


def _ecrire_manifeste_source(client: TestClient, identifiant: str, source: Path) -> None:
    chemin_relatif = source.relative_to(client.app.state.project_root).as_posix()
    manifeste = {
        "version": "1.0",
        "id_modele": identifiant,
        "fichier_source": chemin_relatif,
        "sha256": f"{identifiant}{'0' * 48}",
        "date_rendu": "2026-01-01T00:00:00Z",
        "moteur": "blender",
        "resolution": [512, 512],
        "nombre_vues": 1,
        "vues": [
            {
                "nom": "avant_droite_haut",
                "chemin": f"rendus/{identifiant}/avant_droite_haut.png",
                "azimut": 45.0,
                "elevation": 35.0,
            }
        ],
        "vignette": f"rendus/{identifiant}/vignette.png",
    }
    chemin_manifeste = (
        client.app.state.rendus_dir / identifiant / "manifeste_rendu.json"
    )
    chemin_manifeste.parent.mkdir(parents=True, exist_ok=True)
    chemin_manifeste.write_text(json.dumps(manifeste), encoding="utf-8")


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
    indexation = ServiceIndexation(chroma, tmp_path / "models")
    indexation.indexer_fiches(chargeur)

    embeddings = ServiceEmbedding(encodeur=lambda _: [1.0, 0.0, 0.0])
    app = FastAPI()
    app.state.chroma = chroma
    app.state.chargeur_fiches = chargeur
    app.state.indexation = indexation
    app.state.models_dir = tmp_path / "models"
    app.state.rendus_dir = tmp_path / "rendus"
    app.state.project_root = tmp_path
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


def test_api_retrouve_le_fichier_source_dans_le_manifeste(client: TestClient):
    source = client.app.state.models_dir / "maison" / "source" / "maison.fbx"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"fbx model")
    texture = client.app.state.models_dir / "maison" / "textures" / "texture.png"
    texture.parent.mkdir(parents=True)
    texture.write_bytes(b"texture data")
    _ecrire_manifeste_source(client, ID_CHAISE, source)

    details = client.get(f"/api/modeles/{ID_CHAISE}")
    fichier = client.get(f"/api/modeles/{ID_CHAISE}/fichier")
    ressource = client.get(f"/api/modeles/{ID_CHAISE}/ressources/texture.png")
    telechargement = client.get(f"/api/modeles/{ID_CHAISE}/telecharger")

    assert details.status_code == 200
    assert details.json()["fichier_3d_disponible"] is True
    assert (fichier.status_code, fichier.content) == (200, b"fbx model")
    assert (ressource.status_code, ressource.content) == (200, b"texture data")
    assert (telechargement.status_code, telechargement.content) == (200, b"fbx model")
    assert 'filename="maison.fbx"' in telechargement.headers["content-disposition"]


def test_api_ne_sert_pas_une_source_de_manifeste_hors_du_dossier_modeles(
    client: TestClient,
):
    source = client.app.state.project_root / "private" / "outside.obj"
    source.parent.mkdir(parents=True)
    source.write_bytes(b"not a model")
    _ecrire_manifeste_source(client, ID_CHAISE, source)

    details = client.get(f"/api/modeles/{ID_CHAISE}")
    fichier = client.get(f"/api/modeles/{ID_CHAISE}/fichier")
    ressource = client.get(f"/api/modeles/{ID_CHAISE}/ressources/outside.png")

    assert details.status_code == 200
    assert details.json()["fichier_3d_disponible"] is False
    assert fichier.status_code == 404
    assert ressource.status_code == 404


def test_api_catalogue_expose_une_date_pour_le_tri_des_nouveautes(client: TestClient):
    response = client.get("/api/models")

    assert response.status_code == 200
    chaise = next(modele for modele in response.json() if modele["id"] == ID_CHAISE)
    assert chaise["metadonnees"]["date_creation"]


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
    donnees = response.json()
    modeles = donnees["modeles"]
    assert [modele["nom"] for modele in modeles] == ["chaise", "maison"]
    id_chaise = hashlib.sha256(b"v 0 0 0").hexdigest()[:16]
    assert modeles[0]["id"] == id_chaise
    lot = modeles[0]["metadonnees"]["lot_import"]
    assert all(modele["metadonnees"]["lot_import"] == lot for modele in modeles)
    dossier_lot = client.app.state.models_dir / lot
    assert (dossier_lot / "atelier" / "chaise.obj").read_bytes() == b"v 0 0 0"
    assert (dossier_lot / "atelier" / "chaise.mtl").read_bytes() == b"newmtl bois"
    _ajouter_fiche_indexee(client, id_chaise)
    reponse_fichier = client.get(f"/api/modeles/{id_chaise}/fichier")
    assert reponse_fichier.status_code == 200
    assert reponse_fichier.content == b"v 0 0 0"
    reponse_telechargement = client.get(f"/api/modeles/{id_chaise}/telecharger")
    assert reponse_telechargement.status_code == 200
    assert reponse_telechargement.content == b"v 0 0 0"
    assert 'filename="chaise.obj"' in reponse_telechargement.headers["content-disposition"]
    modele_indexe = next(
        modele for modele in client.get("/api/models").json() if modele["id"] == id_chaise
    )
    assert modele_indexe["metadonnees"]["date_creation"]
    assert donnees["importation"]["id"] == lot
    assert donnees["importation"]["etapes"][0]["statut"] == "terminee"
    assert donnees["importation"]["etapes"][1]["statut"] == "en_attente"
    assert client.get("/api/imports").json()[0]["id"] == lot
    assert client.get(f"/api/imports/{lot}").json()["nombre_modeles"] == 2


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
    modeles = response.json()["modeles"]
    assert [modele["nom"] for modele in modeles] == ["maison", "voiture"]
    lot = modeles[0]["metadonnees"]["lot_import"]
    dossier_lot = client.app.state.models_dir / lot
    assert (dossier_lot / "lot" / "maison" / "scene.bin").read_bytes() == b"geometrie"
    archive_originale = contenu_zip.getvalue()
    assert (dossier_lot / "lot.zip").read_bytes() == archive_originale

    id_maison = hashlib.sha256(b'{"asset":{"version":"2.0"}}').hexdigest()[:16]
    modele_maison = next(modele for modele in modeles if modele["nom"] == "maison")
    assert modele_maison["id"] == id_maison
    _ajouter_fiche_indexee(client, id_maison)
    details = client.get(f"/api/modeles/{id_maison}")
    assert details.status_code == 200
    assert details.json()["fichier_3d_disponible"] is True
    reponse_telechargement = client.get(f"/api/modeles/{id_maison}/telecharger")
    assert reponse_telechargement.status_code == 200
    assert reponse_telechargement.content == archive_originale
    assert 'filename="lot.zip"' in reponse_telechargement.headers["content-disposition"]


def test_api_refuse_un_lot_sans_modele_3d(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("notes.txt", b"pas un modele", "text/plain"))],
    )

    assert response.status_code == 400
    assert list(client.app.state.models_dir.iterdir()) == []


def test_api_importation_inconnue_repond_404(client: TestClient):
    assert client.get("/api/imports/import-00000000000000000000000000000000").status_code == 404


def test_api_importation_refuse_un_identifiant_invalide(client: TestClient):
    assert client.get("/api/imports/identifiant-invalide").status_code == 404


def test_api_supprime_le_modele_et_ses_rendus_persistes(client: TestClient):
    identifiant = "b4e2d6f8a1c30579"
    client.app.state.models_dir.mkdir(parents=True, exist_ok=True)
    source = client.app.state.models_dir / f"{identifiant}.glb"
    source.write_bytes(b"modele 3D")
    dossier_rendus = client.app.state.rendus_dir / identifiant
    dossier_rendus.mkdir(parents=True)
    _ecrire_manifeste_source(client, identifiant, source)
    (dossier_rendus / "vignette.png").write_bytes(b"image")

    response = client.delete(f"/api/modeles/{identifiant}")

    assert response.status_code == 204
    assert not source.exists()
    assert not (client.app.state.chargeur_fiches.dossier / f"{identifiant}.json").exists()
    assert not dossier_rendus.exists()
    assert identifiant not in client.app.state.chroma.lister_identifiants()
    assert identifiant not in {
        modele["id"] for modele in client.get("/api/models").json()
    }


def test_api_supprime_source_d_un_modele_importe_sans_supprimer_ses_voisins(
    client: TestClient,
):
    response = client.post(
        "/api/models/uploads",
        files=[
            ("fichiers", ("atelier/chaise.obj", b"v 0 0 0", "application/octet-stream")),
            ("fichiers", ("atelier/maison.stl", b"solid maison", "application/octet-stream")),
        ],
    )
    modeles = response.json()["modeles"]
    id_chaise = modeles[0]["id"]
    id_maison = modeles[1]["id"]
    _ajouter_fiche_indexee(client, id_chaise)
    dossier_lot = client.app.state.models_dir / modeles[0]["metadonnees"]["lot_import"]
    sources_path = dossier_lot / ".sources.json"
    source_chaise = dossier_lot / "atelier" / "chaise.obj"
    source_maison = dossier_lot / "atelier" / "maison.stl"

    suppression = client.delete(f"/api/modeles/{id_chaise}")

    assert suppression.status_code == 204
    assert not source_chaise.exists()
    assert source_maison.is_file()
    assert id_chaise not in json.loads(sources_path.read_text(encoding="utf-8"))
    assert id_maison in json.loads(sources_path.read_text(encoding="utf-8"))
    suivi = client.get(f"/api/imports/{dossier_lot.name}").json()
    assert suivi["nombre_modeles"] == 1
    assert suivi["fichiers_modeles"] == ["atelier/maison.stl"]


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


def test_api_upload_range_le_fichier_sous_son_futur_id_modele(client: TestClient, tmp_path: Path):
    import hashlib

    contenu = b"o cube\nv 0 0 0\n"
    id_attendu = hashlib.sha256(contenu).hexdigest()[:16]

    reponse = client.post("/api/models/upload", files={"fichier": ("Mon_Cube.obj", contenu)})

    assert reponse.status_code == 201
    # Même identifiant que celui que les Lots A et B donneront au modèle : la page
    # détail retrouvera ce fichier une fois la fiche écrite
    assert reponse.json()["id"] == id_attendu
    assert reponse.json()["nom"] == "Mon Cube"
    # Aucun fichier temporaire ne reste : la surveillance ne lit jamais un fichier à moitié écrit
    assert sorted(p.name for p in (tmp_path / "models").iterdir()) == [f"{id_attendu}.obj"]
    assert (tmp_path / "models" / f"{id_attendu}.obj").read_bytes() == contenu


def test_api_import_groupe_donne_le_futur_id_modele_de_chaque_modele(client: TestClient):
    import hashlib

    response = client.post(
        "/api/models/uploads",
        files=[
            ("fichiers", ("atelier/chaise.obj", b"v 0 0 0", "application/octet-stream")),
            ("fichiers", ("atelier/maison.stl", b"solid maison", "application/octet-stream")),
        ],
    )

    assert response.status_code == 201
    resultat = response.json()
    # Mêmes identifiants que ceux que les Lots A et B donneront aux modèles
    assert [modele["id"] for modele in resultat["modeles"]] == [
        hashlib.sha256(b"v 0 0 0").hexdigest()[:16],
        hashlib.sha256(b"solid maison").hexdigest()[:16],
    ]
    assert resultat["importation"]["id"] == resultat["modeles"][0]["metadonnees"]["lot_import"]
    assert resultat["importation"]["statut"] == "en_attente_traitement"
    # Le dossier temporaire (caché, ignoré par la surveillance) a disparu
    assert sorted(
        p.name
        for p in client.app.state.models_dir.iterdir()
        if not p.name.startswith(".")
    ) == [resultat["importation"]["id"]]


def test_api_une_archive_zip_n_est_limitee_que_par_la_taille_d_un_import(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
):
    # Une archive regroupe un modèle et ses textures : la limite d'un fichier isolé
    # (50 Mo) ne s'y applique pas, seule celle de l'import entier compte
    import src.recherche.router as module_router

    contenu_zip = io.BytesIO()
    with zipfile.ZipFile(contenu_zip, "w") as archive:
        archive.writestr("tonneau/tonneau.obj", b"v 0 0 0\n" * 50)
        archive.writestr("tonneau/bois.png", b"\x89PNG" + b"0" * 200)
    monkeypatch.setattr(module_router, "TAILLE_MAX_MODELE", 100)

    accepte = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("tonneau.zip", contenu_zip.getvalue(), "application/zip"))],
    )
    refuse = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("gros.obj", b"v 0 0 0\n" * 50, "application/octet-stream"))],
    )

    assert accepte.status_code == 201
    assert refuse.status_code == 413
    assert "gros.obj" in refuse.json()["detail"]


def test_api_sert_la_vignette_et_les_vues_rendues_par_le_lot_a(client: TestClient, tmp_path: Path):
    # Aperçu de tout modèle, quel que soit son format : ce que Blender a rendu (Lot A)
    dossier = tmp_path / "rendus" / ID_CHAISE
    dossier.mkdir(parents=True)
    (dossier / "vignette.png").write_bytes(b"\x89PNG vignette")
    (dossier / "face.png").write_bytes(b"\x89PNG face")

    vignette = client.get(f"/api/modeles/{ID_CHAISE}/images/vignette")
    face = client.get(f"/api/modeles/{ID_CHAISE}/images/face")

    assert (vignette.status_code, vignette.content) == (200, b"\x89PNG vignette")
    assert vignette.headers["content-type"] == "image/png"
    assert (face.status_code, face.content) == (200, b"\x89PNG face")
    # Vue de la fiche sans image rendue
    assert client.get(f"/api/modeles/{ID_CHAISE}/images/droite").status_code == 404
    # Nom hors fiche : refusé sans toucher au disque (seuls vignette et les vues sont servis)
    assert client.get(f"/api/modeles/{ID_CHAISE}/images/manifeste_rendu").status_code == 404
    # Modèle inconnu
    assert client.get("/api/modeles/ffffffffffffffff/images/vignette").status_code == 404
