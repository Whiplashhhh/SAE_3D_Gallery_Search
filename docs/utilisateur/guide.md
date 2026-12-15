# Guide d'utilisation

## Ouvrir la galerie

Démarrez les services avec `docker compose up --build`, puis ouvrez
<http://localhost:8080>. La page d'accueil présente jusqu'à trois modèles et des suggestions de
recherche. **Voir le catalogue** ouvre la liste complète.

## Rechercher un modèle

1. Entrez une description dans le champ de recherche, par exemple `chaise` ou `voiture`.
2. Lancez la recherche. Les résultats sont classés par pertinence; chaque carte affiche un niveau
   (« Très pertinent », « Pertinent » ou « Peut correspondre », le score exact au survol) et un
   court extrait de la description qui justifie le résultat. Les modèles trop éloignés de la
   requête sont masqués ; le bouton « Voir … modèles moins pertinents », sous les résultats, les
   affiche à la suite, du plus proche au plus éloigné.
3. Cliquez sur une carte pour ouvrir sa fiche détaillée.

Une recherche vide dans le catalogue affiche les modèles disponibles. Chaque carte montre la
vignette rendue par Blender.

## Consulter la fiche détaillée

La page `/modeles/{id}` présente le titre, la catégorie, la description globale, chaque vue
rendue par Blender avec la description qu'en a faite le modèle de vision, et les divergences
détectées entre les vues. Ces images existent pour tous les formats, textures comprises.

Si le fichier 3D est lisible par le navigateur (OBJ, STL ou glTF téléversé seul), un aperçu
interactif est également proposé. Les fiches de démonstration n'ont ni fichier ni rendu : seules
leurs descriptions s'affichent.

## Ajouter un modèle

Dans **Ajouter un modèle**, choisissez plusieurs fichiers, un dossier complet ou une archive `.zip`.
Les modèles `.obj`, `.gltf`, `.glb`, `.stl` et `.fbx` sont pris en charge; les ressources
associées (comme `.mtl`, `.bin` et les textures) sont conservées avec leur arborescence. Chaque ZIP
est vérifié et chaque modèle 3D trouvé est importé séparément. La limite est de 50 Mo par fichier
(une archive ZIP peut atteindre 200 Mo) et 200 Mo par lot. Une roue de chargement s'affiche pendant la vérification et l'envoi.

L'envoi vérifie les extensions, la taille et l'intégrité des archives, puis sauvegarde les fichiers.
Le rendu par Blender, la description puis l'indexation démarrent automatiquement : le modèle
apparaît dans le catalogue après quelques minutes. Un modèle que Blender ne peut pas ouvrir est
noté dans le journal (voir la [FAQ](faq.md)).

## Vérifier les services

La page <http://localhost:8080/api/sante> indique si Ollama répond ainsi que le nombre de fiches et
de vecteurs indexés. La documentation interactive de l'API est disponible sur
<http://localhost:8000/docs>.
