import asyncio
import logging
from contextlib import asynccontextmanager
from functools import partial

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from src.config import RACINE, obtenir_config
from src.ia.service_embedding import ServiceEmbedding
from src.ia.vectorisation import vectoriser_texte
from src.ollama.client import ClientOllama
from src.recherche.chargeur_fiches import ChargeurFiches
from src.recherche.router import router as recherche_router
from src.recherche.service_chroma import ServiceChroma
from src.recherche.service_indexation import ServiceIndexation
from src.recherche.service_recherche import ServiceRecherche
from src.recherche.suivi_televersements import SuiviTeleversementsMiddleware

configuration = obtenir_config()
# Mêmes dossiers que les Lots A et B : les chemins relatifs du .env partent de la racine du dépôt.
VECTOR_STORE_DIR = RACINE / configuration.chemin_chroma
MODELS_DIR = RACINE / configuration.dossier_modeles
FICHES_DIR = RACINE / configuration.dossier_fiches
RENDUS_DIR = RACINE / configuration.dossier_rendus
ollama = ClientOllama(
    str(configuration.ollama_base_url),
    configuration.modele_embedding,
    timeout_s=configuration.ollama_timeout_s,
    tentatives=configuration.ollama_tentatives,
    num_ctx=configuration.ollama_num_ctx,
)

INTERVALLE_SYNCHRO_S = 10
"""Délai maximal entre l'écriture d'une fiche par le Lot B et son apparition dans la recherche."""

journal_api = logging.getLogger("uvicorn.error")


async def synchroniser_en_continu() -> None:
    """Indexe les nouvelles fiches (et retire les fiches supprimées) sans redémarrer l'API."""
    while True:
        await asyncio.sleep(INTERVALLE_SYNCHRO_S)
        try:
            nouvelles = await asyncio.to_thread(
                indexation.indexer_fiches, chargeur_fiches
            )
        except Exception:  # noqa: BLE001 - une fiche illisible ne doit pas arrêter la synchronisation
            journal_api.exception("Synchronisation des fiches impossible")
            continue
        if nouvelles:
            journal_api.info("%d nouvelle(s) fiche(s) indexée(s)", nouvelles)


@asynccontextmanager
async def cycle_de_vie(_: FastAPI):
    tache = asyncio.create_task(synchroniser_en_continu())
    yield
    tache.cancel()


app = FastAPI(
    title="3D Gallery Search API",
    description="API de recherche sémantique pour modèles 3D",
    version="0.1.0",
    lifespan=cycle_de_vie,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.add_middleware(SuiviTeleversementsMiddleware)

MODELS_DIR.mkdir(parents=True, exist_ok=True)
chroma = ServiceChroma(VECTOR_STORE_DIR)
vectoriser_local = partial(
    vectoriser_texte,
    dimensions=configuration.dimension_embedding,
)
embeddings = ServiceEmbedding(vectoriser_local, ollama.embed)
chargeur_fiches = ChargeurFiches(FICHES_DIR)
indexation = ServiceIndexation(chroma, MODELS_DIR)
indexation.indexer_fiches(chargeur_fiches)

app.state.chroma = chroma
app.state.embeddings = embeddings
app.state.indexation = indexation
app.state.recherche = ServiceRecherche(chroma, embeddings, chargeur_fiches)
app.state.models_dir = MODELS_DIR
app.state.rendus_dir = RENDUS_DIR
app.state.project_root = RACINE
app.state.ollama = ollama
app.state.fiches_dir = FICHES_DIR
app.state.chargeur_fiches = chargeur_fiches
app.include_router(recherche_router, prefix="/api")


@app.get("/")
def read_root():
    return {"message": "API 3D Gallery Search active", "status": "ok"}
