# Guide d'utilisation

## Ouvrir la galerie

Démarrez les services avec `docker compose up --build`, puis ouvrez
<http://localhost:8080>. La page d'accueil présente les trois derniers modèles importés et indexés,
avec un lien vers leur fiche, ainsi que des suggestions de recherche. **Voir le catalogue** ouvre
la liste complète.

## Rechercher un modèle

1. Entrez une description dans le champ de recherche, par exemple `chaise` ou `voiture`.
2. Lancez la recherche. Les résultats sont classés par pertinence; chaque carte affiche le score
   et un court extrait de la description qui justifie le résultat.
3. Cliquez sur une carte pour ouvrir sa fiche détaillée.

Une recherche vide dans le catalogue affiche les modèles disponibles. Le jeu de démonstration
contient cinq thèmes : chaise, maison, voiture, arbre et épée.

## Consulter la fiche détaillée

La page `/modeles/{id}` présente le titre, la catégorie, la description globale, les descriptions
de chaque vue et les divergences détectées entre les vues. Si le backend dispose du fichier 3D
correspondant, un aperçu interactif est également proposé.

Les modèles importés proposent aussi un bouton **Télécharger** : il restitue le ZIP d'origine si
le modèle venait d'une archive, ou le fichier 3D si celui-ci avait été envoyé seul. Les fichiers
et archives reçus sont conservés dans le volume Docker persistant du backend. Les seeds fournis
sont des fiches sémantiques sans fichier source 3D; leur aperçu et leur téléchargement sont donc
absents.

## Ajouter un modèle

Dans **Ajouter un modèle**, choisissez plusieurs fichiers, un dossier complet ou une archive `.zip`.
Les modèles `.obj`, `.gltf`, `.glb`, `.stl` et `.fbx` sont pris en charge; les ressources
associées (comme `.mtl`, `.bin` et les textures) sont conservées avec leur arborescence. Chaque ZIP
est vérifié et chaque modèle 3D trouvé est importé séparément. La limite est de 50 Mo par fichier
et 200 Mo par lot. Une roue de chargement s'affiche pendant la vérification et l'envoi.

L'envoi vérifie les extensions, la taille et l'intégrité des archives, puis sauvegarde les fichiers.
Il ne valide pas encore la géométrie avec Blender et ne génère pas les vues ou fiches sémantiques.
Le modèle ne sera pas dans les résultats avant son traitement par les Lots A et B puis son
indexation.

La progression réelle du transfert est affichée pendant l'envoi. Après réception, le suivi indique
les étapes terminées et celles en attente. L'état reste accessible depuis la page d'accueil et son
détail précise que les Lots A et B doivent encore être lancés manuellement.

## Vérifier les services

La page <http://localhost:8080/api/sante> indique si Ollama répond ainsi que le nombre de fiches et
de vecteurs indexés. La documentation interactive de l'API est disponible sur
<http://localhost:8000/docs>.
