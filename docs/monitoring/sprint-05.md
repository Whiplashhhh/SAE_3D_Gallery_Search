# Sprint 5 — Premier rendu dans `main`, branchement des lots, premier essai de bout en bout

**Période** : 08/12/2026 → 15/12/2026
**Commit de référence** : b7b270e
**Membres :** Willem V. (WV) · Alex R. (AR) · Hugo S. (HS)

## Bilan du sprint précédent

Commits analysés : `2ff3523..b7b270e`, sur toutes les branches (`main`, `lotA`, `lotb/US_4.4`,
`lotb/US_4.5`, `lotb/fix_client_chat`, `lotb/essai_lot_b`, `US4.1`, `pull_request`). La plage
ramenait aussi des commits du 06/10 au 12/11 (`0b8d596`, `14fae9f`, `dbbe9a8`, `b4ad664`,
`6b46da7`, `0362a3b`), présents sur `lotA` mais déjà comptés aux sprints 2 et 3 : ils sont
exclus. Tous les commits retenus datent du 23/11 au 26/11 ; aucun commit depuis le 26/11.
État vérifié sur `main` à `b7b270e` : `uv run pytest` → **123 tests passés, 0 échec**.

| US | Statut | Commits liés |
|----|--------|--------------|
| US 4.1 — `main` au vert, routes en double retirées, README unique | ✅ Faite | 9a14724 (PR #14) : routes `POST /search` et `GET /health` retirées de `recherche/router.py`, `frontend/readeMeLotC.md` supprimé. `uv run pytest` passe sur `main`, `grep` des routes ne renvoie rien. 9c1c42c complète la doc (README, `docs/`) |
| US 4.2 — `lotA` fusionnée, extensions hors de la classe, modèles de test, décision vues diagonales | ❌ Non commencée | Aucun commit sur ces points. `lotA` a toujours sa base `988a764` et 9 commits absents de `main`. `FileHandler.py` garde `__valid_extensions` en dur (`# TODO: Mettre dans .env`), pas de `donnees/modeles/` ni de `LICENCES.md`, rien sur les vues diagonales dans `docs/DECISION.md` |
| US 4.3 — `script_blender.py` rend les 2 vues diagonales | 🟡 Partielle | Sur `lotA` : 97608ee (`textures.py` + tests), 22db45a (`arguments.py` + tests), 66e2e3b (`scene_blender.py`), 679a5aa (`script_blender.py` : import, textures ou couleurs par pièce, normalisation, rendu des vues, vignette, ligne `RENDU_MOTEUR=`). Le script semble complet, mais il n'est pas dans `main`, sans modèle de test (US 4.2), et aucun rendu n'est vérifiable depuis l'historique. `scene_blender.py` n'a pas de test |
| US 4.4 — `vectoriser()` avec contrôle de dimension | ✅ Faite | de52538 (`semantique/vectorisation.py`, `tests/test_semantique/test_vectorisation.py`), fusionné par 7013721 (PR #12) |
| US 4.5 — `indexer_modele()` du manifeste à la fiche | ✅ Faite | 219cf48 (`semantique/pipeline.py` + tests), fusionné par 9a4349a (PR #13) |
| US 4.6 — Extrait justificatif dans les résultats | ✅ Faite | 11f046e (PR #15) : extrait renvoyé par `moteur_recherche.py` / `service_recherche.py`, champ ajouté au schéma de recherche, test dans `tests/test_recherche/test_api.py`. `npm run build` non vérifié ici (`node_modules` absent) |

**Hors sprint** (commits non rattachés à une US) :
- c29ef00 (WV) — `docs/monitoring/sprint-04.md`.
- a368c2e (HS) — le lien « catalogue » du menu redirige vers la recherche (`App.vue`).
- 6990887 (WV) — correctif de `ClientOllama.chat()` : renvoie le texte et joint les images en base64 au message. **Pas dans `main`** : sans lui, `decrire_vue()` ne fonctionne pas avec un vrai Ollama.
- 345269f (WV) — `scripts/essai_lot_b.py`, essai réel du Lot B avec des images données à la main.
- e73b42b (WV) — prompts `vue.md` et `fusion.md` rendus robustes à l'orientation, au socle et aux poses (suite de l'essai réel).

Ces trois derniers commits sont sur `lotb/essai_lot_b` (poussée le 08/12), pas encore fusionnée.

**Synthèse** : 14 commits (hors merges) — WV 6 · AR 4 · HS 4. Par lot : Lot A 4 · Lot B 5 ·
Lot C 3 · Commun 2 (docs). 4 US sur 6 terminées, 1 partielle, 1 non commencée. Le Lot B a toute
sa chaîne (description → fusion → vecteur → fiche) dans `main`, et un essai réel a révélé un bug
du client Ollama, corrigé sur une branche à fusionner. Le Lot C a l'extrait et un `main` au vert.
Le Lot A a écrit son script Blender, mais rien n'est encore fusionné après cinq sprints. Aucun
commit depuis le 26/11.

## User Stories

### Commun

**US 5.1** (WV) — *Fusion de l'essai réel du Lot B.* En tant qu'équipe, la branche `lotb/essai_lot_b` est remise à jour sur `main` puis fusionnée par PR : correctif de `ClientOllama.chat()` (images en base64 et texte renvoyé), `scripts/essai_lot_b.py` et prompts revus.
*Vérification* : sur `main`, `uv run pytest` passe sans échec et `git log main..origin/lotb/essai_lot_b` est vide.

### Lot A — Rendu multi-vues (AR)

**US 5.2** — *Report de l'US 4.2.* En tant que développeur du Lot A, `lotA` est remise à jour sur `main` puis fusionnée : extensions de `FileHandler` hors de la classe (constante de module ou `obtenir_config()`, le `TODO` disparaît), 2 ou 3 petits modèles libres de droits dans `donnees/modeles/` avec `LICENCES.md`, et le passage de la vue de face aux 2 vues diagonales (`VUES_DIAGONALES_2`) consigné dans `docs/DECISION.md`.
*Vérification* : sur `main`, `uv run pytest tests/test_rendu/` passe, `ls donnees/modeles/` liste les modèles et `LICENCES.md`, `git log main..origin/lotA` est vide.

**US 5.3** — *Fin de l'US 4.3.* En tant que développeur du Lot A, le rendu de `script_blender.py` est vérifié sur chaque modèle de l'US 5.2, et un test lance le script sur un modèle de test. Ce test est ignoré proprement (`pytest.mark.skipif`) si `BLENDER_BIN` est absent.
*Vérification* : `blender --background --python-exit-code 1 --python src/rendu/script_blender.py -- <modele> <dossier_sortie>` produit `avant_droite_haut.png`, `arriere_gauche_haut.png` et `vignette.png`, modèle entier et centré ; `uv run pytest tests/test_rendu/` passe avec et sans Blender.

### Lot B — Description sémantique (WV)

**US 5.4** — *Suite logique (reporté au sprint 5 par le sprint 4).* En tant que développeur du Lot B, un script `scripts/indexer_rendus.py` parcourt les manifestes de rendu du dossier lu dans `obtenir_config()`, appelle `indexer_modele()` pour chacun et saute les modèles dont la fiche existe déjà. Un échec sur un modèle est journalisé et n'arrête pas les autres.
*Vérification* : `uv run pytest tests/test_semantique/test_indexer_rendus.py` avec client simulé et deux manifestes factices (un déjà indexé, un nouveau) : une seule fiche est écrite et relue avec `FicheModele`.

### Lot C — Recherche & interface (HS)

**US 5.5** — *Suite logique (reporté au sprint 5 par le sprint 4).* En tant que développeur du Lot C, les nouvelles fiches écrites par le Lot B sont indexées dans ChromaDB sans redémarrer l'API : `scripts/indexer.py` (ou une route `POST /api/indexation`) lit le dossier des fiches depuis `obtenir_config()` au lieu des chemins `data/` et `donnees/fiches` écrits en dur, et n'indexe que les fiches absentes de ChromaDB.
*Vérification* : un test dans `tests/test_recherche/` indexe 2 fiches, en ajoute une troisième, relance l'indexation et vérifie `compter() == 3` sans doublon.
La commande `uv run python scripts/indexer.py`, exécutée depuis `backend/`, utilise les chemins `dossier_fiches` et `chemin_chroma` de la configuration ; une nouvelle exécution ajoute uniquement les identifiants manquants.

**US 5.6** (HS, avec l'équipe) — *Premier essai de bout en bout.* En tant qu'équipe, un modèle de `donnees/modeles/` passe par toute la chaîne : rendu (Lot A), fiche (Lot B, Ollama réel), indexation puis recherche (Lot C). La commande suivie et le résultat sont notés dans `docs/` (court compte rendu, capture de la page de résultats). Dépend des US 5.1 à 5.5 : à faire en séance commune en fin de semaine.
*Vérification* : une requête en langage naturel décrivant le modèle le renvoie dans les 3 premiers résultats de `POST /api/recherche`. Essai manuel, hors DoD (il demande Blender et Ollama).

## Livrables

- `lotb/essai_lot_b` fusionnée : client Ollama corrigé, prompts revus.
- `lotA` fusionnée : extensions hors de la classe, modèles de test et licences, décision sur les vues diagonales.
- `script_blender.py` vérifié sur les modèles de test, avec un test ignoré sans Blender.
- `scripts/indexer_rendus.py` (Lot B) et indexation incrémentale des fiches (Lot C), avec tests.
- Compte rendu du premier essai de bout en bout dans `docs/`.
- Nouvelles décisions ajoutées à `docs/DECISION.md`.

## DoR / DoD

**DoR** — L'US a un responsable et une commande de vérification. Ses entrées existent (seed, modèle de test ou contrat déjà présent dans `main`). Toute modification du socle commun (`contrats/`, `config.py`, `ollama/`) est annoncée aux deux autres membres avant d'être codée.

**DoD** — Le code est fusionné dans `main`. `uv run pytest` passe intégralement sans Ollama ni Blender. Aucune URL, aucun nom de modèle et aucune dimension d'embedding n'est écrit en dur (tout passe par `obtenir_config()`). Les chemins sont relatifs. Le code et les clés sont en français, sans accents. Les échanges entre lots passent uniquement par des JSON validés par `contrats`.

## Risques

- **Lot A bloquant** : cinq sprints sans rendu dans `main`. `lotA` part de `988a764`, très en retard sur `main` (PR #7 à #15) : la mise à jour risque des conflits. À faire en début de semaine, en petites PR si besoin ; si ça bloque en milieu de semaine, séance commune. Sans elle, l'US 5.6 n'est pas possible.
- **Correctif Ollama hors de `main`** : `chat()` ne joint pas les images sur `main` ; tout essai réel du Lot B y échoue. L'US 5.1 est à faire en premier.
- **Socle commun modifié sans annonce** : 11f046e (Lot C) touche `contrats/`, `ollama/client.py` et `config`, et 6990887 (Lot B) touche aussi `ollama/client.py`. Risque de conflit à la fusion de l'US 5.1 ; vérifier que les deux changements cohabitent.
- **Rythme** : aucun commit depuis le 26/11 (12 jours). La charge reste à 2 US par personne, chaque US doit pouvoir être fusionnée seule.
- **Chemins en dur côté Lot C** : corrigé dans `scripts/indexer.py` par l'US 5.5 ; les chemins des fiches et de ChromaDB viennent maintenant de la configuration. (La dimension `768` par défaut de `ia/vectorisation.py`, signalée au sprint 4, a été retirée par 9a14724.)
- **Chemins en dur côté Lot C** : `scripts/indexer.py` écrit `data/` et `donnees/fiches` en dur, contraire à la DoD ; corrigé par l'US 5.5. (La dimension `768` par défaut de `ia/vectorisation.py`, signalée au sprint 4, a été retirée par 9a14724.)
- **Qualité des sorties LLM** : l'essai réel a déjà demandé de revoir les prompts (e73b42b). Les tests restent avec client simulé ; la qualité réelle sera jugée lors de l'US 5.6.
- **Blender** : version et chemin variables selon les machines (`BLENDER_BIN`). `scene_blender.py` (269 lignes) n'est pas testé ; seul le test de bout en bout du script le couvre.
- **Front non testé automatiquement** : seule la compilation (`npm run build`) vérifie le front. Les régressions d'affichage ne sont détectées qu'à la main.

## Reste à faire / reporté au Sprint 6

- Lot A : orchestrateur qui lance Blender, écrit le manifeste de rendu validé par `contrats` et saute les modèles déjà rendus.
- Lot B : enchaîner automatiquement `indexer_rendus.py` après l'orchestrateur du Lot A.
- Lot C : filtres de recherche (catégorie, couleurs) dans l'interface.
- Essai de bout en bout sur l'ensemble de `donnees/modeles/`, avec mesure du temps par modèle.
