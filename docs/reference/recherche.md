# Recherche (Lot C)

## Routes exposées

Le frontend utilise principalement ces routes, préfixées par `/api` :

| Méthode | Route | Rôle |
|---|---|---|
| `GET` | `/recherche?q=...&k=12` | Recherche vectorielle et résultats classés par score. |
| `POST` | `/recherche` | Recherche JSON (`texte`, `top_k`, `seuil` facultatif et filtres); chaque résultat inclut `score` (similarité cosinus) et `extrait`, un extrait de la description globale indexée de 200 caractères maximum. |
| `GET` | `/models` | Liste les fiches disponibles; utilisée pour le catalogue. |
| `GET` | `/modeles/{id}` | Renvoie le détail d'une fiche, les descriptions par vue et les divergences. |
| `GET` | `/modeles/{id}/fichier` | Renvoie le fichier 3D si disponible. |
| `GET` | `/modeles/{id}/telecharger` | Télécharge le ZIP d'origine, ou le fichier 3D importé seul. |
| `DELETE` | `/modeles/{id}` | Supprime la fiche et ses entrées associées. |
| `POST` | `/models/upload` | Sauvegarde un modèle `.obj`, `.gltf`, `.glb`, `.stl` ou `.fbx` (50 Mo maximum); ne le rend pas recherchable. |
| `POST` | `/models/uploads` | Importe plusieurs modèles/ressources ou des ZIP (50 Mo par fichier, 200 Mo par lot); chaque modèle trouvé est retourné séparément et reste en attente du pipeline A/B. |
| `GET` | `/imports` | Liste les importations persistées et leur état d'avancement. |
| `GET` | `/imports/{id}` | Renvoie les étapes et les modèles détectés pour une importation. |
| `GET` | `/modeles/{id}/images/{nom}` | Renvoie une image PNG rendue par Blender : `vignette` ou une vue de la fiche (`nom` d'une entrée de `par_vue`); tout autre nom donne 404. |
| `DELETE` | `/modeles/{id}` | Supprime la fiche et ses entrées associées. |
| `POST` | `/models/upload` | Sauvegarde un modèle `.obj`, `.gltf`, `.glb`, `.stl` ou `.fbx` (50 Mo maximum) sous son futur `id_modele`; l'indexeur le traite ensuite automatiquement. |
| `POST` | `/models/uploads` | Importe plusieurs modèles/ressources ou des ZIP (50 Mo par fichier hors ZIP, 200 Mo par lot ou par archive); chaque modèle trouvé est retourné séparément avec son futur `id_modele`, puis traité automatiquement par l'indexeur (Lots A et B). |
| `GET` | `/sante` | Indique l'état d'Ollama et les compteurs du catalogue et de ChromaDB. |
| `GET` | `/stats` | Renvoie les compteurs du catalogue et de la collection. |

La page détail `/modeles/:id` du frontend consomme `GET /api/modeles/{id}`. Elle affiche la fiche
sémantique et demande le fichier source séparément seulement si `fichier_3d_disponible` vaut
`true`. Le bouton de téléchargement utilise `/api/modeles/{id}/telecharger`. Les sources et les
archives d'import sont conservées sous le dossier des modèles, monté sur le volume Docker
persistant `backend-data`.
sémantique avec les images rendues de chaque vue, et demande le fichier source séparément
seulement si `fichier_3d_disponible` vaut `true`.

Le frontend n'envoie pas de `seuil` : il reçoit les 12 meilleurs résultats et masque ceux sous
`SEUIL_PERTINENCE` (0,30, dans `frontend/src/services/galleryApi.ts`), affichables par un bouton.
Il montre un niveau (« Très pertinent » dès 0,45, « Pertinent » dès 0,35, « Peut correspondre »,
« Peu pertinent » sous le seuil) plutôt que le score.

Pour lancer l'application, consultez [Installation & déploiement](../technique/deploiement.md).

## Routes de l'API

::: recherche.router

## Service de recherche

::: recherche.service_recherche

## Service d'indexation

::: recherche.service_indexation

## Chargeur de fiches

::: recherche.chargeur_fiches

## Service ChromaDB

::: recherche.service_chroma

## Dépôt vectoriel

::: recherche.depot_vectoriel

## Moteur de recherche

::: recherche.moteur_recherche
