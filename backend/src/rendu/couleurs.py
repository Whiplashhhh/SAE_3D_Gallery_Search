"""
@author: AR

Décide si un modèle sans texture a déjà ses propres couleurs.

Calcul pur, sans bpy : scene_blender.py lit les couleurs dans Blender et les
passe ici. Une seule vraie couleur suffit pour garder le modèle tel quel.
Un .obj accompagné de son .mtl est lui aussi gardé tel quel.
"""

from collections.abc import Iterable, Sequence
from pathlib import Path

TOLERANCE_GRIS = 0.02
"""Écart maximal entre rouge, vert et bleu pour qu'une couleur compte comme un gris."""

LUMINOSITE_MIN_DEFAUT = 0.5
"""Les importeurs donnent un gris clair ou du blanc (0,8 ou 1,0) quand le fichier n'a
pas de couleur. Un gris plus sombre, ou du noir, est gardé : c'est un choix du modèle."""


def est_couleur_par_defaut(couleur: Sequence[float]) -> bool:
    """Vrai pour un gris clair ou un blanc, que les importeurs mettent faute de couleur."""
    r, g, b = couleur[:3]
    gris = max(r, g, b) - min(r, g, b) <= TOLERANCE_GRIS
    return gris and min(r, g, b) >= LUMINOSITE_MIN_DEFAUT


def a_une_couleur_propre(couleurs: Iterable[Sequence[float]]) -> bool:
    """Vrai si au moins une couleur n'est pas une couleur par défaut d'importeur."""
    return any(not est_couleur_par_defaut(couleur) for couleur in couleurs)


def a_un_mtl(chemin_modele: str | Path) -> bool:
    """Vrai pour un .obj dont une ligne mtllib désigne un .mtl présent à côté de lui.

    Les couleurs viennent alors de l'auteur du modèle : on ne recolore pas, même
    si le .mtl ne donne que du gris.
    """
    chemin = Path(chemin_modele)
    if chemin.suffix.lower() != ".obj":
        return False
    with chemin.open(encoding="utf-8", errors="replace") as fichier:
        for ligne in fichier:
            morceaux = ligne.split(maxsplit=1)
            if len(morceaux) < 2 or morceaux[0] != "mtllib":
                continue
            # Un nom peut contenir des espaces, ou la ligne lister plusieurs .mtl
            reste = morceaux[1].strip().replace("\\", "/")
            if any((chemin.parent / nom).is_file() for nom in (reste, *reste.split())):
                return True
    return False
