"""
@author: AR

Test d'intégration : lance le vrai Blender sur un petit cube et vérifie les PNG.
Ignoré si Blender est introuvable (variable BLENDER_BIN ou 'blender' dans le PATH).
"""

import os
import shutil
from pathlib import Path

import pytest
from PIL import Image

from rendu.orchestrateur import rendre_modele

BLENDER = shutil.which(os.environ.get("BLENDER_BIN", "blender"))

pytestmark = pytest.mark.skipif(BLENDER is None, reason="Blender introuvable")

# Deux pièces séparées : un cube et un petit cube décalé, pour tester la séparation
CUBES_OBJ = """\
v -1 -1 -1
v 1 -1 -1
v 1 1 -1
v -1 1 -1
v -1 -1 1
v 1 -1 1
v 1 1 1
v -1 1 1
v 3 3 3
v 4 3 3
v 4 4 3
v 3 4 3
v 3 3 4
v 4 3 4
v 4 4 4
v 3 4 4
f 1 2 3 4
f 5 6 7 8
f 1 2 6 5
f 2 3 7 6
f 3 4 8 7
f 4 1 5 8
f 9 10 11 12
f 13 14 15 16
f 9 10 14 13
f 10 11 15 14
f 11 12 16 15
f 12 9 13 16
"""


def _taille_png(chemin: Path) -> tuple[int, int]:
    with Image.open(chemin) as image:
        assert image.format == "PNG"
        return image.size


def test_rendu_reel_deux_puis_quatre_vues(tmp_path):
    modele = tmp_path / "donnees" / "modeles" / "cubes.obj"
    modele.parent.mkdir(parents=True)
    modele.write_text(CUBES_OBJ)

    options = dict(
        racine=tmp_path,
        dossier_rendus=Path("donnees/rendus"),
        blender_bin=BLENDER,
        resolution=64,
        resolution_vignette=32,
    )

    deux = rendre_modele(modele, 2, **options)
    assert deux.moteur.startswith("blender-")
    assert deux.couleurs_artificielles is True  # .obj sans texture : palette
    for vue in deux.vues:
        assert _taille_png(tmp_path / vue.chemin) == (64, 64)
    assert _taille_png(tmp_path / deux.vignette) == (32, 32)

    quatre = rendre_modele(modele, 4, **options)
    assert quatre.nombre_vues == 4
    for vue in quatre.vues:
        assert _taille_png(tmp_path / vue.chemin) == (64, 64)


MTL = """\
newmtl matiere
Kd {r} {g} {b}
"""


@pytest.mark.parametrize(
    ("kd", "artificielles"),
    [
        ((1.0, 0.0, 0.0), False),  # une vraie couleur, sans texture : modèle gardé tel quel
        ((0.8, 0.8, 0.8), False),  # .mtl lié, même gris : on ne recolore pas
    ],
)
def test_rendu_reel_couleur_sans_texture(tmp_path, kd, artificielles):
    dossier = tmp_path / "donnees" / "modeles"
    dossier.mkdir(parents=True)
    (dossier / "cubes.mtl").write_text(MTL.format(r=kd[0], g=kd[1], b=kd[2]))
    modele = dossier / "cubes.obj"
    modele.write_text("mtllib cubes.mtl\nusemtl matiere\n" + CUBES_OBJ)

    manifeste = rendre_modele(
        modele,
        2,
        racine=tmp_path,
        dossier_rendus=Path("donnees/rendus"),
        blender_bin=BLENDER,
        resolution=64,
        resolution_vignette=0,
    )
    assert manifeste.couleurs_artificielles is artificielles
