"""Suivi partagé des transferts de fichiers observés par l'API."""

import asyncio
import logging
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)
INTERVALLE_ECRITURE_OCTETS = 1024 * 1024
INTERVALLE_ECRITURE_S = 0.5
DUREE_TRANSFERT_INACTIF = timedelta(minutes=30)
DUREE_AFFICHAGE_TERMINE = timedelta(seconds=20)


class TeleversementPartage(BaseModel):
    id: UUID
    nombre_fichiers: int = Field(ge=1, le=250)
    octets_recus: int = Field(ge=0)
    octets_total: int = Field(ge=0)
    statut: Literal["envoi", "preparation", "echec"]
    mis_a_jour: datetime


def _chemin_suivi(models_dir: Path, identifiant: UUID) -> Path:
    return models_dir / ".uploads" / f"{identifiant.hex}.json"


def _sauvegarder(models_dir: Path, suivi: TeleversementPartage) -> None:
    chemin = _chemin_suivi(models_dir, suivi.id)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    temporaire = chemin.with_suffix(".tmp")
    temporaire.write_text(suivi.model_dump_json(indent=2), encoding="utf-8")
    temporaire.replace(chemin)


def lister_televersements_actifs(models_dir: Path) -> list[TeleversementPartage]:
    dossier = models_dir / ".uploads"
    if not dossier.is_dir():
        return []

    maintenant = datetime.now(UTC)
    actifs: list[TeleversementPartage] = []
    for chemin in dossier.glob("*.json"):
        try:
            suivi = TeleversementPartage.model_validate_json(
                chemin.read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            logger.exception("Impossible de lire le suivi de téléversement %s.", chemin)
            raise

        duree_max = (
            DUREE_TRANSFERT_INACTIF
            if suivi.statut == "envoi"
            else DUREE_AFFICHAGE_TERMINE
        )
        if maintenant - suivi.mis_a_jour > duree_max:
            chemin.unlink(missing_ok=True)
            continue
        actifs.append(suivi)
    return sorted(actifs, key=lambda suivi: suivi.mis_a_jour)


class SuiviTeleversementsMiddleware:
    """Compte les octets reçus d'un transfert et publie son état sur disque."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or scope["path"] != "/api/models/uploads"
        ):
            await self.app(scope, receive, send)
            return

        headers = dict(scope.get("headers", []))
        try:
            identifiant = UUID(headers[b"x-upload-id"].decode("ascii"))
            nombre_fichiers = int(headers[b"x-upload-files"].decode("ascii"))
        except (KeyError, UnicodeDecodeError, ValueError):
            await self.app(scope, receive, send)
            return
        if not 1 <= nombre_fichiers <= 250:
            await self.app(scope, receive, send)
            return

        application = scope.get("app")
        models_dir = getattr(getattr(application, "state", None), "models_dir", None)
        if not isinstance(models_dir, Path):
            await self.app(scope, receive, send)
            return

        try:
            taille_totale = max(0, int(headers.get(b"content-length", b"0")))
        except ValueError:
            taille_totale = 0

        suivi = TeleversementPartage(
            id=identifiant,
            nombre_fichiers=nombre_fichiers,
            octets_recus=0,
            octets_total=taille_totale,
            statut="envoi",
            mis_a_jour=datetime.now(UTC),
        )
        try:
            await asyncio.to_thread(_sauvegarder, models_dir, suivi)
        except OSError:
            logger.exception(
                "Impossible de créer le suivi du téléversement %s.", identifiant
            )
            await self.app(scope, receive, send)
            return

        octets_recus = 0
        octets_persistes = 0
        derniere_ecriture = time.monotonic()
        statut_http = 500

        async def recevoir_avec_suivi():
            nonlocal octets_recus, octets_persistes, derniere_ecriture, suivi
            message = await receive()
            if message["type"] == "http.request":
                octets_recus += len(message.get("body", b""))
                maintenant = time.monotonic()
                fin_corps = not message.get("more_body", False)
                if (
                    fin_corps
                    or octets_recus - octets_persistes >= INTERVALLE_ECRITURE_OCTETS
                    or maintenant - derniere_ecriture >= INTERVALLE_ECRITURE_S
                ):
                    suivi = suivi.model_copy(
                        update={
                            "octets_recus": octets_recus,
                            "mis_a_jour": datetime.now(UTC),
                        }
                    )
                    try:
                        await asyncio.to_thread(_sauvegarder, models_dir, suivi)
                        octets_persistes = octets_recus
                        derniere_ecriture = maintenant
                    except OSError:
                        logger.exception(
                            "Impossible d'actualiser le suivi du téléversement %s.",
                            identifiant,
                        )
            return message

        async def envoyer_avec_suivi(message):
            nonlocal statut_http, suivi
            if message["type"] == "http.response.start":
                statut_http = message["status"]
            if message["type"] == "http.response.body" and not message.get(
                "more_body", False
            ):
                suivi = suivi.model_copy(
                    update={
                        "octets_recus": max(octets_recus, octets_persistes),
                        "statut": "preparation" if statut_http < 400 else "echec",
                        "mis_a_jour": datetime.now(UTC),
                    }
                )
                try:
                    await asyncio.to_thread(_sauvegarder, models_dir, suivi)
                except OSError:
                    logger.exception(
                        "Impossible de finaliser le suivi du téléversement %s.",
                        identifiant,
                    )
            await send(message)

        try:
            await self.app(scope, recevoir_avec_suivi, envoyer_avec_suivi)
        except BaseException:
            suivi = suivi.model_copy(
                update={"statut": "echec", "mis_a_jour": datetime.now(UTC)}
            )
            try:
                await asyncio.to_thread(_sauvegarder, models_dir, suivi)
            except OSError:
                logger.exception(
                    "Impossible de marquer le téléversement %s en échec.",
                    identifiant,
                )
            raise
