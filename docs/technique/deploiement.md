# Installation & déploiement

## Prérequis

- Docker avec le plugin Docker Compose : Docker Desktop sous Windows et macOS, Docker Engine sous
  Linux.
- Un fichier `.env` à la racine (copie de `.env.example`) avec `OLLAMA_BASE_URL` pointant vers un
  serveur Ollama distant joignable. Les modèles VLM, LLM et embedding configurés doivent y être
  disponibles; Compose ne démarre pas son propre serveur Ollama.
- Une connexion Internet pour récupérer les images Docker et Blender pendant la construction.
- Pour un lancement hors Docker avec le Lot A, Blender doit être installé et accessible via
  `BLENDER_BIN` (par défaut `blender`). L'image backend Docker l'installe automatiquement.
- Assez d'espace disque pour les images et les données persistantes. Le premier téléchargement peut
  prendre plusieurs minutes.

## Lancer l'application

Depuis la racine du dépôt :

```shell
docker compose up --build
```

Adresses locales :

| Service | Adresse |
|---|---|
| Galerie Vue | <http://localhost:8080> |
| Documentation OpenAPI | <http://localhost:8000/docs> |
| Santé API | <http://localhost:8080/api/sante> |

Ces ports se changent dans `.env` : `WEB_PORT` pour la galerie (8080 par défaut, obligatoire dans
`.env.example`) et `API_PORT` pour l'API (8000 par défaut). L'API n'est publiée que sur `127.0.0.1` :
depuis une autre machine, on passe par la galerie, qui la joint via Nginx (`/api`). Si vous changez
`WEB_PORT`, remplacez 8080 dans les adresses ci-dessus.

Compose démarre trois services. Les Lots A, B et C partagent les fichiers de `donnees/`; Ollama est
un service distant configuré par `OLLAMA_BASE_URL` :

1. **`indexeur`** (Lots A puis B, `backend/scripts/surveiller_modeles.py`) : toutes les 10 s, il
   cherche les nouveaux modèles de `donnees/modeles/`. Blender rend chacun dans
   `donnees/rendus/<id_modele>/`, puis le VLM et le LLM du serveur distant écrivent sa fiche dans
   `donnees/fiches/`. Ce qui est déjà rendu ou décrit est sauté. Compter quelques minutes par
   modèle.
2. **`backend`** (Lot C) : indexe les fiches dans ChromaDB (`donnees/chroma/`) au démarrage, puis
   toutes les 10 s : une nouvelle fiche devient cherchable sans redémarrage, une fiche supprimée
   disparaît des résultats.
3. **`frontend`** : la galerie, qui passe par Nginx pour joindre l'API.

Pour ajouter un modèle, le téléverser depuis la page « Ajouter » de la galerie ou le déposer dans
`donnees/modeles/` (une archive `.zip` y est dézippée une fois). Un import depuis la galerie est
suivi comme un lot et traité automatiquement. Le dépôt direct dans le dossier est également détecté
par l'indexeur.

Dans le conteneur, Blender rend avec Cycles sur CPU (`MOTEUR_RENDU=CYCLES`) : EEVEE demande une
carte graphique.

Un modèle en échec (rendu ou description) est noté dans `donnees/journal/indexation.jsonl` et n'est
plus retenté, pour ne pas occuper le serveur Ollama partagé. Pour le retenter, une fois la cause
corrigée : `docker compose restart indexeur`.

Pour démarrer en arrière-plan :

```shell
docker compose up --build -d
```

Suivre les journaux :

```shell
docker compose logs -f indexeur
docker compose logs -f backend
```

Arrêter les conteneurs :

```shell
docker compose down
```

Les modèles importés, rendus, fiches, index et journal sont écrits dans `donnees/` sur la machine
hôte, montée dans les conteneurs. `docker compose down` ne supprime pas ces données; elles restent
dans ce dossier. Compose utilise `HOST_UID:HOST_GID` (1000 par défaut) comme propriétaire des fichiers créés :
sous Linux, renseignez-les dans `.env` avec la sortie de `id -u` et `id -g`; sous Windows et macOS,
la valeur par défaut convient. Supprimer un dossier de `donnees/rendus/` ou `donnees/fiches/` force son recalcul.

### Fiches de démonstration

Les 5 fiches de `backend/seed/fiches/` (chaise, maison, voiture, arbre, épée) ne correspondent à
aucun vrai modèle : elles ne sont plus chargées au démarrage, pour ne pas se mêler aux résultats.
Pour tester la recherche sans attendre le traitement d'un modèle :

```shell
docker compose exec backend python -m scripts.preparer_donnees_demo
```

Elles apparaissent dans la recherche dans les 10 s. Pour les retirer, supprimer leurs fichiers de
`donnees/fiches/` (les identifiants sont dans `backend/seed/fiches/`).

## Vérifier l'état

```shell
# Linux / macOS
curl http://localhost:8080/api/sante

# Windows (PowerShell)
Invoke-RestMethod http://localhost:8080/api/sante
```

La réponse doit indiquer `ollama_joignable: true`, et `fiches_indexees` doit compter une fiche par
modèle de `donnees/modeles/` déjà traité.

## Suivi des importations

L'accueil liste les importations récentes. Ouvrez-en une pour consulter ses étapes; la page se
rafraîchit automatiquement tant que le traitement est en attente ou en cours. Les durées et tokens
sont cumulés pour les modèles du lot. Les compteurs de tokens proviennent des réponses Ollama; si
Ollama ne les fournit pas, ils sont signalés comme indisponibles. Le rendu Blender et l'indexation
Chroma n'utilisent pas de tokens IA.

Compose lance automatiquement le service `indexeur` pour les Lots A/B et l'API synchronise le Lot C.
Il n'est pas nécessaire de lancer manuellement les scripts de traitement après un import.

## Développement sans Docker

Le frontend peut être lancé séparément :

```shell
cd frontend
npm ci
npm run dev
```

Le backend local requiert Python 3.11 à 3.14, `uv`, Blender pour le Lot A, et un serveur Ollama
joignable avec les modèles configurés (VLM, LLM et embedding). Depuis la racine, créez le `.env` puis
renseignez `OLLAMA_BASE_URL` :

```shell
# Linux / macOS
cp .env.example .env

# Windows (PowerShell)
Copy-Item .env.example .env
```

Comme avec Compose, il faut deux processus backend. Depuis `backend/`, lancez l'API (Lot C) :

```shell
uv sync --locked
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

puis, dans un second terminal, toujours depuis `backend/`, l'indexeur (Lots A puis B), sans lequel
un modèle importé n'est jamais rendu ni décrit :

```shell
uv run python scripts/surveiller_modeles.py
```

L'indexeur utilise le Blender désigné par `BLENDER_BIN` et le moteur de rendu par défaut de Blender.
Sur une machine sans carte graphique, imposez Cycles comme dans le conteneur. `MOTEUR_RENDU` est lu
dans l'environnement du processus, pas dans `.env` : définissez-la dans le terminal de l'indexeur
(`export MOTEUR_RENDU=CYCLES` sous Linux et macOS, `$env:MOTEUR_RENDU = "CYCLES"` en PowerShell). Les chemins relatifs du `.env` (`./donnees/...`) partent de la racine du dépôt, quel que
soit le dossier de lancement : l'API, l'indexeur et Compose partagent donc le même `donnees/`.

Le proxy Vite transmet les appels `/api` vers `http://127.0.0.1:8000`.

## Dépannage

- **L'API ne répond pas ou le front affiche une erreur** : vérifiez `docker compose ps`, puis les
  journaux du backend. L'API est publiée sur `127.0.0.1:8000` et le site la contacte via Nginx.
- **`ollama_joignable` vaut `false`** : vérifiez `OLLAMA_BASE_URL` dans `.env` et que le serveur
  distant est joignable depuis la machine (réseau de l'IUT ou VPN).
- **Un modèle n'apparaît pas** : `docker compose logs indexeur` et `donnees/journal/indexation.jsonl`
  indiquent l'étape en échec (rendu Blender ou description Ollama). Après correction,
  `docker compose restart indexeur` le retente.
- **Le journal montre des réponses vides (`done_reason=length`)** : la réflexion du modèle a épuisé
  le contexte du serveur. Elles sont relancées automatiquement ; si elles persistent, définir
  `OLLAMA_NUM_CTX` (par exemple 8192) dans `.env`.
- **Délai dépassé sur la fusion** : le LLM réfléchit avant de répondre et le serveur est partagé ;
  augmenter `OLLAMA_TIMEOUT_S`.
- **La page détail n'a pas d'aperçu 3D interactif** : le navigateur ne lit que l'OBJ, le STL et le
  glTF téléversés seuls ; les autres modèles sont montrés par leurs images rendues. Les fiches de
  démonstration n'ont ni fichier ni rendu.
