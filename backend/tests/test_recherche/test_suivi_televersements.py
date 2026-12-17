from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.recherche.router import router
from src.recherche.suivi_televersements import SuiviTeleversementsMiddleware


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    app = FastAPI()
    app.state.models_dir = tmp_path / "modeles"
    app.state.models_dir.mkdir()
    app.add_middleware(SuiviTeleversementsMiddleware)
    app.include_router(router, prefix="/api")

    with TestClient(app) as test_client:
        yield test_client


def test_suivi_partage_le_transfert_reellement_recu(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        headers={
            "X-Upload-ID": "b3bd3480-f3a6-42f3-aa87-401e00fb2ec1",
            "X-Upload-Files": "1",
        },
        files=[("fichiers", ("maison.obj", b"o maison", "application/octet-stream"))],
    )

    assert response.status_code == 201
    with TestClient(client.app) as autre_client:
        suivis = autre_client.get("/api/televersements/actifs")

    assert suivis.status_code == 200
    assert len(suivis.json()) == 1
    assert suivis.json()[0]["id"] == "b3bd3480-f3a6-42f3-aa87-401e00fb2ec1"
    assert suivis.json()[0]["statut"] == "preparation"
    assert suivis.json()[0]["octets_recus"] == suivis.json()[0]["octets_total"]


def test_suivi_partage_un_echec_de_transfert(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        headers={
            "X-Upload-ID": "e5b3e934-689e-43ca-9266-f49d9a21526c",
            "X-Upload-Files": "1",
        },
        files=[("fichiers", ("notes.txt", b"notes", "text/plain"))],
    )

    assert response.status_code == 400
    suivis = client.get("/api/televersements/actifs")

    assert suivis.status_code == 200
    assert suivis.json()[0]["statut"] == "echec"


def test_suivi_ignore_les_requetes_sans_identifiant_de_transfert(client: TestClient):
    response = client.post(
        "/api/models/uploads",
        files=[("fichiers", ("maison.obj", b"o maison", "application/octet-stream"))],
    )

    assert response.status_code == 201
    assert client.get("/api/televersements/actifs").json() == []
