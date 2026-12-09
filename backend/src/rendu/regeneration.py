"""
@author: AR

Parcours « 2 vues, puis 4 si besoin » :

1. on rend le modèle avec 2 vues diagonales et on génère une description ;
2. on demande à l'utilisateur si la description lui convient ;
3. sinon, on lui propose de régénérer la description avec 4 vues : seules les
   2 vues manquantes sont rendues, puis la description est refaite.

La génération de la description (Lot B) et la façon de poser la question
(terminal, interface web...) sont injectées : ce module ne dépend que du rendu.
"""

from typing import Callable, NamedTuple, TypeVar

from contrats import ManifesteRendu

Description = TypeVar("Description")

QUESTION_SATISFACTION = "La description vous convient-elle ?"
QUESTION_REGENERATION = "Voulez-vous essayer de régénérer la description avec 4 images ?"

REPONSES_OUI = frozenset({"o", "oui", "y", "yes"})
REPONSES_NON = frozenset({"n", "non", "no"})


class ResultatDescription(NamedTuple):
    manifeste: ManifesteRendu
    description: object
    nb_vues: int
    satisfait: bool | None  # None : description à 4 vues, l'avis n'est pas redemandé


def demander_oui_non(
    question: str,
    lire: Callable[[str], str] = input,
    afficher: Callable[[str], None] = print,
) -> bool:
    """Pose une question fermée et repose-la tant que la réponse n'est pas o/n."""
    while True:
        reponse = lire(f"{question} [o/n] ").strip().lower()
        if reponse in REPONSES_OUI:
            return True
        if reponse in REPONSES_NON:
            return False
        afficher("Répondez par 'o' (oui) ou 'n' (non).")


def decrire_avec_regeneration(
    rendre: Callable[[int], ManifesteRendu],
    decrire: Callable[[ManifesteRendu], Description],
    demander: Callable[[str], bool] = demander_oui_non,
    afficher: Callable[[Description], None] = print,
) -> ResultatDescription:
    """Rend 2 vues et décrit ; si la description ne convient pas, propose 4 vues.

    rendre(nb_vues)   rend le modèle (ex : partial(rendre_modele, chemin, racine=...))
    decrire(manifeste) génère la description à partir des vues du manifeste (Lot B)
    demander(question) retourne la réponse oui/non de l'utilisateur
    afficher(description) montre la description à l'utilisateur avant de lui demander son avis
    """
    manifeste = rendre(2)
    description = decrire(manifeste)
    afficher(description)

    if demander(QUESTION_SATISFACTION):
        return ResultatDescription(manifeste, description, 2, True)

    if not demander(QUESTION_REGENERATION):
        return ResultatDescription(manifeste, description, 2, False)

    manifeste = rendre(4)
    description = decrire(manifeste)
    afficher(description)
    return ResultatDescription(manifeste, description, 4, None)
