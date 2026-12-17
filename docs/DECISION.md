# Journal des décisions

Les décisions importantes du projet, dans l'ordre où elles ont été prises.
Pour chacune : **ce qu'on a choisi** et **pourquoi**.

---

## 09-09-2026 — Démarrage du projet

### D1. Python pour le backend, Vue.js pour le frontend
- **Choix** : Python pour le backend, Vue 3 (avec Vite et TypeScript) pour le frontend.
- **Pourquoi** : Python s'intègre facilement avec l'IA et permet de piloter Blender.
  Vue.js par affinité, et parce qu'il se branche simplement sur une API REST.

### D2. `uv` pour gérer le projet Python
- **Choix** : les dépendances Python sont gérées par `uv`, avec un fichier `uv.lock`.
- **Pourquoi** : tout le monde installe exactement les mêmes versions.

### D3. Un dossier par partie : `backend/`, `frontend/`, `docs/`
- **Choix** : le code Python va dans `backend/`, le code Vue dans `frontend/`,
  la documentation dans `docs/`.
- **Pourquoi** : chaque partie a sa place et ses propres fichiers de config.

### D4. Les fichiers de l'IDE ne vont pas sur Git
- **Choix** : le dossier `.idea/` est supprimé du dépôt et ajouté au `.gitignore`.
- **Pourquoi** : ces fichiers sont propres à chaque machine et créent des conflits inutiles.

---

## 10-09-2026 — Cadrage dans le README

### D5. Le projet est découpé en 3 lots
- **Choix** :
  - **Lot A** : rendu du modèle 3D sous plusieurs angles avec Blender (sans interface).
  - **Lot B** : description du modèle par l'IA (Ollama).
  - **Lot C** : recherche (ChromaDB + FastAPI) et galerie web (Vue).
- **Pourquoi** : chacun peut avancer sur sa partie en même temps que les autres.

### D6. Les lots ne se parlent qu'avec des fichiers JSON
- **Choix** : un lot ne connaît jamais le code d'un autre lot. Il lit et écrit seulement
  des fichiers JSON : `manifeste_rendu.json` (A → B) et `fiche_modele.json` (B → C).
- **Pourquoi** : les lots restent indépendants. Si un lot change son code, les autres
  ne sont pas touchés tant que le format JSON reste le même.

### D7. Des fausses données écrites à la main (`seed/`)
- **Choix** : on écrit à la main des exemples de fichiers JSON dans `backend/seed/`.
- **Pourquoi** : le lot B n'a pas besoin d'attendre le lot A, ni le lot C d'attendre le lot B.
  On peut tester chaque lot tout seul.

### D8. Toute l'IA tourne en local avec Ollama
- **Choix** : on utilise Ollama (sur le serveur de l'IUT) pour tous les modèles d'IA.
  Aucun service cloud.
- **Pourquoi** : c'est demandé par le sujet, et on garde la maîtrise des données.

### D9. Des règles communes pour toute l'équipe
- **Choix** :
  - Tout est en **français** (champs JSON, messages, commentaires), et les clés JSON **sans accent**.
  - Commits au format **Conventional Commits**, en français (`feat(contrat) : ...`).
  - Les tests tournent **sans Ollama et sans Blender**, grâce aux fichiers `seed/`.
- **Pourquoi** : un code homogène est plus facile à relire, et des tests sans réseau
  sont rapides et fiables.

---

## 10-09 → 11-09-2026 — Les contrats entre lots

### D10. Pydantic en mode strict pour valider les JSON
- **Choix** : chaque format JSON est décrit par un modèle Pydantic avec
  `extra="forbid"` (pas de champ inconnu) et `frozen=True` (pas de modification après création).
- **Pourquoi** : un fichier mal formé est refusé tout de suite, au lieu de causer
  un bug plus loin dans un autre lot.

### D11. Des types communs réutilisés partout (`common.py`)
- **Choix** : les règles de base sont écrites une seule fois : sha256, identifiant de modèle,
  chemin relatif, nom de vue, mot-clé, texte non vide.
- **Pourquoi** : la même règle s'applique partout, et on ne la réécrit pas trois fois.

### D12. L'identifiant d'un modèle vient de son empreinte sha256
- **Choix** : `id_modele` = les 16 premiers caractères du sha256 du fichier 3D.
- **Pourquoi** : le même fichier donne toujours le même identifiant, même s'il est renommé.

### D13. Les chemins sont toujours relatifs et sans `..`
- **Choix** : les chemins absolus et les chemins qui contiennent `..` sont refusés.
- **Pourquoi** : le projet marche sur n'importe quelle machine, et un fichier ne peut pas
  pointer en dehors du dépôt.

### D14. Des règles qui vérifient la cohérence des données
- **Choix** :
  - `nombre_vues` doit être égal au nombre de vues dans la liste.
  - Pas deux vues avec le même nom (le nom sert de nom de fichier).
  - Pas de doublon dans les mots-clés.
- **Pourquoi** : un doublon ou un chiffre faux fausserait la recherche du lot C.

### D15. L'état d'un modèle est choisi dans une liste fermée
- **Choix** : `etat` ne peut valoir que `intact`, `endommage`, `ruine`, `incomplet` ou `indetermine`.
- **Pourquoi** : sinon l'IA invente ses propres mots, et on ne peut plus filtrer.

---

## 21-09-2026 — Lecture, écriture et journal

### D16. Un fichier de sortie présent = travail réussi
- **Choix** : pas de champ « statut ». Si le fichier de sortie existe, le travail est fait
  et on ne le refait pas (`deja_traite()`).
- **Pourquoi** : c'est simple, et si le programme s'arrête, on relance et il reprend
  là où il en était.

### D17. Écriture des fichiers « tout ou rien »
- **Choix** : on écrit d'abord dans un fichier `.tmp`, puis on le renomme avec `os.replace()`.
- **Pourquoi** : un fichier à moitié écrit (après un plantage) ne peut jamais être pris
  pour un succès.

### D18. Un journal commun aux 3 lots, qui ne plante jamais
- **Choix** : chaque événement est ajouté comme une ligne JSON à la fin de
  `indexation.jsonl`. Si le journal n'arrive pas à écrire, il affiche l'erreur
  mais ne bloque pas le programme. À la lecture, les lignes abîmées sont ignorées.
- **Pourquoi** : le journal sert à observer. Il ne doit jamais faire échouer
  le traitement qu'il observe.

### D19. Des codes d'événement fixes
- **Choix** : chaque événement a un code court et stable (ex : `json_malforme_relance`)
  et un niveau (`info`, `avertissement`, `erreur`).
- **Pourquoi** : on peut compter et filtrer les événements facilement.

---

## 25-09-2026 — Configuration

### D20. Aucune valeur écrite en dur dans le code
- **Choix** : l'URL d'Ollama, les noms des modèles, les chemins, etc. sont lus depuis
  le fichier `.env` (avec `pydantic-settings`). Un `.env.example` montre les valeurs à remplir.
- **Pourquoi** : on peut changer de modèle ou de serveur sans toucher au code.

### D21. Les valeurs de config sont vérifiées au démarrage
- **Choix** : chaque valeur a des limites (ex : entre 1 et 24 vues, au moins 1 seconde de timeout).
  La config est lue une seule fois et ne change plus ensuite.
- **Pourquoi** : une mauvaise valeur est repérée tout de suite, pas au milieu d'un traitement.

### D22. La taille des vecteurs est mesurée, pas devinée
- **Choix** : `DIMENSION_EMBEDDING` est mesurée une fois sur l'Ollama de l'IUT (768 pour
  `embeddinggemma`), puis écrite dans le `.env`.
- **Pourquoi** : une mauvaise taille casserait la base de recherche ChromaDB.

---

## 26-09-2026 — Organisation des imports

### D23. On importe tout depuis le paquet `contrats`
- **Choix** : on écrit `from contrats import FicheModele`, jamais depuis les fichiers internes.
- **Pourquoi** : on peut réorganiser les fichiers internes sans casser le code des lots.

### D24. Les contrats ont un numéro de version
- **Choix** : `VERSION_CONTRATS = "1.0"`. On l'augmente si un changement rend les anciens
  fichiers JSON incompatibles.
- **Pourquoi** : on sait tout de suite si un fichier a été produit avec un ancien format.

### D25. `pytest` et `ruff` déclarés comme outils de développement
- **Choix** : ils sont ajoutés dans les dépendances `dev` du `pyproject.toml`.
- **Pourquoi** : tout le monde a les mêmes outils pour tester et vérifier le code.

### D26. Pas de doublon dans les couleurs dominantes
- **Choix** : comme pour les mots-clés, une couleur ne peut apparaître qu'une fois.
- **Pourquoi** : les doublons fausseraient les filtres du lot C.

---

## 21-10-2026 — Lot B : description des vues

### D27. `SortieVueVlm` remplace le nom `DescriptionVue` prévu pour le Lot B
- **Choix** : la réponse du VLM pour une vue s'appelle `SortieVueVlm` et reste dans `semantique/`.
- **Pourquoi** : `DescriptionVue` existe déjà dans `contrats` (vue décrite dans la fiche). La
  sortie brute du VLM n'est pas un contrat entre lots.

### D28. Qui refait une tentative en cas d'échec
- **Choix** : `ClientOllama.chat()` renvoie le texte brut de la réponse et ne refait une tentative
  qu'en cas de problème réseau ou de réponse vide. C'est le lot appelant qui valide le texte
  avec son modèle Pydantic et qui redemande si la réponse est refusée. Les deux utilisent
  `OLLAMA_TENTATIVES`.
- **Pourquoi** : le client ne connaît pas les modèles des lots, et chaque cas d'échec n'est
  traité qu'à un seul endroit.

---

## 26-11-2026 — Lot B : fiche du modèle

### D29. La fusion produit aussi les métadonnées de la fiche
- **Choix** : `SortieFusionLlm` contient aussi `titre`, `categorie`, `mots_cles` et `etat`, avec
  les mêmes règles que `FicheModele`. `couleurs_dominantes` n'est pas demandé au LLM : c'est
  l'union sans doublon des couleurs vues par le VLM (10 au plus). Les doublons de `mots_cles`
  sont retirés par `indexer_modele()` avant l'écriture de la fiche.
- **Pourquoi** : `FicheModele` exige ces champs et aucune étape ne les produisait. Un seul appel
  au LLM suffit, et les couleurs restent celles réellement observées sur les vues.

---

## 10-11-2026 — Lot A : prises de vue

### D30. Deux vues diagonales au lieu de six vues de face
- **Choix** : par défaut, le modèle est rendu sous 2 vues diagonales (`VUES_DIAGONALES_2`
  dans `rendu/vues.py`) : `avant_droite_haut` (azimut 45°) et `arriere_gauche_haut`
  (azimut 225°), toutes deux à ~35,26° d'élévation. Les 6 vues face, droite, arrière,
  gauche, haut, bas du README ne sont plus utilisées, et l'orchestrateur ne lit pas
  `NB_VUES` (il rend 2 ou 4 vues).
- **Pourquoi** : à cette élévation, la caméra vise un coin de la boîte englobante depuis le
  coin opposé et voit trois faces d'un coup. Deux coins opposés montrent donc les six faces
  avec trois fois moins d'images à rendre et à décrire par le VLM. Pas de vue de dessous :
  les modèles sont souvent des scènes posées au sol, et le dessous n'apporte rien.

---

## 09-12-2026 — Lot A : régénération

### D31. Parcours « 2 vues, puis 4 si besoin »
- **Choix** : on décrit d'abord le modèle avec 2 vues. Si la description ne convient pas à
  l'utilisateur, on lui propose de la refaire avec 4 vues (`VUES_DIAGONALES_4`) : seules les
  2 vues manquantes sont rendues, puis le manifeste est réécrit avec le même `id_modele`
  (`rendu/regeneration.py`). La génération de la description et la façon de poser la
  question sont passées en paramètres.
- **Pourquoi** : 2 vues suffisent pour la plupart des modèles, et c'est deux fois moins
  d'appels au VLM. Les 4 vues ne coûtent que pour les modèles qui en ont besoin, et les 2
  vues déjà faites ne sont pas refaites. Les paramètres gardent le Lot A indépendant du
  Lot B (D6) et laissent ouvert l'endroit où poser la question (terminal ou interface).

---

## 15-12-2026 — Bout en bout avec Docker Compose

### D32. Blender et les Lots A et B dans un service `indexeur`
- **Choix** : `docker compose up` lance trois services : `indexeur` (image avec Blender 5.2
  officiel, `backend/scripts/surveiller_modeles.py`), `backend` et `frontend`. L'indexeur regarde
  `donnees/modeles/` toutes les 10 s, rend les nouveaux modèles puis écrit leurs fiches ; l'API
  indexe les nouvelles fiches toutes les 10 s. Dans le conteneur, Blender rend avec Cycles sur CPU.
- **Pourquoi** : personne n'a à installer Blender, et un modèle téléversé devient cherchable sans
  commande à lancer. Les services ne partagent que des fichiers (D6) : chaque lot reste testable
  seul. EEVEE demande une carte graphique, absente du conteneur.

### D33. Le serveur Ollama distant, et des réponses vides relancées
- **Choix** : aucun Ollama local ; tout passe par `OLLAMA_BASE_URL`. Une réponse vide du VLM ou du
  LLM (`ReponseVide`, avec la raison d'arrêt) est relancée comme une sortie hors format.
  `OLLAMA_NUM_CTX` (facultatif) fixe la taille du contexte des appels de chat. Le VLM par défaut
  est `qwen3-vl:8b-instruct`.
- **Pourquoi** : le serveur distant est une contrainte du projet. La variante « thinking » de
  `qwen3-vl:8b` épuisait le contexte de 4096 jetons à réfléchir et ne répondait rien
  (`done_reason=length`) ; la variante `instruct` répond directement, en 20 à 40 s par vue.

### D34. Un modèle en échec n'est pas retenté avant le redémarrage de l'indexeur
- **Choix** : l'indexeur garde en mémoire les modèles et manifestes en échec, note l'échec dans le
  journal et les saute jusqu'à `docker compose restart indexeur`.
- **Pourquoi** : retenter toutes les 10 s un modèle que Blender ne sait pas ouvrir, ou qui fait
  échouer le LLM, occuperait le serveur Ollama partagé sans rien changer.

### D35. Les images rendues par le Lot A servent d'aperçu
- **Choix** : `GET /api/modeles/{id}/images/{nom}` sert la vignette et les vues rendues. Les cartes
  de résultat affichent la vignette ; la page détail affiche chaque vue avec sa description. Le
  visualiseur 3D reste proposé quand le fichier est lisible par le navigateur.
- **Pourquoi** : le navigateur ne lit ni le FBX ni les textures rangées à part dans une archive.
  Les rendus existent déjà pour tout modèle traité, textures comprises, et sont exactement ce que
  le VLM a décrit. Seuls `vignette` et les noms de vues de la fiche sont acceptés, pour ne servir
  aucun autre fichier.

### D36. Résultats de recherche : ordre de l'API, seuil de 30 % et niveaux
- **Choix** : le frontend ne refiltre plus les résultats par mots-clés. Il masque ceux sous 0,30 de
  similarité (bouton pour les afficher) et affiche un niveau de pertinence plutôt qu'un
  pourcentage. Les textes sont vectorisés sans les préfixes de tâche d'`embeddinggemma`.
- **Pourquoi** : le filtre par mots-clés annulait la recherche sémantique (« oiseau » ne trouvait
  pas la colombe). Sur le catalogue de test, un modèle pertinent obtient 0,32 à 0,65 et un modèle
  hors sujet 0,15 à 0,30 : 0,30 les sépare, et un pourcentage de 40 % laissait croire à une
  mauvaise correspondance. Les préfixes amélioraient l'écart entre bons et mauvais résultats, mais
  demandaient de modifier les Lots B et C et de revectoriser les fiches : écartés pour l'instant.

### D37. Les couleurs de la palette ne sont pas décrites comme celles du modèle
- **Choix** : le script Blender indique s'il a coloré les pièces avec sa palette
  (`RENDU_COULEURS_ARTIFICIELLES=oui|non`), l'orchestrateur l'écrit dans le champ
  `couleurs_artificielles` du manifeste. Si c'est le cas, les prompts du VLM et du LLM reçoivent
  un complément qui précise que ces couleurs servent seulement à distinguer les pièces, et les
  couleurs renvoyées par le VLM sont vidées : la fiche n'a alors aucune couleur dominante.
- **Pourquoi** : sans cette information, le VLM décrivait un modèle gris comme « rouge et bleu ».
  Une consigne générale dans le prompt ne suffisait pas : elle aurait aussi fait ignorer les vraies
  couleurs des modèles texturés. Le champ vaut `false` par défaut, pour relire les manifestes
  écrits avant lui ; ces modèles doivent être rendus à nouveau pour en profiter.

---

## 17-12-2026 — Comparatif des modèles du serveur Ollama

### D38. `gemma4:26b` pour le VLM et le LLM, sans réflexion
- **Choix** : `MODELE_VLM` et `MODELE_LLM` valent `gemma4:26b`. `ClientOllama` et
  `AsyncClientOllama` envoient `"think": false` à chaque appel de chat. L'embedding reste `embeddinggemma`.
- **Pourquoi** : banc d'essai sur le serveur de l'IUT, qui n'a pas de GPU
  ([comparatif](comparatif-modeles.md)). `gemma4:26b` décrit une vue en environ 11 s, contre 23 s
  pour `qwen3-vl:8b-instruct` ; il reconnaît mieux les objets et applique la règle du socle. C'est
  un modèle MoE (8 experts actifs sur 128) : rapide malgré sa taille. La réflexion rendait
  l'étape LLM 5 fois plus lente (52 s au lieu de 10 s) pour la même fiche, et pouvait épuiser le
  contexte de 4096 tokens (D33). Un seul modèle pour les deux étapes reste chargé en mémoire, sans
  rechargement entre VLM et LLM. `qwen3-embedding:0.6b` ne faisait pas mieux qu'`embeddinggemma`
  (1 requête d'écart sur 20) et aurait demandé de revectoriser toutes les fiches.

