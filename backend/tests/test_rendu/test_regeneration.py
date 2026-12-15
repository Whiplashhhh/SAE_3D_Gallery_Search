"""
@author: AR

Tests pour regeneration : 2 vues d'abord, 4 vues si la description ne convient pas.
"""

from rendu.regeneration import (
    QUESTION_REGENERATION,
    QUESTION_SATISFACTION,
    decrire_avec_regeneration,
    demander_oui_non,
)


class Scenario:
    """Simule le rendu, la description (Lot B) et les réponses de l'utilisateur."""

    def __init__(self, *reponses: bool):
        self.reponses = list(reponses)
        self.questions: list[str] = []
        self.rendus: list[int] = []
        self.affichees: list[str] = []

    def rendre(self, nb_vues):
        self.rendus.append(nb_vues)
        return f"manifeste_{nb_vues}"

    def decrire(self, manifeste):
        return f"description de {manifeste}"

    def demander(self, question):
        self.questions.append(question)
        return self.reponses.pop(0)

    def lancer(self):
        return decrire_avec_regeneration(
            self.rendre, self.decrire, self.demander, self.affichees.append
        )


# decrire_avec_regeneration

def test_description_acceptee_avec_deux_vues():
    scenario = Scenario(True)

    resultat = scenario.lancer()

    assert scenario.rendus == [2]
    assert scenario.questions == [QUESTION_SATISFACTION]
    assert resultat.nb_vues == 2
    assert resultat.satisfait is True
    assert resultat.description == "description de manifeste_2"


def test_refus_puis_regeneration_avec_quatre_vues():
    scenario = Scenario(False, True)

    resultat = scenario.lancer()

    assert scenario.rendus == [2, 4]
    assert scenario.questions == [QUESTION_SATISFACTION, QUESTION_REGENERATION]
    assert scenario.affichees == ["description de manifeste_2", "description de manifeste_4"]
    assert resultat.manifeste == "manifeste_4"
    assert resultat.nb_vues == 4
    assert resultat.satisfait is None


def test_refus_sans_regeneration_garde_la_description_a_deux_vues():
    scenario = Scenario(False, False)

    resultat = scenario.lancer()

    assert scenario.rendus == [2]
    assert resultat.nb_vues == 2
    assert resultat.satisfait is False
    assert resultat.description == "description de manifeste_2"


def test_la_description_est_affichee_avant_la_question():
    ordre = []
    decrire_avec_regeneration(
        rendre=lambda n: n,
        decrire=lambda m: m,
        demander=lambda q: ordre.append("question") or True,
        afficher=lambda d: ordre.append("affichage"),
    )
    assert ordre == ["affichage", "question"]


# demander_oui_non

def _entrees(*reponses):
    restantes = list(reponses)
    return lambda _invite: restantes.pop(0)


def test_demander_oui_non_reponses_acceptees():
    for reponse in ("o", "oui", "OUI", " y ", "yes"):
        assert demander_oui_non("?", _entrees(reponse)) is True
    for reponse in ("n", "non", "No"):
        assert demander_oui_non("?", _entrees(reponse)) is False


def test_demander_oui_non_repose_la_question_si_reponse_invalide():
    messages = []
    invites = []

    def lire(invite):
        invites.append(invite)
        return ["peut-etre", "", "o"][len(invites) - 1]

    assert demander_oui_non("Ça vous va ?", lire, messages.append) is True
    assert invites == ["Ça vous va ? [o/n] "] * 3
    assert len(messages) == 2
