"""
@author: AR

Tests pour orchestrateur : commande Blender, manifeste, cache et passage de 2 à 4 vues.
Blender est remplacé par un faux qui écrit des PNG vides.
"""

import subprocess
import zipfile
from pathlib import Path

import pytest

from contrats import charger_manifeste
from rendu.orchestrateur import (
    NOM_MANIFESTE,
    ErreurRendu,
    calculer_sha256,
    chemin_relatif,
    construire_commande,
    lire_couleurs_artificielles,
    lire_moteur,
    lister_modeles,
    rendre_modele,
)
from rendu.vues import VUES_DIAGONALES_2, VUES_DIAGONALES_4


class FauxBlender:
    """Remplace subprocess.run : écrit les PNG demandés comme le ferait script_blender.py."""

    def __init__(
        self, code_retour: int = 0, oublier: str | None = None, couleurs: str = "non"
    ):
        self.appels: list[list[str]] = []
        self.code_retour = code_retour
        self.oublier = oublier  # nom d'une vue à ne pas écrire
        self.couleurs = couleurs  # valeur de RENDU_COULEURS_ARTIFICIELLES

    def __call__(self, commande, **_options):
        self.appels.append(commande)
        arguments = commande[commande.index("--") + 1:]
        dossier = Path(arguments[1])
        vues = arguments[arguments.index("--vues") + 1].split(",")
        vignette = int(arguments[arguments.index("--vignette") + 1])

        if self.code_retour == 0:
            dossier.mkdir(parents=True, exist_ok=True)
            for nom in vues:
                if nom != self.oublier:
                    (dossier / f"{nom}.png").write_bytes(b"png")
            if vignette:
                (dossier / "vignette.png").write_bytes(b"png")

        return subprocess.CompletedProcess(
            commande,
            self.code_retour,
            stdout=(
                "...\nRENDU_MOTEUR=blender-5.2.0\n"
                f"RENDU_COULEURS_ARTIFICIELLES={self.couleurs}\n"
            ),
            stderr="boom",
        )

    def vues_demandees(self, appel: int) -> list[str]:
        commande = self.appels[appel]
        return commande[commande.index("--vues") + 1].split(",")


@pytest.fixture
def modele(tmp_path) -> Path:
    chemin = tmp_path / "donnees" / "modeles" / "cube.obj"
    chemin.parent.mkdir(parents=True)
    chemin.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    return chemin


def _rendre(modele, nb_vues, blender, racine):
    return rendre_modele(
        modele,
        nb_vues,
        racine=racine,
        dossier_rendus=Path("donnees/rendus"),
        blender_bin="blender",
        resolution=512,
        resolution_vignette=256,
        executer=blender,
    )


# fonctions utilitaires

def test_calculer_sha256(tmp_path):
    fichier = tmp_path / "a.obj"
    fichier.write_bytes(b"abc")
    assert calculer_sha256(fichier) == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_chemin_relatif_en_posix(tmp_path):
    assert chemin_relatif(tmp_path / "donnees" / "x.png", tmp_path) == "donnees/x.png"


def test_chemin_relatif_hors_du_depot(tmp_path):
    with pytest.raises(ValueError, match="dans le dépôt"):
        chemin_relatif(tmp_path.parent / "ailleurs.obj", tmp_path)


def test_construire_commande():
    commande = construire_commande(
        "C:/Blender/blender.exe", Path("m.obj"), Path("sortie"), list(VUES_DIAGONALES_2), 512, 256
    )

    assert commande[0] == "C:/Blender/blender.exe"
    assert "--background" in commande
    assert commande[commande.index("--python-exit-code") + 1] == "1"
    assert commande[commande.index("--python") + 1].endswith("script_blender.py")
    apres = commande[commande.index("--") + 1:]
    assert apres == [
        "m.obj", "sortie",
        "--vues", "avant_droite_haut,arriere_gauche_haut",
        "--resolution", "512",
        "--vignette", "256",
    ]


def test_lire_moteur():
    assert lire_moteur("Blender 5.2\nRENDU_MOTEUR=blender-5.2.0\nfin") == "blender-5.2.0"


def test_lire_moteur_absent():
    with pytest.raises(ErreurRendu, match="RENDU_MOTEUR"):
        lire_moteur("Blender quit")


@pytest.mark.parametrize(("valeur", "attendu"), [("oui", True), ("non", False)])
def test_lire_couleurs_artificielles(valeur, attendu):
    sortie = f"RENDU_MOTEUR=blender-5.2.0\nRENDU_COULEURS_ARTIFICIELLES={valeur}\n"
    assert lire_couleurs_artificielles(sortie) is attendu


def test_lire_couleurs_artificielles_absent():
    with pytest.raises(ErreurRendu, match="RENDU_COULEURS_ARTIFICIELLES"):
        lire_couleurs_artificielles("RENDU_MOTEUR=blender-5.2.0")


def test_lire_couleurs_artificielles_valeur_inattendue():
    with pytest.raises(ErreurRendu, match="inattendu"):
        lire_couleurs_artificielles("RENDU_COULEURS_ARTIFICIELLES=peut-etre")


# rendre_modele

def test_rendu_deux_vues_ecrit_un_manifeste_valide(tmp_path, modele):
    blender = FauxBlender()

    manifeste = _rendre(modele, 2, blender, tmp_path)

    assert blender.vues_demandees(0) == [vue.nom for vue in VUES_DIAGONALES_2]
    assert manifeste.nombre_vues == 2
    assert manifeste.moteur == "blender-5.2.0"
    assert manifeste.fichier_source == "donnees/modeles/cube.obj"
    assert manifeste.id_modele == manifeste.sha256[:16]
    assert manifeste.vues[0].chemin == f"donnees/rendus/{manifeste.id_modele}/avant_droite_haut.png"
    assert manifeste.vignette == f"donnees/rendus/{manifeste.id_modele}/vignette.png"

    sur_disque = charger_manifeste(tmp_path / "donnees" / "rendus" / manifeste.id_modele / NOM_MANIFESTE)
    assert sur_disque == manifeste


def test_modele_texture_garde_ses_couleurs(tmp_path, modele):
    manifeste = _rendre(modele, 2, FauxBlender(couleurs="non"), tmp_path)

    assert manifeste.couleurs_artificielles is False


def test_modele_sans_texture_a_des_couleurs_artificielles(tmp_path, modele):
    manifeste = _rendre(modele, 2, FauxBlender(couleurs="oui"), tmp_path)

    assert manifeste.couleurs_artificielles is True
    sur_disque = charger_manifeste(
        tmp_path / "donnees" / "rendus" / manifeste.id_modele / NOM_MANIFESTE
    )
    assert sur_disque.couleurs_artificielles is True


def test_manifeste_refait_sans_blender_garde_les_couleurs_artificielles(tmp_path, modele):
    # 2 -> 4 vues : le manifeste est réécrit, l'origine des couleurs ne doit pas se perdre
    _rendre(modele, 2, FauxBlender(couleurs="oui"), tmp_path)
    quatre = _rendre(modele, 4, FauxBlender(couleurs="oui"), tmp_path)

    assert quatre.couleurs_artificielles is True


def test_rendu_par_defaut_en_deux_vues(tmp_path, modele):
    blender = FauxBlender()

    manifeste = rendre_modele(
        modele, racine=tmp_path, dossier_rendus=Path("r"), blender_bin="b",
        resolution=64, resolution_vignette=32, executer=blender,
    )

    assert manifeste.nombre_vues == 2


def test_deuxieme_appel_ne_relance_pas_blender(tmp_path, modele):
    blender = FauxBlender()

    premier = _rendre(modele, 2, blender, tmp_path)
    second = _rendre(modele, 2, blender, tmp_path)

    assert len(blender.appels) == 1
    assert second == premier


def test_passage_a_quatre_vues_ne_rend_que_les_vues_manquantes(tmp_path, modele):
    blender = FauxBlender()

    _rendre(modele, 2, blender, tmp_path)
    manifeste = _rendre(modele, 4, blender, tmp_path)

    assert blender.vues_demandees(1) == ["arriere_droite_haut", "avant_gauche_bas"]
    # la vignette existe déjà : elle n'est pas refaite
    assert blender.appels[1][blender.appels[1].index("--vignette") + 1] == "0"
    assert [vue.nom for vue in manifeste.vues] == [vue.nom for vue in VUES_DIAGONALES_4]
    assert manifeste.nombre_vues == 4


def test_demander_deux_vues_apres_quatre_reutilise_le_manifeste(tmp_path, modele):
    blender = FauxBlender()

    _rendre(modele, 4, blender, tmp_path)
    manifeste = _rendre(modele, 2, blender, tmp_path)

    assert len(blender.appels) == 1
    assert manifeste.nombre_vues == 4


def test_manifeste_invalide_est_refait(tmp_path, modele):
    blender = FauxBlender()
    manifeste = _rendre(modele, 2, blender, tmp_path)
    chemin = tmp_path / "donnees" / "rendus" / manifeste.id_modele / NOM_MANIFESTE
    chemin.write_text("{pas du json", encoding="utf-8")

    refait = _rendre(modele, 2, blender, tmp_path)

    # les PNG existent : Blender n'est pas relancé, mais le manifeste est réécrit
    assert len(blender.appels) == 1
    assert charger_manifeste(chemin) == refait


def test_echec_de_blender(tmp_path, modele):
    with pytest.raises(ErreurRendu, match="boom"):
        _rendre(modele, 2, FauxBlender(code_retour=1), tmp_path)


def test_image_non_produite(tmp_path, modele):
    with pytest.raises(ErreurRendu, match="arriere_gauche_haut"):
        _rendre(modele, 2, FauxBlender(oublier="arriere_gauche_haut"), tmp_path)


def test_aucun_manifeste_si_le_rendu_echoue(tmp_path, modele):
    with pytest.raises(ErreurRendu):
        _rendre(modele, 2, FauxBlender(oublier="avant_droite_haut"), tmp_path)

    assert not list(tmp_path.rglob(NOM_MANIFESTE))


def test_nombre_de_vues_non_supporte(tmp_path, modele):
    with pytest.raises(ValueError, match="non supporté"):
        _rendre(modele, 6, FauxBlender(), tmp_path)


def test_modele_hors_du_depot(tmp_path):
    hors = tmp_path / "hors.obj"
    hors.write_text("v 0 0 0\n")

    with pytest.raises(ValueError, match="dans le dépôt"):
        _rendre(hors, 2, FauxBlender(), tmp_path / "depot")


# liste des modèles à rendre (archives zip)

def _creer_zip(chemin: Path, fichiers: dict[str, str]) -> Path:
    with zipfile.ZipFile(chemin, "w") as archive:
        for nom, contenu in fichiers.items():
            archive.writestr(nom, contenu)
    return chemin


def test_lister_modeles_fichier_seul(modele):
    assert lister_modeles(modele) == [modele]


def test_lister_modeles_depuis_une_archive(tmp_path):
    archive = _creer_zip(tmp_path / "chaise.zip", {"source/chaise.fbx": "x", "textures/bois.png": "x"})

    assert lister_modeles(archive) == [tmp_path / "chaise" / "source" / "chaise.fbx"]


def test_lister_modeles_dossier_dezippe_ses_archives(tmp_path):
    _creer_zip(tmp_path / "chaise.zip", {"chaise.obj": "x"})
    (tmp_path / "table.glb").write_text("x")

    assert lister_modeles(tmp_path) == [tmp_path / "chaise" / "chaise.obj", tmp_path / "table.glb"]


def test_lister_modeles_archive_illisible(tmp_path):
    faux = tmp_path / "faux.zip"
    faux.write_text("pas un zip")

    with pytest.raises(ValueError):
        lister_modeles(faux)
