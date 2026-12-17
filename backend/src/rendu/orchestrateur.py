"""
@author: AR

Orchestrateur du Lot A : lance Blender sur un modèle, vérifie les PNG produits
et écrit donnees/rendus/<id_modele>/manifeste_rendu.json.

Par défaut on rend 2 vues diagonales. Si on redemande le même modèle avec
4 vues, seules les 2 vues manquantes sont rendues (les autres sont réutilisées).

    python -m rendu.orchestrateur <modele | archive.zip | dossier> [--vues 2|4]
"""

import argparse
import hashlib
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from contrats import (
    VERSION_CONTRATS,
    ContratInvalide,
    ManifesteRendu,
    Vue,
    charger_manifeste,
    dossier_modeles_depuis_chemin,
    ecrire_json,
    mettre_a_jour_etape,
)
from rendu.FileHandler import FileHandler
from rendu.vues import VUES_DIAGONALES_2, VueCamera, vues_pour

SCRIPT_BLENDER: Path = Path(__file__).resolve().with_name("script_blender.py")
NOM_MANIFESTE = "manifeste_rendu.json"
NOM_VIGNETTE = "vignette.png"
PREFIXE_MOTEUR = "RENDU_MOTEUR="
PREFIXE_COULEURS = "RENDU_COULEURS_ARTIFICIELLES="
NB_VUES_PAR_DEFAUT = 2


class ErreurRendu(Exception):
    """Blender a échoué ou n'a pas produit toutes les images attendues."""


def calculer_sha256(chemin: Path) -> str:
    """Empreinte du fichier source."""
    empreinte = hashlib.sha256()
    with open(chemin, "rb") as fichier:
        for bloc in iter(lambda: fichier.read(1024 * 1024), b""):
            empreinte.update(bloc)
    return empreinte.hexdigest()


def chemin_relatif(chemin: Path, racine: Path) -> str:
    """Chemin POSIX relatif à la racine du dépôt, comme l'exigent les contrats."""
    try:
        return Path(chemin).resolve().relative_to(Path(racine).resolve()).as_posix()
    except ValueError as erreur:
        raise ValueError(
            f"{chemin} doit se trouver dans le dépôt ({racine})"
        ) from erreur


def construire_commande(
    blender_bin: str,
    chemin_modele: Path,
    dossier_sortie: Path,
    vues: list[VueCamera],
    resolution: int,
    resolution_vignette: int,
) -> list[str]:
    """Ligne de commande Blender (sans interface) pour rendre les vues demandées."""
    return [
        blender_bin,
        "--background",
        "--python-exit-code",
        "1",  # sinon Blender quitte avec 0 même si le script plante
        "--python",
        str(SCRIPT_BLENDER),
        "--",
        str(chemin_modele),
        str(dossier_sortie),
        "--vues",
        ",".join(vue.nom for vue in vues),
        "--resolution",
        str(resolution),
        "--vignette",
        str(resolution_vignette),
    ]


def _lire_ligne(sortie_blender: str, prefixe: str, quoi: str) -> str:
    """Valeur de la ligne <prefixe>... affichée par le script Blender."""
    for ligne in sortie_blender.splitlines():
        if ligne.startswith(prefixe):
            return ligne[len(prefixe) :].strip()
    raise ErreurRendu(
        f"le script Blender n'a pas indiqué {quoi} ({prefixe.rstrip('=')} absent)"
    )


def lire_moteur(sortie_blender: str) -> str:
    """Retrouve la ligne RENDU_MOTEUR=... affichée par le script Blender."""
    return _lire_ligne(sortie_blender, PREFIXE_MOTEUR, "sa version")


def lire_couleurs_artificielles(sortie_blender: str) -> bool:
    """Vrai si le script Blender a coloré les pièces avec sa palette
    (ligne RENDU_COULEURS_ARTIFICIELLES=oui|non)."""
    valeur = _lire_ligne(sortie_blender, PREFIXE_COULEURS, "l'origine des couleurs")
    if valeur not in ("oui", "non"):
        raise ErreurRendu(f"{PREFIXE_COULEURS} inattendu : {valeur!r}")
    return valeur == "oui"


def _charger_existant(chemin_manifeste: Path) -> ManifesteRendu | None:
    """Manifeste déjà écrit, ou None s'il est absent ou invalide (on refait le rendu)."""
    try:
        return charger_manifeste(chemin_manifeste)
    except (FileNotFoundError, ContratInvalide):
        return None


def rendre_modele(
    chemin_modele: Path,
    nb_vues: int = NB_VUES_PAR_DEFAUT,
    *,
    racine: Path,
    dossier_rendus: Path,
    blender_bin: str,
    resolution: int,
    resolution_vignette: int,
    executer: Callable[..., subprocess.CompletedProcess] = subprocess.run,
) -> ManifesteRendu:
    """Rend le modèle avec nb_vues vues (2 ou 4) et écrit son manifeste.

    Les PNG déjà présents ne sont pas recalculés : passer de 2 à 4 vues ne
    lance Blender que pour les 2 vues manquantes. Si le manifeste existant
    contient déjà toutes les vues demandées, il est retourné tel quel.
    """
    vues_voulues = list(vues_pour(nb_vues))
    racine = Path(racine)
    chemin_modele = Path(chemin_modele)

    sha256 = calculer_sha256(chemin_modele)
    id_modele = sha256[:16]
    dossier_sortie = racine / dossier_rendus / id_modele
    chemin_manifeste = dossier_sortie / NOM_MANIFESTE
    chemin_vignette = dossier_sortie / NOM_VIGNETTE

    existant = _charger_existant(chemin_manifeste)
    if existant is not None:
        noms_existants = {vue.nom for vue in existant.vues}
        if all(vue.nom in noms_existants for vue in vues_voulues):
            return existant

    manquantes = [
        vue for vue in vues_voulues if not (dossier_sortie / f"{vue.nom}.png").exists()
    ]
    vignette_manquante = not chemin_vignette.exists()
    if vignette_manquante and not manquantes:
        manquantes = [VUES_DIAGONALES_2[0]]  # le script exige au moins une vue

    moteur = existant.moteur if existant is not None else None
    couleurs_artificielles = (
        existant.couleurs_artificielles if existant is not None else False
    )
    if manquantes:
        commande = construire_commande(
            blender_bin,
            chemin_modele,
            dossier_sortie,
            manquantes,
            resolution,
            resolution_vignette if vignette_manquante else 0,
        )
        print(
            f"Rendu de {chemin_modele.name} : {', '.join(vue.nom for vue in manquantes)}"
        )
        resultat = executer(
            commande, capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
        if resultat.returncode != 0:
            raise ErreurRendu(
                f"Blender a échoué ({resultat.returncode}) sur {chemin_modele} :\n"
                f"{(resultat.stderr or resultat.stdout)[-2000:]}"
            )
        moteur = lire_moteur(resultat.stdout)
        couleurs_artificielles = lire_couleurs_artificielles(resultat.stdout)

    absents = [
        chemin
        for chemin in [dossier_sortie / f"{vue.nom}.png" for vue in vues_voulues]
        + [chemin_vignette]
        if not chemin.exists()
    ]
    if absents:
        raise ErreurRendu(
            f"images non produites : {', '.join(str(c) for c in absents)}"
        )

    manifeste = ManifesteRendu(
        version=VERSION_CONTRATS,
        id_modele=id_modele,
        fichier_source=chemin_relatif(chemin_modele, racine),
        sha256=sha256,
        date_rendu=datetime.now(UTC),
        moteur=moteur or "blender",
        resolution=(resolution, resolution),
        nombre_vues=len(vues_voulues),
        vues=[
            Vue(
                nom=vue.nom,
                chemin=chemin_relatif(dossier_sortie / f"{vue.nom}.png", racine),
                azimut=vue.azimut,
                elevation=vue.elevation,
            )
            for vue in vues_voulues
        ],
        vignette=chemin_relatif(chemin_vignette, racine),
        couleurs_artificielles=couleurs_artificielles,
    )
    ecrire_json(manifeste, chemin_manifeste)
    return manifeste


def rendre_modele_depuis_config(
    chemin_modele: Path, nb_vues: int = NB_VUES_PAR_DEFAUT
) -> ManifesteRendu:
    """rendre_modele() avec les paramètres du .env (BLENDER_BIN, RESOLUTION_*, DOSSIER_RENDUS)."""
    from config import RACINE, obtenir_config

    config = obtenir_config()
    models_dir = dossier_modeles_depuis_chemin(chemin_modele)
    id_modele = calculer_sha256(chemin_modele)[:16]
    if models_dir is not None:
        mettre_a_jour_etape(models_dir, id_modele, "lot-a", "en_cours")

    debut = time.perf_counter()
    try:
        manifeste = rendre_modele(
            chemin_modele,
            nb_vues,
            racine=RACINE,
            dossier_rendus=config.dossier_rendus,
            blender_bin=config.blender_bin,
            resolution=config.resolution_rendu,
            resolution_vignette=config.resolution_vignette,
        )
    except (ErreurRendu, ValueError, OSError):
        if models_dir is not None:
            mettre_a_jour_etape(
                models_dir,
                id_modele,
                "lot-a",
                "echec",
                duree_ms=round((time.perf_counter() - debut) * 1000),
            )
        raise

    if models_dir is not None:
        mettre_a_jour_etape(
            models_dir,
            id_modele,
            "lot-a",
            "terminee",
            duree_ms=round((time.perf_counter() - debut) * 1000),
        )
    return manifeste


def lister_modeles(cible: Path) -> list[Path]:
    """Modèles 3D à rendre pour la cible donnée :
    - une archive .zip : elle est dézippée à côté d'elle, puis on liste son contenu ;
    - un dossier : ses archives .zip sont dézippées, puis on liste tout le dossier ;
    - sinon : la cible elle-même (un fichier 3D)."""
    if cible.is_file() and cible.suffix.lower() == ".zip":
        destination = FileHandler.unzip_folder(str(cible))
        if destination is None:
            raise ValueError(f"archive illisible : {cible}")
        dossier = destination
    elif cible.is_dir():
        FileHandler.unzip_all(str(cible))
        dossier = str(cible)
    else:
        return [cible]

    return [Path(chemin) for chemin in sorted(FileHandler.extract_files(dossier))]


def main(argv: list[str] | None = None) -> int:
    parseur = argparse.ArgumentParser(prog="python -m rendu.orchestrateur")
    parseur.add_argument(
        "cible",
        type=Path,
        help="un fichier 3D, une archive .zip ou un dossier de modèles",
    )
    parseur.add_argument("--vues", type=int, choices=(2, 4), default=NB_VUES_PAR_DEFAUT)
    arguments = parseur.parse_args(argv)

    try:
        modeles = lister_modeles(arguments.cible)
    except ValueError as erreur:
        print(f"ECHEC {arguments.cible.name} : {erreur}", file=sys.stderr)
        return 1

    echecs = 0
    for modele in modeles:
        try:
            manifeste = rendre_modele_depuis_config(modele, arguments.vues)
            print(f"OK {modele.name} -> {manifeste.vignette.rsplit('/', 1)[0]}")
        except (ErreurRendu, ValueError, OSError) as erreur:
            echecs += 1
            print(f"ECHEC {modele.name} : {erreur}", file=sys.stderr)

    return 1 if echecs else 0


if __name__ == "__main__":
    sys.exit(main())
