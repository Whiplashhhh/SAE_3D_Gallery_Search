# Installation & déploiement

## Prérequis

- Docker Desktop démarré avec le plugin Docker Compose.
- Une connexion Internet au premier lancement pour récupérer les images Docker et le modèle
  Ollama `embeddinggemma`.
- Pour un lancement hors Docker avec le Lot A, Blender doit être installé et accessible via
  `BLENDER_BIN` (par défaut `blender`). L'image backend Docker l'installe automatiquement.
- Un fichier `.env` à la racine (copie de `.env.example`) dont `OLLAMA_BASE_URL` pointe vers le
  serveur Ollama distant de l'IUT : Docker ne lance pas d'Ollama local. Le VLM, le LLM et le
  modèle d'embedding du `.env` doivent y être installés.
- Une connexion Internet au premier lancement pour récupérer les images Docker et Blender.
- Assez d'espace disque pour les images et les données persistantes. Le premier téléchargement peut
  prendre plusieurs minutes.

## Lancer l'application

Depuis la racine du dépôt :

```powershell
docker compose up --build
```

Adresses locales :

| Service | Adresse |
|---|---|
| Galerie Vue | <http://localhost:8080> |
| Documentation OpenAPI | <http://localhost:8000/docs> |
| Santé API | <http://localhost:8080/api/sante> |

Compose démarre trois services, qui ne communiquent que par les fichiers de `donnees/` :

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
`donnees/modeles/` (une archive `.zip` est dézippée une fois). Un fichier téléversé est nommé
d'après son futur `id_modele` : la page détail du modèle peut donc afficher son aperçu 3D.

Dans le conteneur, Blender rend avec Cycles sur CPU (`MOTEUR_RENDU=CYCLES`) : EEVEE demande une
carte graphique.

Un modèle en échec (rendu ou description) est noté dans `donnees/journal/indexation.jsonl` et n'est
plus retenté, pour ne pas occuper le serveur Ollama partagé. Pour le retenter, une fois la cause
corrigée : `docker compose restart indexeur`.

Pour démarrer en arrière-plan :

```powershell
docker compose up --build -d
```

Suivre les journaux :

```powershell
docker compose logs -f indexeur
docker compose logs -f backend
```

Arrêter les conteneurs :

```powershell
docker compose down
```

Les rendus, fiches, index et journal sont écrits dans `donnees/` sur la machine hôte (montée dans
les conteneurs), avec l'utilisateur `HOST_UID:HOST_GID` du `.env` (1000 par défaut). Supprimer un
dossier de `donnees/rendus/` ou `donnees/fiches/` force son recalcul.

### Fiches de démonstration

Les 5 fiches de `backend/seed/fiches/` (chaise, maison, voiture, arbre, épée) ne correspondent à
aucun vrai modèle : elles ne sont plus chargées au démarrage, pour ne pas se mêler aux résultats.
Pour tester la recherche sans attendre le traitement d'un modèle :

```powershell
docker compose exec backend python -m scripts.preparer_donnees_demo
```

Elles apparaissent dans la recherche dans les 10 s. Pour les retirer, supprimer leurs fichiers de
`donnees/fiches/` (les identifiants sont dans `backend/seed/fiches/`).

## Vérifier l'état

```powershell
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

Les scripts des Lots A, B et C peuvent être lancés manuellement dans le conteneur backend; Compose
leur partage les mêmes répertoires persistants que l'API pour que l'avancement soit visible.

## Développement sans Docker

Le frontend peut être lancé séparément :

```powershell
cd frontend
npm ci
npm run dev
```

Le backend local requiert Python 3.11 à 3.14, `uv` et une instance Ollama joignable. Sa configuration
est chargée depuis les variables d'environnement et `.env`; les valeurs requises sont listées dans
`backend/src/config.py`. Depuis `backend/` :

```powershell
uv sync --locked
uv run uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Le proxy Vite transmet les appels `/api` vers `http://127.0.0.1:8000`. Configurez
`OLLAMA_BASE_URL` pour pointer vers votre instance Ollama et vérifiez que le modèle d'embedding
configuré y est disponible.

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
