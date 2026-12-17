"""
@author: AR

Tests de la règle « le modèle a-t-il déjà ses propres couleurs ? » (sans Blender).
"""

import pytest

from rendu.couleurs import a_un_mtl, a_une_couleur_propre, est_couleur_par_defaut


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


def test_obj_avec_son_mtl(tmp_path):
    (tmp_path / "chaise.mtl").write_text("newmtl bois\nKd 0.8 0.8 0.8\n")
    modele = tmp_path / "chaise.obj"
    modele.write_text("# exporté\nmtllib chaise.mtl\nv 0 0 0\n")
    assert a_un_mtl(modele)


def test_mtl_avec_espaces_et_sous_dossier(tmp_path):
    (tmp_path / "materiaux").mkdir()
    (tmp_path / "materiaux" / "ma chaise.mtl").write_text("newmtl bois\n")
    modele = tmp_path / "chaise.obj"
    modele.write_text("mtllib materiaux\\ma chaise.mtl\n")
    assert a_un_mtl(modele)


def test_plusieurs_mtl_dont_un_present(tmp_path):
    (tmp_path / "b.mtl").write_text("newmtl b\n")
    modele = tmp_path / "chaise.obj"
    modele.write_text("mtllib a.mtl b.mtl\n")
    assert a_un_mtl(modele)


def test_mtl_absent_du_dossier(tmp_path):
    modele = tmp_path / "chaise.obj"
    modele.write_text("mtllib chaise.mtl\nv 0 0 0\n")
    assert not a_un_mtl(modele)


def test_obj_sans_mtllib(tmp_path):
    (tmp_path / "chaise.mtl").write_text("newmtl bois\n")  # présent mais pas lié
    modele = tmp_path / "chaise.obj"
    modele.write_text("v 0 0 0\nf 1 1 1\n")
    assert not a_un_mtl(modele)


def test_autre_format_que_obj(tmp_path):
    modele = tmp_path / "chaise.fbx"
    modele.write_bytes(b"mtllib chaise.mtl\n")
    (tmp_path / "chaise.mtl").write_text("")
    assert not a_un_mtl(modele)
