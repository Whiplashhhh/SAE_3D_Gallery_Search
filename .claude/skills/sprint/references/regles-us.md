# Règles des nouvelles user stories

Règles détaillées pour l'étape 5 du skill.

## Charge

- Équipe de trois étudiants qui ont aussi des cours : **3 à 5 US par lot au maximum**, chacune
  faisable par une personne en quelques heures à une journée.
- Réduire la charge selon les remarques passées en argument (absences, examens, rendus).
- Une US qui a déjà été reportée deux fois doit être découpée plus finement, pas recopiée.

## Priorités

1. Terminer les US 🟡 partielles.
2. Reprendre les US ❌ encore pertinentes.
3. Reprendre les points de la section « Reste à faire / reporté » du dernier sprint.
4. La suite logique de ce qui vient d'être fait.

Indiquer l'origine en italique au début de l'US : *Report de l'US 5.1.*, *Fin de l'US 5.3.*,
*Suite logique de l'US 5.4.*

## Forme

- Numérotation `US <sprint>.<n>`, continue sur tout le sprint, regroupée par section
  (Commun, Lot A, Lot B, Lot C).
- Responsable entre parenthèses : dans le titre de la section du lot, ou après le numéro
  pour une US commune.
- Rédaction : « En tant que <rôle>, <résultat observable>. »
- Ligne *Vérification* obligatoire, concrète et reproductible : test `pytest` nommé, commande
  avec sa sortie attendue, fichier produit, ou `git log main..origin/<branche>` vide pour une
  fusion. Un essai manuel est permis s'il est signalé « hors DoD ».
- Une dépendance entre US est écrite dans l'US qui attend.

## Contraintes du projet

Chaque US doit les respecter :

- Lots indépendants qui ne communiquent que par des JSON sur disque, validés par `contrats`.
- Rien en dur : URL, noms de modèles, dimension d'embedding passent par `obtenir_config()`.
- Chemins relatifs.
- Code et clés en français, sans accents.
- Toute modification du socle commun (`contrats/`, `config.py`, `ollama/`) est annoncée aux
  deux autres membres.

## DoR, DoD, risques

- Reprendre DoR et DoD du sprint précédent mot pour mot, sauf changement justifié par le bilan ;
  le signaler alors dans la réponse finale.
- Mettre à jour les risques : retirer ceux qui ont disparu, actualiser les chiffres (nombre de
  sprints sans fusion, commits en attente), ajouter ceux révélés par le bilan.
