# Sprint 6 — Fusion du Lot A, réindexation des rendus à 4 vues, filtre de recherche

**Période** : 15/12/2026 → 22/12/2026
**Commit de référence** : 9f7c845
**Membres :** Willem V. (WV) · Alex R. (AR) · Hugo S. (HS)

## Bilan du sprint précédent

Commits analysés : `b7b270e..9f7c845`, sur toutes les branches (`main`, `lotA`, `lotb/US_5.4`,
`lotb/essai_lot_b`, `pull_request`). La plage ramenait aussi des commits du 06/10 au 26/11
(`0b8d596`, `14fae9f`, `dbbe9a8`, `b4ad664`, `6b46da7`, `0362a3b`, `97608ee`, `22db45a`,
`66e2e3b`, `679a5aa`, `6990887`, `345269f`, `e73b42b`), déjà comptés aux sprints 2 à 5 : ils
sont exclus. Tous les commits retenus datent du 08/12 au 14/12.
État vérifié sur `main` à `9f7c845` : `uv run pytest` → **127 tests passés, 0 échec**.

| US | Statut | Commits liés |
|----|--------|--------------|
| US 5.1 — Fusion de l'essai réel du Lot B | ❌ Non commencée | Aucun commit. `git log main..origin/lotb/essai_lot_b` renvoie toujours 6990887, 345269f et e73b42b : le correctif de `ClientOllama.chat()` n'est pas dans `main` |
| US 5.2 — `lotA` fusionnée, extensions hors de la classe, modèles de test, décision vues diagonales | ❌ Non commencée | Aucun commit sur ces points. `lotA` a toujours sa base `988a764` et 13 commits absents de `main`. `FileHandler.py` garde `__valid_extensions` et son `TODO`, pas de `donnees/modeles/` ni de `LICENCES.md`, rien sur les vues diagonales dans `docs/DECISION.md` |
| US 5.3 — Rendu de `script_blender.py` vérifié, test ignoré sans Blender | 🟡 Partielle | 97fc0e3 (`tests/test_rendu/test_script_blender.py`) : test d'intégration qui lance le vrai Blender sur deux cubes et vérifie les PNG, ignoré par `pytest.mark.skipif` si Blender est introuvable ; ajoute `pillow` aux dépendances. Mais il est sur `lotA` (pas dans `main`) et la vérification sur les modèles de l'US 5.2 est impossible faute de modèles. Résultat du test avec Blender non vérifiable depuis l'historique |
| US 5.4 — `scripts/indexer_rendus.py` | ✅ Faite | 0210a50 (PR #17) : `indexer_rendus()` dans `semantique/pipeline.py`, script `scripts/indexer_rendus.py`, `tests/test_semantique/test_indexer_rendus.py` (3 tests). Une image de vue absente est maintenant journalisée par `indexer_modele()` |
| US 5.5 — Indexation incrémentale des fiches dans ChromaDB | ✅ Faite | faf23f0 (PR #16) : `scripts/indexer.py` lit `dossier_fiches` et `chemin_chroma` dans `obtenir_config()`, `service_indexation.py` n'ajoute que les identifiants absents, test `test_indexer_fiches_ajoute_seulement_les_nouvelles_fiches` (`compter()` 2 puis 3) |
| US 5.6 — Premier essai de bout en bout | ❌ Non commencée | Aucun compte rendu dans `docs/`. Bloquée par les US 5.1 à 5.3 |

**Hors sprint** (commits non rattachés à une US) :
- 3da5328 (AR) — `rendu/orchestrateur.py` : lance Blender, écrit `donnees/rendus/<id_modele>/manifeste_rendu.json` et saute les modèles déjà rendus ; 2 ou 4 vues. Prévu au sprint 6 (« Reste à faire »), fait en avance. Le nom et l'emplacement du manifeste correspondent à ce que lit `indexer_rendus()`.
- e25a353 (AR) — `tests/test_rendu/test_orchestrateur.py`.
- cb264b6 (AR) — `rendu/regeneration.py` + tests : parcours « 2 vues, puis 4 si la description ne convient pas » ; la génération de la description et la question à l'utilisateur sont injectées. Décision non consignée dans `docs/DECISION.md`.
- 5397969, afa33a7 (WV) — `docs/monitoring/sprint-05.md` et navigation `mkdocs.yml`.

Ces trois commits du Lot A sont sur `lotA`, pas encore fusionnée.

**Synthèse** : 8 commits (hors merges) — WV 3 · AR 4 · HS 1. Par lot : Lot A 4 · Lot B 1 ·
Lot C 1 · Commun 2 (docs). 2 US sur 6 terminées, 1 partielle, 3 non commencées. Le Lot B
indexe maintenant tout un dossier de rendus et le Lot C indexe les nouvelles fiches sans
doublon : les deux bouts de la chaîne sont dans `main`. Le Lot A a écrit son orchestrateur et
un test avec le vrai Blender, mais `lotA` n'est toujours pas fusionnée après six sprints, et le
correctif Ollama du Lot B attend toujours sa PR. L'essai de bout en bout n'a pas pu avoir lieu.

## User Stories

### Commun

**US 6.1** (WV) — *Report de l'US 5.1.* En tant qu'équipe, la branche `lotb/essai_lot_b` est remise à jour sur `main` puis fusionnée par PR : correctif de `ClientOllama.chat()` (images en base64 et texte renvoyé), `scripts/essai_lot_b.py` et prompts revus. Le conflit attendu sur `ollama/client.py` (modifié aussi par 11f046e) est résolu en gardant les deux changements.
*Vérification* : sur `main`, `uv run pytest` passe sans échec et `git log main..origin/lotb/essai_lot_b` est vide.

### Lot A — Rendu multi-vues (AR)

**US 6.2** — *Fusion de `lotA` (première partie de l'US 5.2).* En tant que développeur du Lot A, `lotA` est remise à jour sur `main` puis fusionnée par PR, telle quelle : script Blender, orchestrateur, régénération et leurs tests. La copie de `src/contrats/` présente sur `lotA` est remplacée par celle de `main`. Si la mise à jour bloque, la faire en deux PR (script et scène, puis orchestrateur et régénération).
*Vérification* : sur `main`, `uv run pytest` passe sans Blender (le test d'intégration est ignoré) et `git log main..origin/lotA` est vide.

**US 6.3** — *Fin de l'US 5.2.* En tant que développeur du Lot A, les extensions de `FileHandler` sortent de la classe (constante de module ou `obtenir_config()`, le `TODO` disparaît), 2 ou 3 petits modèles libres de droits sont ajoutés dans `donnees/modeles/` avec `LICENCES.md`, et deux décisions sont consignées dans `docs/DECISION.md` : le passage aux 2 vues diagonales (`VUES_DIAGONALES_2`) et le parcours « 2 vues, puis 4 si besoin » de `regeneration.py`.
*Vérification* : `uv run pytest tests/test_rendu/` passe, `ls donnees/modeles/` liste les modèles et `LICENCES.md`, `grep -n TODO backend/src/rendu/FileHandler.py` ne renvoie rien.

**US 6.4** — *Fin de l'US 5.3.* En tant que développeur du Lot A, l'orchestrateur est lancé sur chaque modèle de l'US 6.3 et le résultat est vérifié à l'œil (modèle entier et centré sur les 2 vues et la vignette). Les commandes lancées et une capture des vues sont notées dans `docs/`.
*Vérification* : pour chaque modèle, `donnees/rendus/<id_modele>/` contient `avant_droite_haut.png`, `arriere_gauche_haut.png`, `vignette.png` et un `manifeste_rendu.json` relu par `charger_manifeste()` ; `uv run pytest tests/test_rendu/test_script_blender.py` passe sur une machine avec Blender.

### Lot B — Description sémantique (WV)

**US 6.5** — *Suite logique de l'US 5.4 et du parcours à 4 vues du Lot A.* En tant que développeur du Lot B, `indexer_rendus()` réindexe un modèle dont le manifeste a changé depuis sa fiche : quand le Lot A régénère un modèle avec 4 vues, le manifeste garde le même `id_modele` et la fiche existante (2 vues) ne doit plus faire sauter le modèle. Le modèle est sauté seulement si les noms de vues de la fiche (`par_vue`) sont ceux du manifeste.
*Vérification* : `uv run pytest tests/test_semantique/test_indexer_rendus.py` avec une fiche à 2 vues et un manifeste à 4 vues : la fiche est réécrite avec 4 entrées dans `par_vue` ; un manifeste inchangé reste sauté.

### Lot C — Recherche & interface (HS)

**US 6.6** — *Suite logique (reporté du sprint 5).* En tant que développeur du Lot C, `POST /api/recherche` accepte un champ optionnel `categorie` qui restreint les résultats aux fiches de cette catégorie (filtre `where` de ChromaDB). Sans le champ, le comportement ne change pas.
*Vérification* : un test dans `tests/test_recherche/test_api.py` indexe deux fiches de catégories différentes et vérifie qu'une recherche avec `categorie` ne renvoie que la bonne.

**US 6.7** — *Suite de l'US 6.6.* En tant qu'utilisateur, je choisis une catégorie dans une liste déroulante de la page de recherche, et la requête envoie le champ `categorie`.
*Vérification* : `npm run build` passe ; essai manuel avec le seed (capture dans la PR).

**US 6.8** (HS, avec l'équipe) — *Report de l'US 5.6, premier essai de bout en bout.* En tant qu'équipe, un modèle de `donnees/modeles/` passe par toute la chaîne : rendu (Lot A), fiche (Lot B, Ollama réel, `scripts/indexer_rendus.py`), indexation (`scripts/indexer.py`) puis recherche (Lot C). La commande suivie et le résultat sont notés dans `docs/` (court compte rendu, capture de la page de résultats). Dépend des US 6.1 à 6.4 : à faire en séance commune en fin de semaine.
*Vérification* : une requête en langage naturel décrivant le modèle le renvoie dans les 3 premiers résultats de `POST /api/recherche`. Essai manuel, hors DoD (il demande Blender et Ollama).

## Livrables

- `lotb/essai_lot_b` fusionnée : client Ollama corrigé, prompts revus.
- `lotA` fusionnée : script Blender, orchestrateur, régénération à 4 vues, tests.
- Extensions de `FileHandler` hors de la classe, modèles de test et licences, décisions sur les vues diagonales et le parcours 2 puis 4 vues.
- Rendus vérifiés sur les modèles de test.
- Réindexation par `indexer_rendus()` d'un modèle rendu à nouveau avec 4 vues.
- Filtre par catégorie dans l'API et l'interface de recherche.
- Compte rendu du premier essai de bout en bout dans `docs/`.
- Nouvelles décisions ajoutées à `docs/DECISION.md`.

## DoR / DoD

**DoR** — L'US a un responsable et une commande de vérification. Ses entrées existent (seed, modèle de test ou contrat déjà présent dans `main`). Toute modification du socle commun (`contrats/`, `config.py`, `ollama/`) est annoncée aux deux autres membres avant d'être codée.

**DoD** — Le code est fusionné dans `main`. `uv run pytest` passe intégralement sans Ollama ni Blender. Aucune URL, aucun nom de modèle et aucune dimension d'embedding n'est écrit en dur (tout passe par `obtenir_config()`). Les chemins sont relatifs. Le code et les clés sont en français, sans accents. Les échanges entre lots passent uniquement par des JSON validés par `contrats`.

## Risques

- **Lot A bloquant** : six sprints sans rendu dans `main`. `lotA` part de `988a764`, 13 commits absents de `main`, qui a reçu les PR #7 à #17 entre-temps. Conflits probables sur `src/contrats/`, `pyproject.toml` et `uv.lock` (ajout de `pillow` par 97fc0e3). À faire en tout début de semaine (US 6.2), en deux PR si besoin ; si ça bloque en milieu de semaine, séance commune. Sans elle, les US 6.4 et 6.8 ne sont pas possibles.
- **Correctif Ollama hors de `main`** : reporté une deuxième fois. `chat()` ne joint pas les images sur `main` ; tout essai réel du Lot B y échoue. L'US 6.1 est à faire en premier.
- **Parcours 2 puis 4 vues** : `regeneration.py` (Lot A) reçoit la génération de la description en paramètre et pose une question à l'utilisateur. Le branchement doit rester un échange de fichiers (manifeste réécrit puis fiche réécrite), pas un appel direct du code du Lot B ; sans l'US 6.5, `indexer_rendus()` saute le modèle régénéré car sa fiche existe déjà. Où poser la question (terminal ou interface) n'est pas encore décidé.
- **`nb_vues` incohérent** : `config.py` garde `nb_vues = 6` par défaut alors que l'orchestrateur du Lot A utilise sa propre constante (2 ou 4 vues). À aligner ou supprimer lors de la fusion de `lotA`, après annonce (socle commun).
- **Socle commun modifié sans annonce** : 11f046e (Lot C) et 6990887 (Lot B) touchent tous deux `ollama/client.py` ; `lotA` embarque une copie ancienne de `src/contrats/`. Vérifier à chaque fusion que les changements cohabitent.
- **Qualité des sorties LLM** : l'essai réel a déjà demandé de revoir les prompts (e73b42b). Les tests restent avec client simulé ; la qualité réelle sera jugée lors de l'US 6.8.
- **Blender** : version et chemin variables selon les machines (`BLENDER_BIN`). Le test d'intégration de 97fc0e3 est ignoré sans Blender : il doit être lancé au moins une fois sur une machine qui l'a (US 6.4).
- **Front non testé automatiquement** : seule la compilation (`npm run build`) vérifie le front. Les régressions d'affichage ne sont détectées qu'à la main.

## Reste à faire / reporté au Sprint 7

- Lot A : poser la question « 2 puis 4 vues » depuis l'interface plutôt que le terminal (à décider avec le Lot C).
- Lot B : enchaîner automatiquement `indexer_rendus.py` après l'orchestrateur du Lot A.
- Lot C : filtre par couleurs dominantes dans l'API et l'interface.
- Essai de bout en bout sur l'ensemble de `donnees/modeles/`, avec mesure du temps par modèle.
