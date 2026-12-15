---
name: sprint
description: Génère le fichier du sprint suivant dans docs/monitoring/ (bilan des commits depuis le dernier sprint, nouvelles US réalisables en une semaine) et l'ajoute à la navigation mkdocs. À utiliser en fin de semaine, quand l'équipe demande le sprint suivant avec /sprint.
argument-hint: "[remarques optionnelles, ex. : 'Lucas absent mercredi']"
disable-model-invocation: true
allowed-tools: Read, Write, Edit, Glob, Grep, Bash(git log:*), Bash(git show:*), Bash(git rev-parse:*), Bash(git branch:*), Bash(git fetch:*), Bash(ls:*), Bash(uv run --directory backend pytest:*), Bash(bash .claude/skills/sprint/scripts/collecter_commits.sh:*)
---

# /sprint — Sprint de la semaine suivante

Produire `docs/monitoring/sprint-NN.md` (NN = dernier numéro + 1, sur deux chiffres) et
ajouter son entrée dans `mkdocs.yml`. Ce sont les deux seules écritures autorisées.

Interdit : `git add`, `commit`, `push`, `checkout`, `switch`, `stash`, `reset`, `merge`, et toute
commande qui modifie l'historique ou l'arbre de travail.

Remarques de l'équipe pour ce sprint (peut être vide) : $ARGUMENTS

## Ressources

Chemins relatifs au dossier du skill :

- `references/bilan.md` : commit de départ, collecte, rattachement aux lots, statut des US,
  synthèse. Lire avant les étapes 2 à 4.
- `references/regles-us.md` : charge, priorités, forme et contraintes des nouvelles US.
  Lire avant l'étape 5.
- `assets/modele-sprint.md` : squelette du fichier de sprint.
- `scripts/collecter_commits.sh <depart>` : liste les commits à analyser, en marquant ceux déjà
  cités dans un sprint précédent.

## Étapes

1. **Dernier sprint.** Lister `docs/monitoring/sprint-*.md`, lire en entier celui de plus grand
   numéro. Si `sprint-NN.md` existe déjà, s'arrêter et demander s'il faut l'écraser.
2. **Plage de commits.** Déterminer le commit de départ et de fin (voir `references/bilan.md`).
3. **Collecte.** Lancer `git fetch --all --quiet`, puis
   `bash .claude/skills/sprint/scripts/collecter_commits.sh <depart>`. Écarter les lignes
   `deja_cite`, rattacher les autres à un lot d'après leurs chemins.
4. **Bilan.** Classer chaque US du dernier sprint (✅ / 🟡 / ❌) avec preuves, lister les commits
   hors sprint, vérifier `main` avec `pytest` si c'est la branche courante, rédiger la synthèse.
5. **Nouvelles US.** Appliquer `references/regles-us.md`, en tenant compte des remarques
   ci-dessus et de la section « Reste à faire » du dernier sprint.
6. **Écriture.** Remplir `assets/modele-sprint.md` et l'écrire dans
   `docs/monitoring/sprint-NN.md`. Le **commit de référence** est le hash court de `HEAD` :
   c'est le départ du prochain `/sprint`, il évite de rater ou de compter deux fois un commit.
7. **Navigation.** Dans `mkdocs.yml`, sous `Suivi des sprints`, ajouter
   `- Sprint N: monitoring/sprint-NN.md` après la dernière entrée (N sans zéro initial).
8. **Réponse.** Indiquer brièvement : fichiers modifiés, plage analysée, commits exclus car
   déjà cités, nombre d'US reportées et nouvelles, état de `pytest`, points devinés (commits
   ambigus, DoR/DoD modifiées). Rappeler que rien n'a été commité.
