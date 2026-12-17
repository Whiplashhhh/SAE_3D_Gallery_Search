"""
@author: AR

Tests de la règle « le modèle a-t-il déjà ses propres couleurs ? » (sans Blender).
"""

import pytest

from rendu.couleurs import a_une_couleur_propre, est_couleur_par_defaut


@pytest.mark.parametrize(
    "couleur",
    [
        (0.8, 0.8, 0.8, 1.0),  # gris de Blender et de beaucoup de .mtl
        (1.0, 1.0, 1.0, 1.0),  # blanc : baseColorFactor par défaut d'un glTF
        (0.64, 0.64, 0.64),  # ancien gris des .mtl exportés par Blender
        (0.5, 0.5, 0.5),  # gris des nœuds Mix
        (0.81, 0.8, 0.8),  # presque gris : dans la tolérance
    ],
)
def test_gris_clair_et_blanc_sont_des_couleurs_par_defaut(couleur):
    assert est_couleur_par_defaut(couleur)


@pytest.mark.parametrize(
    "couleur",
    [
        (1.0, 0.0, 0.0, 1.0),  # rouge
        (0.8, 0.7, 0.6),  # beige : pas un gris
        (0.0, 0.0, 0.0),  # noir : choisi par le modèle
        (0.2, 0.2, 0.2),  # gris sombre : choisi par le modèle
    ],
)
def test_vraie_couleur(couleur):
    assert not est_couleur_par_defaut(couleur)


def test_une_seule_vraie_couleur_suffit():
    assert a_une_couleur_propre([(0.8, 0.8, 0.8), (1.0, 1.0, 1.0), (0.0, 0.3, 1.0)])


def test_que_des_couleurs_par_defaut():
    assert not a_une_couleur_propre([(0.8, 0.8, 0.8, 1.0), (1.0, 1.0, 1.0, 1.0)])


def test_aucune_couleur():
    assert not a_une_couleur_propre([])
