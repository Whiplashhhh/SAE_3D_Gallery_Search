import hashlib
import tempfile
from pathlib import Path, PurePosixPath
from typing import Annotated
from uuid import uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse

from contrats import FicheModele

from ..contrats.schemas.recherche import (
    ModeleDetail,
    ModeleInfo,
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

router = APIRouter(tags=["recherche"])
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
FORMATS_IMPORT_ACCEPTES = FORMATS_MODELES_ACCEPTES | FORMATS_ASSOCIES_ACCEPTES | {".zip"}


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


def get_ollama(request: Request) -> ClientOllama:
    """Fournit le client Ollama utilisé par le contrôle de santé."""
    return request.app.state.ollama


def get_chargeur_fiches(request: Request) -> ChargeurFiches:
    """Fournit le chargeur de fiches partagé par les routes du catalogue."""
    return request.app.state.chargeur_fiches


def trouver_fichier_modele(identifiant: str, models_dir: Path) -> Path | None:
    """Retourne le fichier source du modèle s'il est présent et dans un format pris en charge."""
    for extension in FORMATS_MODELES_ACCEPTES:
        fichier = models_dir / f"{identifiant}{extension}"
        if fichier.is_file():
            return fichier
    return None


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
        raise HTTPException(status_code=400, detail="Le chemin d’un fichier importé est invalide.")
    return chemin


def get_indexation(request: Request) -> ServiceIndexation:
    """Fournit le service qui maintient l'index vectoriel."""
    return request.app.state.indexation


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
        raise HTTPException(status_code=413, detail="Le fichier ne doit pas dépasser 50 Mo.")

    identifiant = hashlib.sha256(contenu).hexdigest()[:16]
    models_dir.mkdir(parents=True, exist_ok=True)
    # Écriture atomique : l'extension .tmp n'est pas un format 3D, la surveillance du
    # Lot A ne voit le fichier qu'une fois complet
    temporaire = models_dir / f".{identifiant}{extension}.tmp"
    temporaire.write_bytes(contenu)
    temporaire.replace(models_dir / f"{identifiant}{extension}")
    nom = Path(nom_original).stem.replace("_", " ").replace("-", " ").strip() or identifiant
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


@router.post("/models/uploads", response_model=list[ModeleInfo], status_code=201)
async def upload_models(
    fichiers: Annotated[list[UploadFile], File(...)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Enregistre un lot de modèles et ressources, ou les modèles d'archives ZIP."""
    if not fichiers:
        raise HTTPException(status_code=400, detail="Sélectionnez au moins un fichier.")
    if len(fichiers) > 250:
        raise HTTPException(status_code=413, detail="Un import ne peut pas contenir plus de 250 fichiers.")

    models_dir.mkdir(parents=True, exist_ok=True)
    taille_lot = 0
    noms_vus: set[str] = set()
    budget_decompression = [0]

    # Dossier temporaire caché : la surveillance des Lots A et B ignore les dossiers cachés,
    # elle ne voit le lot qu'une fois déplacé, complet, sous son nom définitif
    with tempfile.TemporaryDirectory(prefix=".import-", dir=models_dir) as temporaire:
        dossier_temporaire = Path(temporaire)
        contenu = dossier_temporaire / "contenu"
        contenu.mkdir()

        for fichier in fichiers:
            chemin_relatif = _chemin_upload(fichier.filename or "")
            extension = chemin_relatif.suffix.lower()
            if extension not in FORMATS_IMPORT_ACCEPTES:
                raise HTTPException(
                    status_code=400,
                    detail=f"Format non pris en charge : {extension or 'sans extension'}.",
                )

            cle_nom = chemin_relatif.as_posix().casefold()
            if cle_nom in noms_vus:
                raise HTTPException(
                    status_code=400,
                    detail=f"Le fichier « {chemin_relatif.name} » est sélectionné plusieurs fois.",
                )
            noms_vus.add(cle_nom)

            # Une archive regroupe un modèle et ses ressources : seule la limite de l'import
            # entier s'y applique, celle d'un fichier isolé la rendrait inutilisable
            limite = TAILLE_MAX_IMPORT if extension == ".zip" else TAILLE_MAX_MODELE
            donnees = await fichier.read(limite + 1)
            if len(donnees) > limite:
                raise HTTPException(
                    status_code=413,
                    detail=f"Le fichier « {chemin_relatif.name} » dépasse {limite // (1024 * 1024)} Mo.",
                )
            taille_lot += len(donnees)
            if taille_lot > TAILLE_MAX_IMPORT:
                raise HTTPException(status_code=413, detail="Un import ne peut pas dépasser 200 Mo.")

            destination = contenu.joinpath(*chemin_relatif.parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(donnees)

            if extension == ".zip":
                dossier_extrait = FileHandler.unzip_folder(
                    str(destination),
                    _budget_decompression=budget_decompression,
                )
                if dossier_extrait is None:
                    raise HTTPException(
                        status_code=400,
                        detail=f"L’archive « {chemin_relatif.name} » est invalide ou trop volumineuse.",
                    )
                if not FileHandler.extract_files(dossier_extrait):
                    raise HTTPException(
                        status_code=400,
                        detail=f"Aucun modèle 3D pris en charge dans « {chemin_relatif.name} ».",
                    )

        chemins_modeles = FileHandler.extract_files(str(contenu))
        if not chemins_modeles:
            raise HTTPException(
                status_code=400,
                detail="Le lot doit contenir au moins un modèle 3D pris en charge.",
            )

        identifiant_lot = f"import-{uuid4().hex}"
        dossier_final = models_dir / identifiant_lot
        chemins_relatifs = [
            Path(chemin).relative_to(contenu).as_posix() for chemin in chemins_modeles
        ]
        # Futur id_modele de chaque modèle (16 premiers caractères du sha256, règle des contrats)
        identifiants = [
            hashlib.sha256(Path(chemin).read_bytes()).hexdigest()[:16] for chemin in chemins_modeles
        ]
        contenu.replace(dossier_final)

    return [
        ModeleInfo(
            id=identifiant,
            nom=Path(chemin).stem.replace("_", " ").replace("-", " ").strip(),
            metadonnees={
                "nom": Path(chemin).stem.replace("_", " ").replace("-", " ").strip(),
                "categorie": "import",
                "format_fichier": Path(chemin).suffix[1:].lower(),
                "fichier_source": chemin,
                "lot_import": identifiant_lot,
                "indexation": "rendu (Lot A) puis description (Lot B) en cours",
            },
        )
        for identifiant, chemin in zip(identifiants, chemins_relatifs, strict=True)
    ]


@router.get("/models", response_model=list[ModeleInfo])
def list_models(chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)]):
    """Retourne les fiches disponibles sous la forme attendue par le frontend."""
    return [fiche_info(fiche) for fiche in chargeur.charger()]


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
):
    """Alias français de la route de consultation d'un modèle."""
    fiche = chargeur.obtenir(id)
    if fiche is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    return ModeleDetail(
        **fiche_info(fiche).model_dump(),
        par_vue=[vue.model_dump() for vue in fiche.par_vue],
        divergences_entre_vues=fiche.divergences_entre_vues,
        fichier_3d_disponible=trouver_fichier_modele(id, models_dir) is not None,
    )


@router.get("/modeles/{id}/fichier")
def get_fichier_modele(
    id: str,
    chargeur: Annotated[ChargeurFiches, Depends(get_chargeur_fiches)],
    models_dir: Annotated[Path, Depends(get_models_dir)],
):
    """Retourne le fichier source d'un modèle lorsqu'il est disponible."""
    if chargeur.obtenir(id) is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    fichier = trouver_fichier_modele(id, models_dir)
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
):
    """Supprime un modèle de l'index, de ses fiches puis des fichiers associés."""
    if chargeur.obtenir(id) is None:
        raise HTTPException(status_code=404, detail="modèle introuvable")

    indexation.supprimer(id)
    if not chargeur.supprimer(id):
        raise HTTPException(status_code=500, detail="Impossible de supprimer la fiche.")

    for fichier in models_dir.glob(f"{id}.*"):
        fichier.unlink()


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
