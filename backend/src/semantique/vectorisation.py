"""
@author: WV

Vectorisation semantique par Ollama pour le Lot B.
"""

from collections.abc import Callable
from typing import Protocol

from config import Config, obtenir_config
from ollama.client import AsyncClientOllama, StatistiquesTokens


class ClientEmbedding(Protocol):
    def embed(self, textes: str) -> list[float]: ...


class DimensionEmbeddingInvalide(Exception):
    """Le vecteur recu n'a pas la dimension attendue."""

    def __init__(self, recue: int, attendue: int):
        self.recue = recue
        self.attendue = attendue
        super().__init__(
            f"Dimension d'embedding recue: {recue}; dimension attendue: {attendue}"
        )


def vectoriser(
    texte: str,
    client: ClientEmbedding,
    *,
    config: Config | None = None,
    on_usage: Callable[[StatistiquesTokens], None] | None = None,
) -> list[float]:
    """Vectorise un texte avec Ollama et verifie sa dimension configuree."""
    if not texte or not texte.strip():
        raise ValueError("Le texte a vectoriser ne peut pas etre vide")

    config = config or obtenir_config()
    embed_avec_statistiques = getattr(client, "embed_avec_statistiques", None)
    if on_usage is not None and callable(embed_avec_statistiques):
        vecteur, statistiques = embed_avec_statistiques(texte)
        on_usage(statistiques)
    else:
        vecteur = client.embed(texte)
        if on_usage is not None:
            on_usage(StatistiquesTokens(None, None))
    if not isinstance(vecteur, list):
        raise DimensionEmbeddingInvalide(0, config.dimension_embedding)

    dimension_recue = len(vecteur)
    if dimension_recue != config.dimension_embedding:
        raise DimensionEmbeddingInvalide(
            dimension_recue,
            config.dimension_embedding,
        )

    return [float(valeur) for valeur in vecteur]


async def vectoriser_async(
    texte: str,
    client: AsyncClientOllama,
    *,
    config: Config | None = None,
    on_usage: Callable[[StatistiquesTokens], None] | None = None,
) -> list[float]:
    """Vectorise un texte via une requête Ollama non bloquante."""
    if not texte or not texte.strip():
        raise ValueError("Le texte a vectoriser ne peut pas etre vide")

    config = config or obtenir_config()
    vecteur, statistiques = await client.embed_avec_statistiques(texte)
    if on_usage is not None:
        on_usage(statistiques)
    if not isinstance(vecteur, list):
        raise DimensionEmbeddingInvalide(0, config.dimension_embedding)

    dimension_recue = len(vecteur)
    if dimension_recue != config.dimension_embedding:
        raise DimensionEmbeddingInvalide(
            dimension_recue,
            config.dimension_embedding,
        )

    return [float(valeur) for valeur in vecteur]
