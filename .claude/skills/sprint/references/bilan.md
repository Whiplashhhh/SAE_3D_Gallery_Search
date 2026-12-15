# Bilan du sprint précédent

Règles détaillées pour les étapes 2 à 4 du skill.

## Commit de départ

Par ordre de priorité :

1. La ligne `**Commit de référence** : <hash>` du dernier sprint.
2. À défaut, le commit qui a ajouté le fichier du dernier sprint :
   `git log --all --diff-filter=A --format=%H -1 -- docs/monitoring/sprint-NN.md`.
3. Si le fichier n'est pas encore commité : demander le commit ou la date de départ.

Commit de fin : `git rev-parse --short HEAD`.

## Collecte

Lancer `git fetch --all --quiet` pour voir les branches des coéquipiers, puis :

```
bash .claude/skills/sprint/scripts/collecter_commits.sh <depart>
```

Le script parcourt toutes les branches (locales et distantes, sans le stash) et exclut les
ancêtres du départ. Une branche jamais fusionnée (ex. `lotA`) ramène ses vieux commits à chaque
sprint : le script les marque `deja_cite` quand leur hash figure dans un `sprint-*.md`.

- Exclure les commits `deja_cite` du bilan, et les lister par hash dans la phrase d'introduction
  (« La plage ramenait aussi des commits du … au …, déjà comptés aux sprints … : ils sont exclus »).
- Un commit `nouveau` daté d'avant le départ est suspect : vérifier avec
  `git branch -a --contains <hash>` et le signaler s'il reste un doute.
- Pour un sujet vague (« fix », « wip », « maj »), lire `git show --stat <hash>`.
  Ne lire le diff complet que si c'est indispensable.

## Rattachement aux lots

D'après les chemins touchés :

| Lot | Chemins |
|-----|---------|
| A — Rendu multi-vues | `backend/src/rendu/`, `tests/test_rendu/`, scripts Blender, orchestration |
| B — Description sémantique | `backend/src/semantique/` (dont `prompts/`), `tests/test_semantique/`, `scripts/indexer_rendus.py`, `scripts/essai_lot_b.py` |
| C — Recherche & interface | `backend/src/recherche/`, `backend/src/ia/`, `frontend/`, `scripts/indexer.py` |
| Commun | `backend/src/contrats/`, `backend/src/config.py`, `backend/src/ollama/`, `docs/`, `mkdocs.yml`, `.github/`, `pyproject.toml` |

`contrats/`, `config.py` et `ollama/` forment le socle commun : un commit d'un lot qui les touche
est à signaler dans les risques s'il n'a pas été annoncé.

## Statut des US

Pour chaque US du dernier sprint :

- ✅ **Faite** : des commits la couvrent et sa *Vérification* est satisfaite **dans `main`**.
- 🟡 **Partielle** : du travail existe, mais la vérification n'est pas atteinte ou le code n'est
  que sur une branche non fusionnée.
- ❌ **Non commencée** : aucun commit lié.

Ne rien inventer. Si le lien entre un commit et une US n'est pas évident, choisir le statut le
plus bas et le dire dans la colonne « Commits liés ». Citer la preuve : fichier créé, test,
numéro de PR, ou commande comme `git log main..origin/<branche>` pour montrer ce qui manque.

Un commit qui ne correspond à aucune US va dans « Hors sprint », avec auteur (initiales) et une
ligne sur ce qu'il fait. Préciser quand il est sur une branche non fusionnée.

## État de `main`

Si la branche courante est `main`, lancer `uv run --directory backend pytest -q` et reporter le
nombre de tests passés et en échec. Sinon, ne pas changer de branche : écrire que l'état n'a pas
été vérifié.

## Synthèse

Une ligne chiffrée puis quelques phrases :

- nombre de commits retenus (hors merges) ;
- répartition par membre (initiales) et par lot ;
- nombre d'US faites, partielles, non commencées ;
- ce qui avance et ce qui bloque, par lot.
