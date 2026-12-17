"""
@author:  AR

Dézippe les archives de modèles 3D (zip imbriqués compris, sans les supprimer)
et liste les fichiers 3D exploitables pour le rendu.
"""

import os
import shutil
import stat
import zipfile
import zlib
from pathlib import Path, PurePosixPath
from typing import Final

EXTENSIONS_MODELES: Final[tuple[str, ...]] = (".glb", ".gltf", ".stl", ".obj", ".fbx")
"""Formats 3D que le script Blender sait importer : ils dépendent du code, pas de la machine."""

MAX_FICHIERS_ARCHIVE: Final[int] = 1000
TAILLE_MAX_DECOMPRESSEE: Final[int] = 500 * 1024 * 1024
PROFONDEUR_MAX_ARCHIVES: Final[int] = 5


class FileHandler:
    @staticmethod
    def extract_files(folder_path: str) -> list[str]:
        """Retourne les chemins complets des modèles 3D trouvés dans le dossier (récursif),
        triés : os.walk suit l'ordre du système de fichiers, qui change d'une machine à l'autre."""

        valid_files: list[str] = []

        for root, _, files in os.walk(folder_path):
            for file in files:
                if file.lower().endswith(EXTENSIONS_MODELES):
                    valid_files.append(os.path.join(root, file))

        return sorted(valid_files)

    @staticmethod
    def unzip_folder(
        zip_path: str,
        *,
        _profondeur: int = 0,
        _budget_decompression: list[int] | None = None,
        _archives_ignorees: list[str] | None = None,
    ) -> str | None:
        """Dézippe l'archive à côté d'elle, dans un dossier du même nom (sans .zip).
        Les chemins absolus, traversées de dossiers et liens symboliques sont refusés.
        Les zip imbriqués sont aussi dézippés jusqu'à une profondeur limitée."""

        if _profondeur >= PROFONDEUR_MAX_ARCHIVES or not zipfile.is_zipfile(zip_path):
            return None

        if _budget_decompression is None:
            _budget_decompression = [0]
        archives_ignorees = _archives_ignorees

        folder_destination = Path(os.path.splitext(zip_path)[0])
        parent = folder_destination.parent.resolve()
        if folder_destination.is_symlink():
            return None
        dossier_existe = folder_destination.exists()
        racine = parent / folder_destination.name
        if not racine.resolve().is_relative_to(parent):
            return None

        budget_reserve = False
        try:
            with zipfile.ZipFile(zip_path) as z:
                entrees = z.infolist()
                if len(entrees) > MAX_FICHIERS_ARCHIVE:
                    return None

                taille_totale = sum(entree.file_size for entree in entrees)
                if _budget_decompression[0] + taille_totale > TAILLE_MAX_DECOMPRESSEE:
                    return None

                chemins: list[tuple[zipfile.ZipInfo, Path]] = []
                deja_vus: set[str] = set()
                for entree in entrees:
                    nom_normalise = entree.filename.replace("\\", "/")
                    chemin = PurePosixPath(nom_normalise)
                    mode = (entree.external_attr >> 16) & 0o170000
                    if (
                        chemin.is_absolute()
                        or not chemin.parts
                        or any(part in {".", ".."} for part in chemin.parts)
                        or chemin.parts[0].endswith(":")
                        or stat.S_ISLNK(mode)
                    ):
                        return None

                    cle = "/".join(chemin.parts).casefold()
                    if cle in deja_vus:
                        return None
                    deja_vus.add(cle)

                    destination = racine.joinpath(*chemin.parts)
                    if not destination.resolve().is_relative_to(racine):
                        return None
                    if destination.is_symlink():
                        return None
                    chemins.append((entree, destination))

                _budget_decompression[0] += taille_totale
                budget_reserve = True
                folder_destination.mkdir(parents=True, exist_ok=True)
                for entree, destination in chemins:
                    parent = destination if entree.is_dir() else destination.parent
                    courant = racine
                    for partie in parent.relative_to(racine).parts:
                        courant = courant / partie
                        if courant.is_symlink():
                            raise ValueError(
                                "un dossier extrait est devenu un lien symbolique"
                            )
                        courant.mkdir(exist_ok=True)

                    if entree.is_dir():
                        continue
                    with z.open(entree) as source, destination.open("wb") as sortie:
                        shutil.copyfileobj(source, sortie)
        except (
            zipfile.BadZipFile,
            OSError,
            RuntimeError,
            ValueError,
            EOFError,
            zlib.error,
            NotImplementedError,
        ):
            if not dossier_existe:
                shutil.rmtree(folder_destination, ignore_errors=True)
            if budget_reserve:
                _budget_decompression[0] -= taille_totale
            return None

        for root, _, files in os.walk(folder_destination):
            for file in files:
                if file.lower().endswith(".zip"):
                    chemin_archive = os.path.join(root, file)
                    if (
                        FileHandler.unzip_folder(
                            chemin_archive,
                            _profondeur=_profondeur + 1,
                            _budget_decompression=_budget_decompression,
                            _archives_ignorees=archives_ignorees,
                        )
                        is None
                        and archives_ignorees is not None
                    ):
                        archives_ignorees.append(
                            os.path.relpath(chemin_archive, folder_destination).replace(
                                os.sep, "/"
                            )
                        )

        return str(folder_destination)

    @staticmethod
    def unzip_all(folder_path: str) -> list[str]:
        """Dézippe toutes les archives .zip présentes directement dans le dossier."""

        extracted: list[str] = []

        for file in sorted(os.listdir(folder_path)):
            if file.lower().endswith(".zip"):
                destination: str | None = FileHandler.unzip_folder(
                    os.path.join(folder_path, file)
                )
                if destination is not None:
                    extracted.append(destination)

        return extracted


if __name__ == "__main__":
    model_folder: str = os.path.join(
        os.path.dirname(__file__), "..", "..", "..", "model_3d"
    )

    for folder in FileHandler.unzip_all(model_folder):
        print(os.path.basename(folder), FileHandler.extract_files(folder))
