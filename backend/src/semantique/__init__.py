"""
@author : WV

Lot B : description sémantique des modèles 3D

"""

from semantique.fusion import (
    FusionImpossible,
    fusionner_descriptions,
    fusionner_descriptions_async,
)
from semantique.modeles import SortieFusionLlm, SortieVueVlm
from semantique.pipeline import (
    BilanIndexation,
    indexer_modele,
    indexer_modele_async,
    indexer_rendus,
    indexer_rendus_async,
)
from semantique.vectorisation import (
    DimensionEmbeddingInvalide,
    vectoriser,
    vectoriser_async,
)
from semantique.vue import DescriptionImpossible, decrire_vue, decrire_vue_async

__all__ = [
    "BilanIndexation",
    "DescriptionImpossible",
    "DimensionEmbeddingInvalide",
    "FusionImpossible",
    "SortieFusionLlm",
    "SortieVueVlm",
    "decrire_vue",
    "decrire_vue_async",
    "fusionner_descriptions",
    "fusionner_descriptions_async",
    "indexer_modele",
    "indexer_modele_async",
    "indexer_rendus",
    "indexer_rendus_async",
    "vectoriser",
    "vectoriser_async",
]
