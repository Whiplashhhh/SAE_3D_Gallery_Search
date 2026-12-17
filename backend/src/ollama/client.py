from __future__ import annotations

import asyncio
import base64
import json
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Self

import httpx


class OllamaErreur(RuntimeError):
    """Exception métier levée quand Ollama ne répond pas correctement."""


@dataclass(frozen=True)
class StatistiquesTokens:
    """Compteurs exacts renvoyés par Ollama pour un appel."""

    entree: int | None
    sortie: int | None

    @property
    def total(self) -> int | None:
        if self.entree is None or self.sortie is None:
            return None
        return self.entree + self.sortie


@dataclass
class AccumulateurTokens:
    """Additionne les compteurs d'appels et invalide le total s'il en manque."""

    appels: int = 0
    entree: int = 0
    sortie: int = 0
    complet: bool = True

    def ajouter(self, statistiques: StatistiquesTokens) -> None:
        self.appels += 1
        if statistiques.entree is None or statistiques.sortie is None:
            self.complet = False
            return
        self.entree += statistiques.entree
        self.sortie += statistiques.sortie

    def resultat(self) -> StatistiquesTokens | None:
        if not self.appels:
            return None
        if not self.complet:
            return StatistiquesTokens(None, None)
        return StatistiquesTokens(self.entree, self.sortie)


def _compteur(reponse: dict[str, Any], cle: str) -> int | None:
    valeur = reponse.get(cle)
    if type(valeur) is int and valeur >= 0:
        return valeur
    return None


class ReponseVide(OllamaErreur):
    """Ollama a répondu sans texte, par exemple quand la réflexion du modèle a épuisé
    le contexte (done_reason=length). Contrairement à une panne réseau, redemander
    peut suffire : c'est à l'appelant de relancer."""


class ClientOllama:
    """Client HTTP minimal pour les opérations Ollama utilisées par l'API."""

    def __init__(
        self,
        base_url: str,
        modele_embedding: str,
        timeout_s: float = 10,
        tentatives: int = 3,
        http_client: httpx.Client | None = None,
        num_ctx: int | None = None,
    ):
        """Mémorise l'URL du serveur, le modèle d'embedding et le délai maximal.

        num_ctx : taille du contexte des appels de chat ; None garde celle du serveur.
        """
        self.base_url = base_url.rstrip("/")
        self.modele_embedding = modele_embedding
        self.timeout_s = float(timeout_s)
        self.tentatives = max(1, int(tentatives))
        self.num_ctx = num_ctx
        self._client = http_client or httpx.Client()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, exc_type, exc_value, traceback) -> bool:
        self._client.close()
        return False

    def _requete_json(
        self, methode: str, chemin: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        """Effectue une requête avec relance automatique en cas d'échec temporaire."""
        dernier_erreur: Exception | None = None
        for essai in range(1, self.tentatives + 1):
            try:
                reponse = self._client.request(
                    methode,
                    f"{self.base_url}{chemin}",
                    json=payload,
                    timeout=self.timeout_s,
                )
                reponse.raise_for_status()
                return reponse.json()
            except (httpx.HTTPError, ValueError, json.JSONDecodeError) as erreur:
                dernier_erreur = erreur
                if essai == self.tentatives:
                    break
        raise OllamaErreur(
            f"Échec de la requête Ollama {methode} {chemin} après {self.tentatives} tentative(s)."
        ) from dernier_erreur

    def embed(self, textes: str | Sequence[str]) -> list[float] | list[list[float]]:
        """Demande des embeddings à Ollama et valide leur structure."""
        vecteur, _ = self.embed_avec_statistiques(textes)
        return vecteur

    def embed_avec_statistiques(
        self,
        textes: str | Sequence[str],
    ) -> tuple[list[float] | list[list[float]], StatistiquesTokens]:
        """Retourne les embeddings et le compteur de tokens d'entrée d'Ollama.

        La méthode accepte un texte unique ou une suite de textes. Une seule
        chaîne renvoie un vecteur simple ; plusieurs entrées renvoient une liste
        de vecteurs. Les erreurs HTTP/JSON déclenchent les tentatives puis une
        exception métier.
        """
        if isinstance(textes, str):
            donnees = [textes]
            mode_unique = True
        else:
            donnees = list(textes)
            mode_unique = False

        payload = {
            "model": self.modele_embedding,
            "input": donnees if not mode_unique else donnees[0],
        }
        reponse = self._requete_json("POST", "/api/embed", payload)
        embeddings = reponse.get("embeddings")
        if not isinstance(embeddings, list) or not embeddings:
            raise OllamaErreur(
                "Réponse Ollama /api/embed invalide : embeddings absent."
            )
        statistiques = StatistiquesTokens(_compteur(reponse, "prompt_eval_count"), 0)

        if mode_unique:
            vecteur = embeddings[0]
            if not isinstance(vecteur, list) or not vecteur:
                raise OllamaErreur("Réponse Ollama /api/embed invalide : vecteur vide.")
            return [float(valeur) for valeur in vecteur], statistiques

        resultat: list[list[float]] = []
        for vecteur in embeddings:
            if not isinstance(vecteur, list) or not vecteur:
                raise OllamaErreur(
                    "Réponse Ollama /api/embed invalide : un vecteur est vide."
                )
            resultat.append([float(valeur) for valeur in vecteur])
        return resultat, statistiques

    def chat(
        self,
        modele: str,
        messages: Sequence[dict[str, Any]],
        schema: Any | None = None,
        images: Sequence[bytes] | None = None,
    ) -> str:
        """Envoie un message à l'API de chat Ollama et renvoie le texte de la réponse.

        Les images (octets bruts) sont encodées en base64 et jointes au dernier
        message, comme l'attend Ollama. La validation du texte reste au lot
        appelant (D28).
        throw OllamaErreur si la requête échoue.
        throw ReponseVide si la réponse n'a pas de texte.
        """
        texte, _ = self.chat_avec_statistiques(modele, messages, schema, images)
        return texte

    def chat_avec_statistiques(
        self,
        modele: str,
        messages: Sequence[dict[str, Any]],
        schema: Any | None = None,
        images: Sequence[bytes] | None = None,
    ) -> tuple[str, StatistiquesTokens]:
        """Envoie un chat et retourne le texte avec les compteurs d'entrée/sortie."""
        messages = [dict(message) for message in messages]
        if images:
            messages[-1]["images"] = [
                base64.b64encode(image).decode("ascii") for image in images
            ]
        payload: dict[str, Any] = {
            "model": modele,
            "messages": messages,
            "stream": False,
            # Réflexion coupée : 5 à 8 fois plus lente sans meilleure réponse, et elle peut
            # épuiser le contexte avant d'écrire (docs/comparatif-modeles.md). Sans effet sur
            # un modèle qui ne réfléchit pas.
            "think": False,
        }
        if self.num_ctx is not None:
            payload["options"] = {"num_ctx": self.num_ctx}
        if schema is not None:
            if hasattr(schema, "model_json_schema"):
                payload["format"] = schema.model_json_schema()
            else:
                payload["format"] = schema
        reponse = self._requete_json("POST", "/api/chat", payload)
        message = reponse.get("message")
        texte = message.get("content") if isinstance(message, dict) else None
        if not isinstance(texte, str) or not texte.strip():
            raise ReponseVide(
                f"Réponse Ollama /api/chat invalide : texte absent "
                f"(done_reason={reponse.get('done_reason')})."
            )
        statistiques = StatistiquesTokens(
            _compteur(reponse, "prompt_eval_count"),
            _compteur(reponse, "eval_count"),
        )
        return texte, statistiques

    def est_joignable(self) -> bool:
        """Indique si l'endpoint Ollama répond avec un statut HTTP de succès."""
        try:
            reponse = self._client.get(
                f"{self.base_url}/api/tags", timeout=self.timeout_s
            )
            return reponse.is_success
        except httpx.HTTPError:
            return False


class AsyncClientOllama:
    """Client asynchrone pour l'indexation, avec concurrence réseau limitée."""

    def __init__(
        self,
        base_url: str,
        modele_embedding: str,
        timeout_s: float = 10,
        tentatives: int = 3,
        http_client: httpx.AsyncClient | None = None,
        num_ctx: int | None = None,
        max_concurrence: int = 2,
    ):
        if max_concurrence < 1:
            raise ValueError("max_concurrence doit être supérieur ou égal à 1.")
        self.base_url = base_url.rstrip("/")
        self.modele_embedding = modele_embedding
        self.timeout_s = float(timeout_s)
        self.tentatives = max(1, int(tentatives))
        self.num_ctx = num_ctx
        self._client = http_client or httpx.AsyncClient()
        self._limiteur = asyncio.Semaphore(max_concurrence)

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, exc_type, exc_value, traceback) -> bool:
        await self._client.aclose()
        return False

    async def _requete_json(
        self, methode: str, chemin: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        dernier_erreur: Exception | None = None
        for essai in range(1, self.tentatives + 1):
            try:
                async with self._limiteur:
                    reponse = await self._client.request(
                        methode,
                        f"{self.base_url}{chemin}",
                        json=payload,
                        timeout=self.timeout_s,
                    )
                reponse.raise_for_status()
                return reponse.json()
            except (httpx.HTTPError, ValueError, json.JSONDecodeError) as erreur:
                dernier_erreur = erreur
                if essai == self.tentatives:
                    break
        raise OllamaErreur(
            f"Échec de la requête Ollama {methode} {chemin} après {self.tentatives} tentative(s)."
        ) from dernier_erreur

    async def embed(self, textes: str | Sequence[str]) -> list[float] | list[list[float]]:
        vecteur, _ = await self.embed_avec_statistiques(textes)
        return vecteur

    async def embed_avec_statistiques(
        self, textes: str | Sequence[str]
    ) -> tuple[list[float] | list[list[float]], StatistiquesTokens]:
        if isinstance(textes, str):
            donnees = [textes]
            mode_unique = True
        else:
            donnees = list(textes)
            mode_unique = False

        payload = {
            "model": self.modele_embedding,
            "input": donnees if not mode_unique else donnees[0],
        }
        reponse = await self._requete_json("POST", "/api/embed", payload)
        embeddings = reponse.get("embeddings")
        if not isinstance(embeddings, list) or not embeddings:
            raise OllamaErreur(
                "Réponse Ollama /api/embed invalide : embeddings absent."
            )
        statistiques = StatistiquesTokens(_compteur(reponse, "prompt_eval_count"), 0)

        if mode_unique:
            vecteur = embeddings[0]
            if not isinstance(vecteur, list) or not vecteur:
                raise OllamaErreur("Réponse Ollama /api/embed invalide : vecteur vide.")
            return [float(valeur) for valeur in vecteur], statistiques

        resultat: list[list[float]] = []
        for vecteur in embeddings:
            if not isinstance(vecteur, list) or not vecteur:
                raise OllamaErreur(
                    "Réponse Ollama /api/embed invalide : un vecteur est vide."
                )
            resultat.append([float(valeur) for valeur in vecteur])
        return resultat, statistiques

    async def chat(
        self,
        modele: str,
        messages: Sequence[dict[str, Any]],
        schema: Any | None = None,
        images: Sequence[bytes] | None = None,
    ) -> str:
        texte, _ = await self.chat_avec_statistiques(modele, messages, schema, images)
        return texte

    async def chat_avec_statistiques(
        self,
        modele: str,
        messages: Sequence[dict[str, Any]],
        schema: Any | None = None,
        images: Sequence[bytes] | None = None,
    ) -> tuple[str, StatistiquesTokens]:
        messages = [dict(message) for message in messages]
        if images:
            messages[-1]["images"] = [
                base64.b64encode(image).decode("ascii") for image in images
            ]
        payload: dict[str, Any] = {
            "model": modele,
            "messages": messages,
            "stream": False,
        }
        if self.num_ctx is not None:
            payload["options"] = {"num_ctx": self.num_ctx}
        if schema is not None:
            if hasattr(schema, "model_json_schema"):
                payload["format"] = schema.model_json_schema()
            else:
                payload["format"] = schema
        reponse = await self._requete_json("POST", "/api/chat", payload)
        message = reponse.get("message")
        texte = message.get("content") if isinstance(message, dict) else None
        if not isinstance(texte, str) or not texte.strip():
            raise ReponseVide(
                f"Réponse Ollama /api/chat invalide : texte absent "
                f"(done_reason={reponse.get('done_reason')})."
            )
        statistiques = StatistiquesTokens(
            _compteur(reponse, "prompt_eval_count"),
            _compteur(reponse, "eval_count"),
        )
        return texte, statistiques

    async def est_joignable(self) -> bool:
        try:
            async with self._limiteur:
                reponse = await self._client.get(
                    f"{self.base_url}/api/tags", timeout=self.timeout_s
                )
            return reponse.is_success
        except httpx.HTTPError:
            return False
