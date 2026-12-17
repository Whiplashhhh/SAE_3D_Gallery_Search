import asyncio
import hashlib
import json
import logging
import re
import shutil
import tempfile
import zipfile
from datetime import UTC, datetime
from pathlib import Path, PurePosixPath
from time import perf_counter
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse
from starlette.background import BackgroundTask

from contrats import (
    VERSION_CONTRATS,
    ContratInvalide,
    DureeMs,
    Embedding,
    FicheModele,
    charger_manifeste,
    ecrire_json,
)

from ..contrats import charger_sources_importees
from ..contrats.schemas.recherche import (
    DescriptionManuelleRequete,
    EtapeImportation,
    ExportModelesRequete,
    ImportationProgression,
    ImportationReponse,
    ModeleDetail,
    ModeleInfo,
    ModifierModeleRequete,
    RechercheReponse,
    RechercheRequete,
    StatsReponse,
)
from ..ollama.client import ClientOllama
from ..rendu.FileHandler import EXTENSIONS_MODELES, FileHandler
from .chargeur_fiches import ChargeurFiches
from .service_chroma import ServiceChroma
from .service_indexation import ServiceIndexation
from .service_recherche import ServiceRecherche
from .suivi_televersements import TeleversementPartage, lister_televersements_actifs

router = APIRouter(tags=["recherche"])
logger = logging.getLogger(__name__)
TAILLE_MAX_MODELE = 50 * 1024 * 1024
TAILLE_MAX_IMPORT = 200 * 1024 * 1024
"""Doit rester sous client_max_body_size de frontend/nginx.conf, sinon Nginx refuse avant l'API."""
FORMATS_MODELES_ACCEPTES = set(EXTENSIONS_MODELES)
FORMATS_ASSOCIES_ACCEPTES = {
    ".bin",
    ".mtl",
    ".png",
    ".jpg",
    ".jpeg",
    ".tga",
    ".tif",
    ".tiff",
    ".bmp",
    ".exr",
    ".webp",
}
FORMATS_IMPORT_ACCEPTES = (
    FORMATS_MODELES_ACCEPTES | FORMATS_ASSOCIES_ACCEPTES | {".zip"}
)


def _sources_importees(models_dir: Path) -> dict[str, dict[str, str | None]]:
    try:
        return charger_sources_importees(models_dir)
    except (OSError, ValueError):
        logger.exception("Impossible de charger les fichiers source des modèles.")
        raise HTTPException(
            status_code=500,
            detail="Impossible de charger les fichiers source des modèles.",
        ) from None


def get_chroma(request: Request) -> ServiceChroma:
    """Fournit le dépôt Chroma enregistré dans l'état de l'application FastAPI."""
    return request.app.state.chroma


def get_recherche(request: Request) -> ServiceRecherche:
    """Fournit le service de recherche de l'application à l'injection FastAPI."""
    return request.app.state.recherche


def get_models_dir(request: Request) -> Path:
    """Fournit le dossier où les fichiers 3D téléversés sont conservés."""
    return request.app.state.models_dir


def get_rendus_dir(request: Request) -> Path:
    """Fournit le dossier où le Lot A écrit les rendus (donnees/rendus/<id_modele>/)."""
    return request.app.state.rendus_dir


def get_project_root(request: Request) -> Path:
    """Fournit la racine à partir de laquelle les chemins des manifestes sont relatifs."""
    return request.app.state.project_root


def get_ollama(request: Request) -> ClientOllama:
    """Fournit le client Ollama utilisé par le contrôle de santé."""
    return request.app.state.ollama


def get_chargeur_fiches(request: Request) -> ChargeurFiches:
    """Fournit le chargeur de fiches partagé par les routes du catalogue."""
    return request.app.state.chargeur_fiches


def trouver_fichier_modele(
    identifiant: str,
    models_dir: Path,
    rendus_dir: Path,
    project_root: Path,
) -> Path | None:
    """Retourne le fichier source direct, importé ou référencé par un manifeste."""
    for extension in FORMATS_MODELES_ACCEPTES:
        fichier = models_dir / f"{identifiant}{extension}"
        if fichier.is_file():
            return fichier

    source = _sources_importees(models_dir).get(identifiant)
    if source is not None:
        return _chemin_persistant(models_dir, source["fichier_source"])

    chemin_manifeste = rendus_dir / identifiant / "manifeste_rendu.json"
    if not chemin_manifeste.is_file():
        return None
    try:
        manifeste = charger_manifeste(chemin_manifeste)
    except ContratInvalide as erreur:
        logger.exception("Manifeste de rendu invalide pour %s.", identifiant)
        raise HTTPException(
            status_code=500,
            detail=f"Le manifeste de rendu du modèle {identifiant} est invalide.",
        ) from erreur

    if manifeste.id_modele != identifiant:
        logger.error(
            "Le manifeste de rendu ne correspond pas au modèle %s.", identifiant
        )
        return None

    fichier = _chemin_persistant(project_root, manifeste.fichier_source)
    if (
        fichier is None
        or not fichier.is_relative_to(models_dir.resolve())
        or fichier.suffix.lower() not in FORMATS_MODELES_ACCEPTES
    ):
        return None
    return fichier


def trouver_ressource_modele(
    identifiant: str,
    nom: str,
    models_dir: Path,
    rendus_dir: Path,
    project_root: Path,
) -> Path | None:
    """Retrouve une texture ou un fichier associé dans le dossier du modèle."""
    source = trouver_fichier_modele(identifiant, models_dir, rendus_dir, project_root)
    if source is None:
        return None

    models_root = models_dir.resolve()
    relative = source.relative_to(models_root)
    if len(relative.parts) == 1:
        return None
    return trouver_ressource_associee(
        source,
        models_root / relative.parts[0],
        nom,
    )


def trouver_ressource_associee(
    source: Path,
    dossier_modele: Path,
    nom: str,
) -> Path | None:
    """Cherche un fichier associé au modèle sans sortir du dossier d'import."""
    if (
        not nom
        or "/" in nom
        or "\\" in nom
        or nom in {".", ".."}
        or Path(nom).suffix.lower() not in FORMATS_ASSOCIES_ACCEPTES
    ):
        return None

    dossier_modele = dossier_modele.resolve()
    source = source.resolve()
    if not source.is_relative_to(dossier_modele):
        return None

    dossier = source.parent
    while dossier.is_relative_to(dossier_modele):
        candidats = [
            chemin.resolve()
            for chemin in dossier.rglob("*")
            if chemin.is_file()
            and chemin.name.casefold() == nom.casefold()
            and chemin.suffix.lower() in FORMATS_ASSOCIES_ACCEPTES
        ]
        if len(candidats) == 1:
            return candidats[0]
        if len(candidats) > 1 or dossier == dossier_modele:
            return None
        dossier = dossier.parent
    return None


def _chemin_persistant(base_dir: Path, chemin_relatif: str | None) -> Path | None:
    if not chemin_relatif:
        return None
    chemin = PurePosixPath(chemin_relatif)
    if chemin.is_absolute() or any(part in {".", ".."} for part in chemin.parts):
        return None
    fichier = base_dir.joinpath(*chemin.parts).resolve()
    if not fichier.is_relative_to(base_dir.resolve()) or not fichier.is_file():
        return None
    return fichier


def _identifiant_fichier_modele(fichier: Path) -> str:
    empreinte = hashlib.sha256()
    with fichier.open("rb") as flux:
        for bloc in iter(lambda: flux.read(1024 * 1024), b""):
            empreinte.update(bloc)
    return empreinte.hexdigest()[:16]


def _sauvegarder_sources_importees(
    dossier_lot: Path,
    sources: dict[str, dict[str, str | None]],
) -> None:
    chemin = dossier_lot / ".sources.json"
    temporaire = dossier_lot / ".sources.json.tmp"
    try:
        temporaire.write_text(json.dumps(sources, indent=2), encoding="utf-8")
        temporaire.replace(chemin)
    except OSError:
        if temporaire.exists():
            temporaire.unlink()
        raise


def _chemin_upload(filename: str) -> PurePosixPath:
    """Valide et normalise le chemin relatif envoyé pour conserver les ressources associées."""
    nom_normalise = filename.replace("\\", "/")
    chemin = PurePosixPath(nom_normalise)
    if (
        not filename
        or "\x00" in filename
        or chemin.is_absolute()
        or not chemin.parts
        or any(part in {".", ".."} for part in chemin.parts)
        or chemin.parts[0].endswith(":")
    ):
        raise HTTPException(
            status_code=400, detail="Le chemin d’un fichier importé est invalide."
        )
    return chemin


def _repertoire_imports(models_dir: Path) -> Path:
    return models_dir / ".imports"


def _sauvegarder_importation(
    importation: ImportationProgression, models_dir: Path
) -> None:
    repertoire = _repertoire_imports(models_dir)
    repertoire.mkdir(parents=True, exist_ok=True)
    chemin = repertoire / f"{importation.id}.json"
    temporaire = repertoire / f"{importation.id}.json.tmp"
    try:
        temporaire.write_text(importation.model_dump_json(indent=2), encoding="utf-8")
        temporaire.replace(chemin)
    except OSError:
        if temporaire.exists():
            temporaire.unlink()
        raise


def _supprimer_source_importee(identifiant: str, models_dir: Path) -> None:
    """Retire un modèle importé des sources persistées et de son suivi d'import."""
    _sources_importees(models_dir)
    for chemin_sources in models_dir.glob("import-*/.sources.json"):
        sources = json.loads(chemin_sources.read_text(encoding="utf-8"))
        source = sources.pop(identifiant, None)
        if source is None:
            continue

        dossier_lot = chemin_sources.parent
        fichier_source = _chemin_persistant(models_dir, source["fichier_source"])
        if fichier_source is not None:
            fichier_source.unlink()

        archive_relative = source.get("fichier_archive")
        if archive_relative and not any(
            item.get("fichier_archive") == archive_relative for item in sources.values()
        ):
            archive = _chemin_persistant(models_dir, archive_relative)
            if archive is not None:
                archive.unlink()

        _sauvegarder_sources_importees(dossier_lot, sources)
        chemin_suivi = models_dir / ".imports" / f"{dossier_lot.name}.json"
        if sources:
            if chemin_suivi.is_file():
                importation = ImportationProgression.model_validate_json(
                    chemin_suivi.read_text(encoding="utf-8")
                )
                chemin_relatif = (
                    PurePosixPath(source["fichier_source"])
                    .relative_to(dossier_lot.name)
                    .as_posix()
                )
                importation.fichiers_modeles = [
                    fichier
                    for fichier in importation.fichiers_modeles
                    if fichier != chemin_relatif
                ]
                importation.nombre_modeles = len(sources)
                for etape in importation.etapes:
                    etape.modeles_termines = [
                        modele
                        for modele in etape.modeles_termines
                        if modele != identifiant
                    ]
                    etape.nombre_modeles_total = len(sources)
                    etape.nombre_modeles_termines = len(etape.modeles_termines)
                _sauvegarder_importation(importation, models_dir)
        else:
            shutil.rmtree(dossier_lot)
            chemin_suivi.unlink(missing_ok=True)

        if fichier_source is not None:
            dossier = fichier_source.parent
            while dossier != dossier_lot and dossier.is_dir():
                try:
                    dossier.rmdir()
                except OSError:
                    break
                dossier = dossier.parent


def _charger_importations(models_dir: Path) -> list[ImportationProgression]:
    repertoire = _repertoire_imports(models_dir)
    if not repertoire.exists():
        return []

    importations = []
    for chemin in repertoire.glob("import-*.json"):
        try:
            importation = ImportationProgression.model_validate_json(
                chemin.read_text(encoding="utf-8")
            )
        except (OSError, ValueError):
            logger.exception("Impossible de lire l'état d'importation %s", chemin)
            raise HTTPException(
                status_code=500,
                detail="Impossible de charger l'état des importations.",
            ) from None
        if importation.statut != "suppression_terminee":
            importations.append(importation)
    return sorted(
        importations, key=lambda importation: importation.date_creation, reverse=True
    )


def _charger_importation(models_dir: Path, identifiant: str) -> ImportationProgression:
    if not re.fullmatch(r"import-[0-9a-f]{32}", identifiant):
        raise HTTPException(status_code=404, detail="importation introuvable")
    chemin = _repertoire_imports(models_dir) / f"{identifiant}.json"
    if not chemin.is_file():
        raise HTTPException(status_code=404, detail="importation introuvable")
    try:
        return ImportationProgression.model_validate_json(
            chemin.read_text(encoding="utf-8")
        )
    except (OSError, ValueError):
        logger.exception("Impossible de lire l'état d'importation %s", chemin)
        raise HTTPException(
            status_code=500, detail="Impossible de charger l'état de l'importation."
        ) from None


def _source_du_modele_importe(
    models_dir: Path, identifiant_importation: str, identifiant_modele: str
) -> dict[str, str | None]:
    if not re.fullmatch(r"[0-9a-f]{16}", identifiant_modele):
        raise HTTPException(status_code=404, detail="modèle introuvable")
    _sources_importees(models_dir)
    chemin = models_dir / identifiant_importation / ".sources.json"
    try:
        sources = json.loads(chemin.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.exception("Impossible de charger les sources de l'import %s", chemin)
        raise HTTPException(
            status_code=500, detail="Impossible de charger les sources de l'import."
        ) from None
    source = sources.get(identifiant_modele) if isinstance(sources, dict) else None
    if not isinstance(source, dict):
        raise HTTPException(
            status_code=404, detail="modèle introuvable dans cet import"
        )
    return source


def _verifier_echec_recuperable(
    importation: ImportationProgression,
    identifiant_modele: str,
) -> None:
    etape_vlm = next(
        (etape for etape in importation.etapes if etape.id == "lot-b-vlm"), None
    )
    etape_llm = next(
        (etape for etape in importation.etapes if etape.id == "lot-b-llm"), None
    )
    erreur_vlm = (
        etape_vlm.codes_erreur.get(identifiant_modele)
        if etape_vlm is not None
        else None
    )
    erreur_llm = (
        etape_llm.codes_erreur.get(identifiant_modele)
        if etape_llm is not None
        else None
    )
    if (
        erreur_vlm not in {"description_vlm_impossible", "modele_non_identifiable"}
        and erreur_llm != "erreur_technique"
    ):
        raise HTTPException(
            status_code=409,
            detail="Ce modèle n'a pas d'échec VLM ou LLM récupérable.",
        )
    if identifiant_modele in importation.actions_en_cours:
        raise HTTPException(
            status_code=409,
            detail="Une action est déjà en cours pour ce modèle.",
        )


def _verifier_import_non_supprime(
    models_dir: Path,
    identifiant_importation: str,
) -> None:
    if (models_dir / ".actions" / f"{identifiant_importation}.delete").is_file():
        raise HTTPException(
            status_code=409, detail="Cette importation est en cours de suppression."
        )


def _terminer_modele_manuellement(
    importation: ImportationProgression,
    identifiant_modele: str,
    nombre_modeles: int,
) -> None:
    importation.actions_en_cours = [
        modele
        for modele in importation.actions_en_cours
        if modele != identifiant_modele
    ]
    for identifiant_etape in (
        "lot-b-vlm",
        "lot-b-llm",
        "lot-b-embedding",
        "lot-c",
    ):
        etape = next(
            (item for item in importation.etapes if item.id == identifiant_etape),
            None,
        )
        if etape is None:
            continue
        etape.codes_erreur.pop(identifiant_modele, None)
        if identifiant_modele not in etape.modeles_termines:
            etape.modeles_termines.append(identifiant_modele)
        etape.nombre_modeles_total = nombre_modeles
        etape.nombre_modeles_termines = len(etape.modeles_termines)
        etape.statut = (
            "echec"
            if etape.codes_erreur
            else "terminee"
            if etape.nombre_modeles_termines >= nombre_modeles
            else "en_cours"
        )

    traitement = [etape for etape in importation.etapes if etape.id != "import"]
    if importation.actions_en_cours or any(
        etape.statut == "en_cours" for etape in traitement
    ):
        importation.statut = "en_cours"
        importation.message = (
            "La fiche a été saisie manuellement; les autres traitements continuent."
        )
    elif any(etape.statut == "echec" for etape in traitement):
        importation.statut = "echec"
        importation.message = (
            "Un ou plusieurs modèles de cet import sont encore en échec."
        )
    elif all(etape.statut == "terminee" for etape in traitement):
        importation.statut = "terminee"
        importation.message = "Fiche saisie manuellement et ajoutée au catalogue."
    else:
        importation.statut = "en_attente_traitement"
        importation.message = "Fiche saisie manuellement; en attente des autres étapes."


def get_indexation(request: Request) -> ServiceIndexation:
    """Fournit le service qui maintient l'index vectoriel."""
    return request.app.state.indexation


@router.get(
    "/televersements/actifs",
    response_model=list[TeleversementPartage],
)
def televersements_actifs(
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Liste les transferts visibles par tous les clients de la galerie."""
    return lister_televersements_actifs(models_dir)


def fiche_info(fiche: FicheModele) -> ModeleInfo:
    """Convertit une fiche contractuelle en ressource de modèle pour l'API."""
    couleurs = "|".join(fiche.couleurs_dominantes)
    mots_cles = "|".join(fiche.mots_cles)
    return ModeleInfo(
        id=fiche.id_modele,
        nom=fiche.titre,
        metadonnees={
            "nom": fiche.titre,
            "titre": fiche.titre,
            "description": fiche.description,
            "categorie": fiche.categorie,
            "couleur": couleurs,
            "couleurs_dominantes": couleurs,
            "mots_cles": mots_cles,
        },
    )


def _nom_archive(nom: str) -> str:
    """Produit un nom de fichier sûr et portable pour l'archive exportée."""
    resultat = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", nom).strip(" .")[:100]
    if not resultat:
        resultat = "modele"
    if re.fullmatch(
        r"(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?", resultat, re.IGNORECASE
    ):
        resultat = f"_{resultat}"
    return resultat


def _supprimer_archive_temporaire(chemin: str) -> None:
    try:
        Path(chemin).unlink(missing_ok=True)
    except OSError:
        logger.exception("Impossible de supprimer l'archive temporaire %s.", chemin)


@router.post("/recherche", response_model=RechercheReponse)
def search(
    requete: RechercheRequete,
    service: Annotated[ServiceRecherche, Depends(get_recherche)],
):
    """Exécute une recherche sémantique à partir d'une requête JSON."""
    return service.rechercher(requete)


@router.get("/recherche", response_model=RechercheReponse)
def recherche_get(
    service: Annotated[ServiceRecherche, Depends(get_recherche)],
    q: Annotated[str, Query(min_length=1)],
    k: Annotated[int, Query(ge=1, le=100)] = 12,
):
    """Expose la recherche en GET avec ``q`` et ``k`` comme paramètres URL."""
    return service.rechercher(RechercheRequete(texte=q, top_k=k))


@router.post("/models/upload", response_model=ModeleInfo, status_code=201)
async def upload_model(
    fichier: Annotated[UploadFile, File(...)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Enregistre un fichier 3D autorisé dans le dossier surveillé par les Lots A et B.

    Refuse les extensions non prises en charge et les fichiers dépassant la
    limite configurée. Le fichier est nommé d'après son futur id_modele (16
    premiers caractères de son sha256, règle des contrats) : la fiche apparaît
    sous cet identifiant quelques minutes plus tard, et la page détail retrouve
    le fichier.
    """
    nom_original = Path(fichier.filename or "").name
    extension = Path(nom_original).suffix.lower()
    if not nom_original or extension not in FORMATS_MODELES_ACCEPTES:
        raise HTTPException(
            status_code=400,
            detail="Seuls les fichiers .obj, .gltf, .glb, .stl et .fbx sont acceptés.",
        )

    contenu = await fichier.read(TAILLE_MAX_MODELE + 1)
    if len(contenu) > TAILLE_MAX_MODELE:
        raise HTTPException(
            status_code=413, detail="Le fichier ne doit pas dépasser 50 Mo."
        )

    identifiant = hashlib.sha256(contenu).hexdigest()[:16]
    models_dir.mkdir(parents=True, exist_ok=True)
    # Écriture atomique : l'extension .tmp n'est pas un format 3D, la surveillance du
    # Lot A ne voit le fichier qu'une fois complet
    temporaire = models_dir / f".{identifiant}{extension}.tmp"
    temporaire.write_bytes(contenu)
    temporaire.replace(models_dir / f"{identifiant}{extension}")
    nom = (
        Path(nom_original).stem.replace("_", " ").replace("-", " ").strip()
        or identifiant
    )
    return ModeleInfo(
        id=identifiant,
        nom=nom,
        metadonnees={
            "nom": nom,
            "description": f"Modèle importé depuis {nom_original}",
            "categorie": "import",
            "couleur": "",
            "format_fichier": extension[1:],
            "nom_fichier_original": nom_original,
            "indexation": "rendu (Lot A) puis description (Lot B) en cours",
        },
    )


async def _publier_repertoire_import(source: Path, destination: Path) -> None:
    """Publie le lot complet, en réessayant si le volume verrouille brièvement le renommage."""
    for tentative in range(3):
        try:
            source.replace(destination)
            return
        except PermissionError as erreur:
            if tentative == 2:
                logger.exception(
                    "Accès refusé lors de la publication de l'import %s.",
                    destination.name,
                )
                raise HTTPException(
                    status_code=503,
                    detail=(
                        "Impossible de finaliser l’import : accès refusé au dossier "
                        "des modèles. Vérifiez ses permissions ou fermez le programme "
                        "qui pourrait le verrouiller, puis réessayez."
                    ),
                ) from erreur
            await asyncio.sleep(0.1 * (tentative + 1))
        except OSError as erreur:
            logger.exception(
                "Impossible de publier le dossier d'import %s.",
                destination.name,
            )
            raise HTTPException(
                status_code=500,
                detail="Impossible de finaliser l’import dans le dossier des modèles.",
            ) from erreur


@router.post("/models/uploads", response_model=ImportationReponse, status_code=201)
async def upload_models(
    fichiers: Annotated[list[UploadFile], File(...)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Enregistre un lot de modèles et ressources, ou les modèles d'archives ZIP."""
    if not fichiers:
        raise HTTPException(status_code=400, detail="Sélectionnez au moins un fichier.")

    debut_importation = perf_counter()
    models_dir.mkdir(parents=True, exist_ok=True)
    taille_lot = 0
    noms_vus: set[str] = set()
    budget_decompression = [0]
    archives: list[tuple[PurePosixPath, PurePosixPath]] = []
    fichiers_ignores = [
        f"{fichier.filename or 'Fichier sans nom'} : limite de 250 fichiers par import."
        for fichier in fichiers[250:]
    ]

    # Dossier temporaire caché : la surveillance des Lots A et B ignore les dossiers cachés,
    # elle ne voit le lot qu'une fois déplacé, complet, sous son nom définitif
    with tempfile.TemporaryDirectory(prefix=".import-", dir=models_dir) as temporaire:
        dossier_temporaire = Path(temporaire)
        contenu = dossier_temporaire / "contenu"
        contenu.mkdir()

        for fichier in fichiers[:250]:
            nom_fichier = fichier.filename or "Fichier sans nom"
            try:
                chemin_relatif = _chemin_upload(fichier.filename or "")
            except HTTPException as erreur:
                fichiers_ignores.append(f"{nom_fichier} : {erreur.detail}")
                continue

            extension = chemin_relatif.suffix.lower()
            if extension not in FORMATS_IMPORT_ACCEPTES:
                fichiers_ignores.append(
                    f"{nom_fichier} : format non pris en charge "
                    f"({extension or 'sans extension'})."
                )
                continue

            cle_nom = chemin_relatif.as_posix().casefold()
            if cle_nom in noms_vus:
                fichiers_ignores.append(
                    f"{nom_fichier} : ce chemin est sélectionné plusieurs fois."
                )
                continue
            noms_vus.add(cle_nom)

            # Une archive regroupe un modèle et ses ressources : seule la limite de l'import
            # entier s'y applique, celle d'un fichier isolé la rendrait inutilisable
            limite = TAILLE_MAX_IMPORT if extension == ".zip" else TAILLE_MAX_MODELE
            if fichier.size is not None and fichier.size > limite:
                fichiers_ignores.append(
                    f"{nom_fichier} : dépasse la limite de "
                    f"{limite // (1024 * 1024)} Mio."
                )
                continue
            donnees = await fichier.read(limite + 1)
            if len(donnees) > limite:
                fichiers_ignores.append(
                    f"{nom_fichier} : dépasse la limite de "
                    f"{limite // (1024 * 1024)} Mio."
                )
                continue
            taille_lot += len(donnees)
            if taille_lot > TAILLE_MAX_IMPORT:
                taille_lot -= len(donnees)
                fichiers_ignores.append(
                    f"{nom_fichier} : dépasse la limite de 200 Mio par lot."
                )
                continue

            destination = contenu.joinpath(*chemin_relatif.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(donnees)

            if extension == ".zip":
                archives_imbriquees_ignorees: list[str] = []
                budget_avant_archive = budget_decompression[0]
                dossier_extrait = FileHandler.unzip_folder(
                    str(destination),
                    _budget_decompression=budget_decompression,
                    _archives_ignorees=archives_imbriquees_ignorees,
                )
                if dossier_extrait is None:
                    destination.unlink(missing_ok=True)
                    taille_lot -= len(donnees)
                    fichiers_ignores.append(
                        f"{nom_fichier} : archive invalide, protégée ou trop volumineuse "
                        "après décompression."
                    )
                    continue
                if not FileHandler.extract_files(dossier_extrait):
                    destination.unlink(missing_ok=True)
                    shutil.rmtree(dossier_extrait, ignore_errors=True)
                    budget_decompression[0] = budget_avant_archive
                    taille_lot -= len(donnees)
                    fichiers_ignores.append(
                        f"{nom_fichier} : aucun modèle 3D pris en charge dans cette archive."
                    )
                    continue
                fichiers_ignores.extend(
                    f"{nom_fichier} → {chemin_archive} : archive imbriquée invalide "
                    "ou trop volumineuse ignorée."
                    for chemin_archive in archives_imbriquees_ignorees
                )
                archives.append((chemin_relatif.with_suffix(""), chemin_relatif))

        chemins_modeles = FileHandler.extract_files(str(contenu))
        if not chemins_modeles:
            detail = (
                "Aucun fichier sélectionné ne contient de modèle 3D pris en charge."
            )
            if fichiers_ignores:
                detail += " " + " ".join(fichiers_ignores[:5])
            raise HTTPException(
                status_code=400,
                detail=detail,
            )

        identifiant_lot = f"import-{uuid4().hex}"
        dossier_final = models_dir / identifiant_lot
        chemins_relatifs = [
            Path(chemin).relative_to(contenu).as_posix() for chemin in chemins_modeles
        ]
        date_creation = datetime.now(UTC)
        sources = {}
        modeles = []
        for chemin in chemins_relatifs:
            chemin_posix = PurePosixPath(chemin)
            fichier = contenu.joinpath(*chemin_posix.parts)
            identifiant = _identifiant_fichier_modele(fichier)
            archive_origine = max(
                (
                    archive
                    for archive in archives
                    if chemin_posix.is_relative_to(archive[0])
                ),
                key=lambda archive: len(archive[0].parts),
                default=None,
            )
            chemin_archive = (
                f"{identifiant_lot}/{archive_origine[1].as_posix()}"
                if archive_origine is not None
                else None
            )
            sources[identifiant] = {
                "date_creation": date_creation.isoformat(),
                "fichier_source": f"{identifiant_lot}/{chemin}",
                "fichier_archive": chemin_archive,
            }
            modeles.append(
                ModeleInfo(
                    id=identifiant,
                    nom=Path(chemin).stem.replace("_", " ").replace("-", " ").strip(),
                    metadonnees={
                        "nom": Path(chemin)
                        .stem.replace("_", " ")
                        .replace("-", " ")
                        .strip(),
                        "categorie": "import",
                        "format_fichier": Path(chemin).suffix[1:].lower(),
                        "fichier_source": chemin,
                        "lot_import": identifiant_lot,
                        "date_creation": date_creation.isoformat(),
                        "indexation": "en attente d'une fiche_modele.json produite par le Lot B",
                    },
                )
            )
        await _publier_repertoire_import(contenu, dossier_final)

    importation = ImportationProgression(
        id=identifiant_lot,
        date_creation=date_creation,
        statut="en_attente_traitement",
        nombre_modeles=len(modeles),
        fichiers_modeles=chemins_relatifs,
        fichiers_par_modele={
            identifiant: source["fichier_source"].removeprefix(f"{identifiant_lot}/")
            for identifiant, source in sources.items()
            if source["fichier_source"] is not None
        },
        etapes=[
            EtapeImportation(
                id="import",
                titre="Fichiers reçus et contrôlés",
                statut="terminee",
                duree_ms=round((perf_counter() - debut_importation) * 1000),
                nombre_modeles_termines=len(modeles),
                nombre_modeles_total=len(sources),
                modeles_termines=[modele.id for modele in modeles],
            ),
            EtapeImportation(
                id="lot-a", titre="Rendu multi-vues (Lot A)", statut="en_attente"
            ),
            EtapeImportation(
                id="lot-b-vlm",
                titre="Descriptions des vues (VLM)",
                statut="a_venir",
            ),
            EtapeImportation(
                id="lot-b-llm",
                titre="Synthèse des descriptions (LLM)",
                statut="a_venir",
            ),
            EtapeImportation(
                id="lot-b-embedding",
                titre="Vectorisation (embedding)",
                statut="a_venir",
            ),
            EtapeImportation(
                id="lot-c",
                titre="Ajout au catalogue de recherche (Lot C)",
                statut="a_venir",
            ),
        ],
        message="L’import est enregistré. Le rendu (Lot A) puis la description (Lot B) démarrent automatiquement.",
    )
    try:
        _sauvegarder_sources_importees(dossier_final, sources)
        _sauvegarder_importation(importation, models_dir)
    except OSError as erreur:
        logger.exception(
            "Impossible de sauvegarder l'état de l'import %s", identifiant_lot
        )
        try:
            shutil.rmtree(dossier_final)
        except OSError:
            logger.exception("Impossible d'annuler l'import %s", identifiant_lot)
        raise HTTPException(
            status_code=500,
            detail="Les fichiers ont été reçus, mais l’état de l’import n’a pas pu être sauvegardé.",
        ) from erreur

    return ImportationReponse(
        importation=importation,
        modeles=modeles,
        fichiers_ignores=fichiers_ignores,
    )


@router.get("/imports", response_model=list[ImportationProgression])
def lister_importations(models_dir: Annotated[Path, Depends(get_models_dir)]):
    """Liste les lots importés afin d'afficher leur état depuis toutes les pages."""
    return _charger_importations(models_dir)


@router.get("/imports/{identifiant}", response_model=ImportationProgression)
def obtenir_importation(
    identifiant: str,
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Retourne l'avancement d'un lot importé."""
    return _charger_importation(models_dir, identifiant)


@router.delete(
    "/imports/{identifiant}",
    response_model=ImportationProgression,
    status_code=202,
)
def supprimer_importation(
    identifiant: str,
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Demande l'annulation du lot puis sa suppression après le travail actif."""
    importation = _charger_importation(models_dir, identifiant)
    if importation.statut == "suppression_terminee":
        return importation

    actions_dir = models_dir / ".actions"
    action_file = actions_dir / f"{identifiant}.delete"
    if action_file.is_file():
        return importation

    chemin_sources = models_dir / identifiant / ".sources.json"
    try:
        sources = json.loads(chemin_sources.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.exception(
            "Impossible de charger les sources de l'import %s", identifiant
        )
        raise HTTPException(
            status_code=500, detail="Impossible de charger les modèles à supprimer."
        ) from None
    if not isinstance(sources, dict) or any(
        not isinstance(modele_id, str) or not re.fullmatch(r"[0-9a-f]{16}", modele_id)
        for modele_id in sources
    ):
        raise HTTPException(
            status_code=500, detail="La liste des modèles de cet import est invalide."
        )

    actions_dir.mkdir(parents=True, exist_ok=True)
    temporaire = actions_dir / f".{identifiant}.delete-{uuid4().hex}.tmp"
    ancien_statut = importation.statut
    ancien_message = importation.message
    importation.suppression_demandee = True
    importation.statut = "en_cours"
    importation.message = (
        "Suppression demandée. Le nettoyage commencera après l’opération active."
    )
    try:
        _sauvegarder_importation(importation, models_dir)
        if not action_file.exists():
            temporaire.write_text(
                json.dumps({"modeles": list(sources)}), encoding="utf-8"
            )
            temporaire.replace(action_file)
    except OSError as erreur:
        importation.suppression_demandee = False
        importation.statut = ancien_statut
        importation.message = ancien_message
        try:
            _sauvegarder_importation(importation, models_dir)
        except OSError:
            logger.exception(
                "Impossible de restaurer l'état de l'import %s après l'échec de suppression",
                identifiant,
            )
        temporaire.unlink(missing_ok=True)
        raise HTTPException(
            status_code=500, detail="Impossible de programmer la suppression."
        ) from erreur
    return importation


@router.get("/imports/{identifiant_importation}/modeles/{identifiant_modele}/fichier")
def obtenir_fichier_modele_importe(
    identifiant_importation: str,
    identifiant_modele: str,
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Sert le modèle importé pour sa prévisualisation avant la création de fiche."""
    _charger_importation(models_dir, identifiant_importation)
    _verifier_import_non_supprime(models_dir, identifiant_importation)
    source = _source_du_modele_importe(
        models_dir, identifiant_importation, identifiant_modele
    )
    fichier = _chemin_persistant(models_dir, source["fichier_source"])
    if fichier is None or fichier.suffix.lower() not in FORMATS_MODELES_ACCEPTES:
        raise HTTPException(status_code=404, detail="fichier 3D indisponible")
    return FileResponse(fichier, filename=fichier.name)


@router.get(
    "/imports/{identifiant_importation}/modeles/{identifiant_modele}/ressources/{nom}"
)
def obtenir_ressource_modele_importe(
    identifiant_importation: str,
    identifiant_modele: str,
    nom: str,
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Sert les textures associées au modèle pendant sa prévisualisation."""
    _charger_importation(models_dir, identifiant_importation)
    _verifier_import_non_supprime(models_dir, identifiant_importation)
    source = _source_du_modele_importe(
        models_dir, identifiant_importation, identifiant_modele
    )
    fichier_source = _chemin_persistant(models_dir, source["fichier_source"])
    if fichier_source is None:
        raise HTTPException(status_code=404, detail="fichier 3D indisponible")
    fichier = trouver_ressource_associee(
        fichier_source,
        models_dir / identifiant_importation,
        nom,
    )
    if fichier is None:
        raise HTTPException(status_code=404, detail="fichier associé indisponible")
    return FileResponse(fichier, filename=fichier.name)


@router.post(
    "/imports/{identifiant_importation}/modeles/{identifiant_modele}/analyse-approfondie",
    response_model=ImportationProgression,
    status_code=202,
)
def demander_analyse_approfondie(
    identifiant_importation: str,
    identifiant_modele: str,
    models_dir: Annotated[Path, Depends(get_models_dir)],
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
):
    """Met en file une nouvelle analyse avec quatre vues pour un échec VLM."""
    importation = _charger_importation(models_dir, identifiant_importation)
    _verifier_import_non_supprime(models_dir, identifiant_importation)
    _verifier_echec_recuperable(importation, identifiant_modele)
    source = _source_du_modele_importe(
        models_dir, identifiant_importation, identifiant_modele
    )
    if _chemin_persistant(models_dir, source["fichier_source"]) is None:
        raise HTTPException(status_code=404, detail="fichier 3D indisponible")
    if chargeur.obtenir(identifiant_modele) is not None:
        raise HTTPException(status_code=409, detail="Ce modèle est déjà indexé.")

    actions_dir = models_dir / ".actions"
    action_file = actions_dir / f"{identifiant_modele}.deep"
    actions_dir.mkdir(parents=True, exist_ok=True)
    if identifiant_modele in importation.analyses_approfondies_effectuees:
        raise HTTPException(
            status_code=409,
            detail="L’analyse avec quatre vues a déjà été tentée; saisissez la fiche manuellement.",
        )
    try:
        with action_file.open("x", encoding="utf-8") as fichier_action:
            fichier_action.write(identifiant_importation)
    except FileExistsError:
        raise HTTPException(
            status_code=409, detail="Cette analyse est déjà en attente."
        ) from None

    for etape in importation.etapes:
        if etape.id != "lot-b-vlm":
            etape.codes_erreur.pop(identifiant_modele, None)
        if identifiant_modele in etape.modeles_termines:
            etape.modeles_termines.remove(identifiant_modele)
        etape.nombre_modeles_termines = len(etape.modeles_termines)
        etape.nombre_modeles_total = importation.nombre_modeles
        if etape.id == "lot-a" or etape.id == "lot-b-vlm":
            etape.statut = "en_attente"
        elif etape.id in {"lot-b-llm", "lot-b-embedding", "lot-c"}:
            etape.statut = "a_venir"

    importation.actions_en_cours.append(identifiant_modele)
    importation.analyses_approfondies_effectuees.append(identifiant_modele)
    importation.statut = "en_cours"
    importation.message = "Analyse approfondie en attente du service d’indexation."
    try:
        _sauvegarder_importation(importation, models_dir)
    except OSError as erreur:
        action_file.unlink(missing_ok=True)
        logger.exception(
            "Impossible de sauvegarder la relance du modèle %s", identifiant_modele
        )
        raise HTTPException(
            status_code=500, detail="Impossible de programmer la nouvelle analyse."
        ) from erreur
    return importation


@router.post(
    "/imports/{identifiant_importation}/modeles/{identifiant_modele}/description-manuelle",
    response_model=ImportationProgression,
)
async def saisir_description_manuelle(
    identifiant_importation: str,
    identifiant_modele: str,
    donnees: DescriptionManuelleRequete,
    request: Request,
    models_dir: Annotated[Path, Depends(get_models_dir)],
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    indexation: Annotated[ServiceIndexation, Depends(get_indexation)],
):
    """Crée et indexe une fiche à partir des métadonnées fournies par l'utilisateur."""
    importation = _charger_importation(models_dir, identifiant_importation)
    _verifier_import_non_supprime(models_dir, identifiant_importation)
    _verifier_echec_recuperable(importation, identifiant_modele)
    source = _source_du_modele_importe(
        models_dir, identifiant_importation, identifiant_modele
    )
    if _chemin_persistant(models_dir, source["fichier_source"]) is None:
        raise HTTPException(status_code=404, detail="fichier 3D indisponible")
    if chargeur.obtenir(identifiant_modele) is not None:
        raise HTTPException(status_code=409, detail="Ce modèle est déjà indexé.")

    debut_embedding = perf_counter()
    vecteur = await asyncio.to_thread(
        request.app.state.embeddings.encoder, donnees.description
    )
    fiche = FicheModele(
        version=VERSION_CONTRATS,
        id_modele=identifiant_modele,
        titre=donnees.titre,
        description=donnees.description,
        categorie=donnees.categorie,
        mots_cles=donnees.mots_cles,
        couleurs_dominantes=[],
        etat=donnees.etat,
        par_vue=[],
        divergences_entre_vues=[],
        embedding=Embedding(
            modele=request.app.state.ollama.modele_embedding,
            dimension=len(vecteur),
            vecteur=vecteur,
        ),
        duree_ms=DureeMs(
            vlm=0,
            llm=0,
            embedding=round((perf_counter() - debut_embedding) * 1000),
        ),
        mode_description="manuelle",
    )

    indexation.indexer(fiche)
    ecrire_json(fiche, chargeur.dossier / f"{identifiant_modele}.json")
    sources = json.loads(
        (models_dir / identifiant_importation / ".sources.json").read_text(
            encoding="utf-8"
        )
    )
    _terminer_modele_manuellement(importation, identifiant_modele, len(sources))
    _sauvegarder_importation(importation, models_dir)
    return importation


@router.get("/models", response_model=list[ModeleInfo])
def list_models(
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Retourne les fiches disponibles sous la forme attendue par le frontend."""
    sources = _sources_importees(models_dir)
    modeles = []
    for fiche in chargeur.charger():
        modele = fiche_info(fiche)
        source = sources.get(fiche.id_modele)
        if source is not None and source["date_creation"] is not None:
            modele.metadonnees["date_creation"] = source["date_creation"]
        else:
            chemin_fiche = chargeur.dossier / f"{fiche.id_modele}.json"
            try:
                modele.metadonnees["date_creation"] = datetime.fromtimestamp(
                    chemin_fiche.stat().st_mtime,
                    UTC,
                ).isoformat()
            except OSError:
                logger.exception(
                    "Impossible de lire la date de la fiche %s", chemin_fiche
                )
                raise HTTPException(
                    status_code=500,
                    detail="Impossible de charger la date des modèles.",
                ) from None
        modeles.append(modele)
    return modeles


@router.post("/modeles/exporter")
def exporter_modeles(
    requete: ExportModelesRequete,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
    project_root: Annotated[Path, Depends(get_project_root)],
):
    """Prépare un ZIP des modèles du catalogue avec les noms et descriptions fournis."""
    fiches = {fiche.id_modele: fiche for fiche in chargeur.charger()}
    editions = {modele.id: modele for modele in requete.modeles}
    if len(editions) != len(requete.modeles):
        raise HTTPException(
            status_code=422,
            detail="Chaque modèle ne doit apparaître qu'une fois dans l'export.",
        )
    if set(editions) != set(fiches):
        raise HTTPException(
            status_code=422,
            detail="L'export doit contenir exactement tous les modèles du catalogue.",
        )

    modeles_a_exporter: list[tuple[str, str, Path]] = []
    indisponibles: list[str] = []
    for identifiant, edition in editions.items():
        fichier = trouver_fichier_modele(
            identifiant,
            models_dir,
            rendus_dir,
            project_root,
        )
        if fichier is None or not fichier.resolve().is_relative_to(
            models_dir.resolve()
        ):
            indisponibles.append(edition.nom)
        else:
            modeles_a_exporter.append((identifiant, edition.nom, fichier))
    if indisponibles:
        raise HTTPException(
            status_code=422,
            detail=(
                "Fichier 3D indisponible pour : "
                + ", ".join(indisponibles)
                + ". Aucun ZIP n'a été créé."
            ),
        )

    with tempfile.NamedTemporaryFile(
        prefix="modeles-renommes-",
        suffix=".zip",
        delete=False,
    ) as temporaire:
        chemin_archive = Path(temporaire.name)
    manifeste: list[dict[str, str]] = []
    try:
        with zipfile.ZipFile(
            chemin_archive,
            "w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=1,
        ) as archive:
            for identifiant, nom, source in modeles_a_exporter:
                edition = editions[identifiant]
                nom_sain = _nom_archive(nom)
                dossier_archive = f"{nom_sain}_{identifiant}"
                chemin_modele_archive = (
                    f"{dossier_archive}/{nom_sain}{source.suffix.lower()}"
                )
                archive.write(source, chemin_modele_archive)

                dossier_source = source.parent.resolve()
                for ressource in sorted(dossier_source.iterdir()):
                    if (
                        ressource.is_file()
                        and ressource != source
                        and ressource.suffix.lower() in FORMATS_ASSOCIES_ACCEPTES
                        and ressource.resolve().is_relative_to(dossier_source)
                    ):
                        archive.write(
                            ressource,
                            f"{dossier_archive}/{ressource.name}",
                        )

                manifeste.append(
                    {
                        "id": identifiant,
                        "nom": edition.nom,
                        "description": edition.description,
                        "fichier": chemin_modele_archive,
                    }
                )
            archive.writestr(
                "modeles.json",
                json.dumps({"modeles": manifeste}, ensure_ascii=False, indent=2),
            )
    except OSError as erreur:
        _supprimer_archive_temporaire(str(chemin_archive))
        logger.exception("Impossible de créer l'archive des modèles.")
        raise HTTPException(
            status_code=500,
            detail="Impossible de créer l'archive des modèles.",
        ) from erreur

    return FileResponse(
        chemin_archive,
        media_type="application/zip",
        filename="modeles-renommes.zip",
        background=BackgroundTask(_supprimer_archive_temporaire, str(chemin_archive)),
    )


@router.get("/models/{id}", response_model=ModeleInfo)
def get_model(
    id: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
):
    """Retourne les informations d'un modèle, ou une erreur HTTP 404."""
    fiche = chargeur.obtenir(id)
    if fiche is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")
    return fiche_info(fiche)


@router.get("/modeles/{id}", response_model=ModeleDetail)
def get_modele(
    id: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
    project_root: Annotated[Path, Depends(get_project_root)],
):
    """Alias français de la route de consultation d'un modèle."""
    fiche = chargeur.obtenir(id)
    if fiche is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    return ModeleDetail(
        **fiche_info(fiche).model_dump(),
        par_vue=[vue.model_dump() for vue in fiche.par_vue],
        divergences_entre_vues=fiche.divergences_entre_vues,
        fichier_3d_disponible=(
            trouver_fichier_modele(id, models_dir, rendus_dir, project_root) is not None
        ),
        mode_description=fiche.mode_description,
    )


@router.patch("/modeles/{id}", response_model=ModeleInfo)
async def modifier_modele(
    id: str,
    donnees: ModifierModeleRequete,
    request: Request,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    indexation: Annotated[ServiceIndexation, Depends(get_indexation)],
):
    """Met à jour le nom et la description d'une fiche puis sa recherche sémantique."""
    fiche = chargeur.obtenir(id)
    if fiche is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    vecteur = await asyncio.to_thread(
        request.app.state.embeddings.encoder,
        donnees.description,
    )
    fiche_modifiee = fiche.model_copy(
        update={
            "titre": donnees.nom,
            "description": donnees.description,
            "embedding": Embedding(
                modele=fiche.embedding.modele,
                dimension=len(vecteur),
                vecteur=vecteur,
            ),
        }
    )
    await asyncio.to_thread(indexation.indexer, fiche_modifiee)
    try:
        ecrire_json(fiche_modifiee, chargeur.dossier / f"{id}.json")
    except OSError as erreur:
        logger.exception("Impossible d'enregistrer la fiche modifiée %s.", id)
        raise HTTPException(
            status_code=500,
            detail="Impossible d'enregistrer les modifications du modèle.",
        ) from erreur
    return fiche_info(fiche_modifiee)


@router.get("/modeles/{id}/fichier")
def get_fichier_modele(
    id: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
    project_root: Annotated[Path, Depends(get_project_root)],
):
    """Retourne le fichier source d'un modèle lorsqu'il est disponible."""
    if chargeur.obtenir(id) is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    fichier = trouver_fichier_modele(id, models_dir, rendus_dir, project_root)
    if fichier is None:
        raise HTTPException(status_code=404, detail="fichier 3D indisponible")
    return FileResponse(fichier, filename=fichier.name)


@router.get("/modeles/{id}/ressources/{nom}")
def get_ressource_modele(
    id: str,
    nom: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
    project_root: Annotated[Path, Depends(get_project_root)],
):
    """Retourne une texture associée au fichier source dans le dossier de ce modèle."""
    if chargeur.obtenir(id) is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    fichier = trouver_ressource_modele(id, nom, models_dir, rendus_dir, project_root)
    if fichier is None:
        raise HTTPException(status_code=404, detail="fichier associé indisponible")
    return FileResponse(fichier, filename=fichier.name)


@router.get("/modeles/{id}/telecharger")
def telecharger_modele(
    id: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
    project_root: Annotated[Path, Depends(get_project_root)],
):
    """Télécharge l'archive d'origine, ou le fichier du modèle s'il a été importé seul."""
    if chargeur.obtenir(id) is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    source = _sources_importees(models_dir).get(id)
    if source is not None and source["fichier_archive"] is not None:
        archive = _chemin_persistant(models_dir, source["fichier_archive"])
        if archive is not None:
            return FileResponse(archive, filename=archive.name)

    fichier = trouver_fichier_modele(id, models_dir, rendus_dir, project_root)
    if fichier is None:
        raise HTTPException(status_code=404, detail="fichier 3D indisponible")
    return FileResponse(fichier, filename=fichier.name)


@router.get("/modeles/{id}/images/{nom}")
def get_image_modele(
    id: str,
    nom: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
):
    """Retourne une image rendue par le Lot A : la vignette ou l'une des vues de la fiche.

    C'est l'aperçu de tout modèle, quel que soit son format (FBX compris) et avec ses
    textures, que le navigateur ne sait pas toujours afficher lui-même. Seuls
    « vignette » et les noms de vues de la fiche sont acceptés : nom ne peut pas
    désigner un autre fichier.
    """
    fiche = chargeur.obtenir(id)
    if fiche is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")
    if nom != "vignette" and nom not in {vue.nom for vue in fiche.par_vue}:
        raise HTTPException(status_code=404, detail="image introuvable")

    image = rendus_dir / fiche.id_modele / f"{nom}.png"
    if not image.is_file():
        raise HTTPException(status_code=404, detail="image introuvable")
    return FileResponse(image, media_type="image/png")


@router.delete("/modeles/{id}", status_code=204)
def delete_modele(
    id: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    indexation: Annotated[ServiceIndexation, Depends(get_indexation)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
    rendus_dir: Annotated[Path, Depends(get_rendus_dir)],
):
    """Supprime un modèle de l'index, de ses fiches, sources et rendus."""
    if chargeur.obtenir(id) is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    _supprimer_source_importee(id, models_dir)
    for fichier in models_dir.glob(f"{id}.*"):
        fichier.unlink()
    dossier_rendus = rendus_dir / id
    if dossier_rendus.is_dir():
        shutil.rmtree(dossier_rendus)

    indexation.supprimer(id)
    if not chargeur.supprimer(id):
        raise HTTPException(status_code=500, detail="Impossible de supprimer la fiche.")


@router.get("/stats", response_model=StatsReponse)
def stats(
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    chroma: Annotated[ServiceChroma, Depends(get_chroma)],
):
    """Retourne les compteurs du catalogue et de la collection vectorielle."""
    return StatsReponse(
        nb_modeles_indexes=chargeur.compter(),
        taille_collection=chroma.compter(),
        ollama_actif=True,
    )


@router.get("/sante")
def sante(
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    chroma: Annotated[ServiceChroma, Depends(get_chroma)],
    ollama: Annotated[ClientOllama, Depends(get_ollama)],
):
    """Expose l'état de joignabilité Ollama et le nombre de fiches/vecteurs."""
    return {
        "ollama_joignable": ollama.est_joignable(),
        "fiches_indexees": chargeur.compter(),
        "vecteurs_indexes": chroma.compter(),
    }
