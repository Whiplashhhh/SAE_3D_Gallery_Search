#!/usr/bin/env bash
# Liste les commits (hors merges) de toutes les branches locales et distantes
# qui ne sont pas des ancetres du commit de depart. Lecture seule.
#
# Usage : collecter_commits.sh <commit_de_depart> [dossier_sprints]
#
# Sortie, une ligne par commit :
#   statut|hash|auteur|date|sujet|chemins
# statut = deja_cite si le hash figure deja dans un sprint-*.md (commit compte
# a un sprint precedent, typiquement sur une branche jamais fusionnee), sinon nouveau.
# chemins = dossiers touches, tronques a trois niveaux, separes par des virgules.
set -euo pipefail

depart="${1:?usage: collecter_commits.sh <commit_de_depart> [dossier_sprints]}"
dossier_sprints="${2:-docs/monitoring}"

if ! git rev-parse --verify --quiet "${depart}^{commit}" >/dev/null; then
  echo "commit de depart introuvable : ${depart}" >&2
  exit 1
fi

echo "statut|hash|auteur|date|sujet|chemins"
git log --branches --remotes --no-merges --abbrev=7 --not "${depart}" \
  --format='%h|%an|%ad|%s' --date=short |
while IFS='|' read -r hash auteur date sujet; do
  statut=nouveau
  if grep -rqs --include='sprint-*.md' -- "${hash:0:7}" "${dossier_sprints}"; then
    statut=deja_cite
  fi
  chemins=$(git show --no-renames --format= --name-only "${hash}" \
    | cut -d/ -f1-3 | sort -u | paste -sd, -)
  echo "${statut}|${hash}|${auteur}|${date}|${sujet}|${chemins}"
done
