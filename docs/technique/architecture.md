# Architecture

## Vue d'ensemble

`docker compose up` démarre toute l'application. Les trois lots tournent dans trois services qui
ne communiquent que par les fichiers de `donnees/`, monté depuis la machine hôte :

- **`indexeur`** (Lots A et B) — surveille `donnees/modeles/`. Blender (dans l'image) rend chaque
  nouveau modèle, puis le VLM et le LLM du serveur Ollama distant écrivent sa fiche.
- **`backend`** (Lot C) — API FastAPI. Elle indexe les fiches dans ChromaDB, vectorise les requêtes
  avec le modèle d'embedding du serveur Ollama et sert les fiches, les images rendues et les
  fichiers 3D.
- **`frontend`** — application Vue 3 et TypeScript servie par Nginx, qui transmet `/api` au
  backend.

Aucun Ollama n'est lancé en local : tous les modèles d'IA sont appelés sur le serveur distant
désigné par `OLLAMA_BASE_URL` dans `.env`.

```mermaid
flowchart TD
    B[Navigateur] -->|HTTP : 8080| N[Nginx / Vue 3]
    N -->|/api/*| API[backend : FastAPI]
    API -->|téléversement| M[(donnees/modeles)]
    M --> I[indexeur]
    I -->|Lot A : Blender| R[(donnees/rendus)]
    R -->|Lot B : VLM puis LLM| FI[(donnees/fiches)]
    FI -->|toutes les 10 s| API
    API --> C[(donnees/chroma)]
    I -->|/api/chat, /api/embed| O[Ollama distant]
    API -->|/api/embed| O
```

## Du modèle à la fiche (service `indexeur`)

`backend/scripts/surveiller_modeles.py` fait un passage toutes les 10 secondes :

1. Il liste les modèles de `donnees/modeles/` (`.obj`, `.gltf`, `.glb`, `.stl`, `.fbx`). Une archive
   `.zip` déposée à la racine est dézippée une fois, dans un dossier du même nom. Les chemins
   cachés (commençant par `.`) sont ignorés : l'API y prépare les imports en cours.
2. **Lot A** : Blender rend chaque modèle sans rendu dans `donnees/rendus/<id_modele>/` (vues,
   vignette et `manifeste_rendu.json`). Dans le conteneur, le rendu se fait avec Cycles sur CPU
   (`MOTEUR_RENDU=CYCLES`), EEVEE demandant une carte graphique.
3. **Lot B** : chaque manifeste sans fiche est décrit vue par vue par le VLM, les descriptions sont
   fusionnées par le LLM, puis vectorisées. La fiche est écrite d'un bloc dans `donnees/fiches/`.

`id_modele` est formé des 16 premiers caractères du SHA-256 du fichier du modèle : un même fichier
garde le même identifiant, et ce qui est déjà rendu ou décrit n'est pas refait. Un modèle en échec
est noté dans `donnees/journal/indexation.jsonl` et n'est plus retenté avant le redémarrage du
service, pour ne pas occuper le serveur Ollama partagé.

## Recherche (service `backend`)

1. Au démarrage puis toutes les 10 secondes, l'API ajoute à ChromaDB les fiches nouvelles et retire
   les vecteurs des fiches supprimées : une fiche devient cherchable sans redémarrage.
2. Le frontend envoie la requête à `POST /api/recherche`. Le backend la vectorise avec Ollama, puis
   ChromaDB renvoie les fiches les plus proches (similarité cosinus).
3. Le frontend affiche d'emblée les résultats d'au moins 30 % de similarité, avec un niveau de
   pertinence plutôt qu'un pourcentage ; les autres sont accessibles par un bouton.

## Page détail et aperçus

La page `/modeles/:id` appelle `GET /api/modeles/{id}`. Elle affiche :

- les **images rendues par Blender** (`GET /api/modeles/{id}/images/{nom}`) avec la description
  que le VLM en a faite. Elles existent pour tout modèle traité, quel que soit son format, textures
  comprises ; la vignette sert aussi d'image aux cartes de résultat ;
- un **aperçu 3D interactif** lorsque le fichier est lisible par le navigateur (OBJ, STL, glTF
  téléversés seuls), via `GET /api/modeles/{id}/fichier`. Un FBX ou un modèle importé dans une
  archive n'a que ses images rendues.

## Points d'entrée

- `docker-compose.yml` et `backend/Dockerfile` — services et images (`api`, `indexeur` avec Blender).
- `backend/scripts/surveiller_modeles.py` — boucle du service `indexeur` (Lots A puis B).
- `backend/src/rendu/` — rendu Blender (Lot A).
- `backend/src/semantique/pipeline.py` — description et vectorisation (Lot B).
- `backend/main.py` — assemblage de l'API, de ChromaDB et de la synchronisation des fiches.
- `backend/src/recherche/router.py` — routes HTTP du Lot C.
- `frontend/src/services/galleryApi.ts` — appels API et seuil de pertinence du frontend.
