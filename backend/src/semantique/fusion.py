"""
@author: WV

Fusion des descriptions de toutes les vues par le LLM (Lot B)

Même règle que decrire_vue() (D28) : le client Ollama s'occupe du réseau et de
ses propres tentatives. Ici, on vérifie seulement que la réponse respecte
SortieFusionLlm, et on redemande au LLM si ce n'est pas le cas ou si elle est vide
"""

import json
from collections.abc import Callable, Sequence
from pathlib import Path

from pydantic import ValidationError

from config import Config, obtenir_config
from contrats import journaliser
from ollama.client import (
    AsyncClientOllama,
    ClientOllama,
    ReponseVide,
    StatistiquesTokens,
)
from semantique.modeles import SortieFusionLlm, SortieVueVlm
from semantique.vue import motif_refus

_PROMPTS = Path(__file__).parent / "prompts"
PROMPT_FUSION = (_PROMPTS / "fusion.md").read_text(encoding="utf-8")
PROMPT_FUSION_COULEURS_ARTIFICIELLES = (
    _PROMPTS / "fusion_couleurs_artificielles.md"
).read_text(encoding="utf-8")


class FusionImpossible(Exception):
    """Le LLM n'a donné aucune réponse valide après toutes les tentatives."""


def fusionner_descriptions(
    descriptions: Sequence[SortieVueVlm],
    client: ClientOllama,
    *,
    id_modele: str | None = None,
    couleurs_artificielles: bool = False,
    config: Config | None = None,
    on_usage: Callable[[StatistiquesTokens], None] | None = None,
) -> SortieFusionLlm:
    """Demande au LLM de fusionner les descriptions des vues et renvoie sa réponse validée.

    Si couleurs_artificielles, le LLM est prévenu que le modèle n'a pas de
    couleur d'origine.

    throw ValueError si la liste est vide (aucun appel au LLM).
    throw FusionImpossible si aucune réponse n'est valide, après avoir écrit
    l'échec dans le journal.
    """
    if not descriptions:
        raise ValueError("Aucune description de vue à fusionner.")

    config = config or obtenir_config()
    vues = [description.model_dump() for description in descriptions]
    prompt = PROMPT_FUSION + (
        PROMPT_FUSION_COULEURS_ARTIFICIELLES if couleurs_artificielles else ""
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": json.dumps(vues, ensure_ascii=False, indent=2)},
    ]

    for tentative in range(1, config.ollama_tentatives + 1):
        try:
            arguments = {"schema": SortieFusionLlm.model_json_schema()}
            chat_avec_statistiques = getattr(client, "chat_avec_statistiques", None)
            if on_usage is not None and callable(chat_avec_statistiques):
                texte, statistiques = chat_avec_statistiques(
                    config.modele_llm, messages, **arguments
                )
                on_usage(statistiques)
            else:
                texte = client.chat(config.modele_llm, messages, **arguments)
                if on_usage is not None:
                    on_usage(StatistiquesTokens(None, None))
            return SortieFusionLlm.model_validate_json(texte)
        except (ValidationError, ReponseVide) as erreur:
            # Réponse vide ou hors format : on redemande
            journaliser(
                config.chemin_journal,
                "B",
                "sortie_llm_invalide_relance",
                f"fusion de {len(descriptions)} vues : réponse refusée, "
                f"{motif_refus(erreur)} (tentative {tentative})",
                niveau="avertissement",
                id_modele=id_modele,
            )

    journaliser(
        config.chemin_journal,
        "B",
        "fusion_abandonnee",
        f"fusion de {len(descriptions)} vues : aucune réponse valide "
        f"après {config.ollama_tentatives} tentatives",
        niveau="erreur",
        id_modele=id_modele,
    )
    raise FusionImpossible(f"{len(descriptions)} vues")


async def fusionner_descriptions_async(
    descriptions: Sequence[SortieVueVlm],
    client: AsyncClientOllama,
    *,
    id_modele: str | None = None,
    config: Config | None = None,
    on_usage: Callable[[StatistiquesTokens], None] | None = None,
) -> SortieFusionLlm:
    """Fusionne les descriptions via une requête Ollama non bloquante."""
    if not descriptions:
        raise ValueError("Aucune description de vue à fusionner.")

    config = config or obtenir_config()
    vues = [description.model_dump() for description in descriptions]
    messages = [
        {"role": "system", "content": PROMPT_FUSION},
        {"role": "user", "content": json.dumps(vues, ensure_ascii=False, indent=2)},
    ]

    for tentative in range(1, config.ollama_tentatives + 1):
        try:
            texte, statistiques = await client.chat_avec_statistiques(
                config.modele_llm,
                messages,
                schema=SortieFusionLlm.model_json_schema(),
            )
            if on_usage is not None:
                on_usage(statistiques)
            return SortieFusionLlm.model_validate_json(texte)
        except (ValidationError, ReponseVide) as erreur:
            journaliser(
                config.chemin_journal,
                "B",
                "sortie_llm_invalide_relance",
                f"fusion de {len(descriptions)} vues : réponse refusée, "
                f"{motif_refus(erreur)} (tentative {tentative})",
                niveau="avertissement",
                id_modele=id_modele,
            )

    journaliser(
        config.chemin_journal,
        "B",
        "fusion_abandonnee",
        f"fusion de {len(descriptions)} vues : aucune réponse valide "
        f"après {config.ollama_tentatives} tentatives",
        niveau="erreur",
        id_modele=id_modele,
    )
    raise FusionImpossible(f"{len(descriptions)} vues")
