# FAQ

## Pourquoi je ne vois aucun modèle ?

Vérifiez que les services sont démarrés et que l'API compte des fiches :

```powershell
docker compose ps
Invoke-RestMethod http://localhost:8080/api/sante
```

Le catalogue ne contient que les modèles de `donnees/modeles/` déjà traités par l'indexeur.
Pour essayer la recherche sans attendre, les fiches de démonstration se chargent à la demande
(voir [Installation & déploiement](../technique/deploiement.md#fiches-de-demonstration)).

## Est-ce qu'il faut être connecté au réseau de l'IUT ?

Oui : les modèles d'IA tournent sur le serveur Ollama distant indiqué par `OLLAMA_BASE_URL` dans
`.env`. Sans lui, l'indexeur ne peut pas décrire les modèles et la recherche ne peut pas vectoriser
les requêtes (`ollama_joignable` vaut alors `false` dans `/api/sante`).

## J'ai envoyé un modèle : quand apparaît-il dans la recherche ?

Automatiquement, en quelques minutes : l'indexeur le rend avec Blender, le fait décrire par le VLM
et le LLM, puis l'API l'indexe. Pour suivre son avancement :

```powershell
docker compose logs -f indexeur
```

S'il n'apparaît pas, `donnees/journal/indexation.jsonl` indique l'étape en échec. Une fois la cause
corrigée, `docker compose restart indexeur` le retente.

## Pourquoi la page détail n'a pas d'aperçu 3D interactif ?

Le navigateur ne sait afficher que les fichiers OBJ, STL et glTF téléversés seuls. Pour un FBX ou un
modèle importé dans une archive, la page montre les images rendues par Blender, textures comprises.
Les fiches de démonstration n'ont ni fichier ni rendu : seules leurs descriptions s'affichent.

## Pourquoi le bon modèle n'est-il que « Pertinent » ?

Le niveau vient de la similarité cosinus entre la requête et la description du modèle. Une requête
de quelques mots comparée à un paragraphe ne dépasse guère 50 à 65 %, même pour le bon modèle ;
les modèles hors sujet restent sous 30 %. Une requête plus descriptive (« tonneau en bois cerclé
de métal ») donne un score plus élevé. Les modèles sous 30 % sont masqués : le bouton « Voir …
modèles moins pertinents » les affiche.

## Comment voir les journaux ?

```powershell
docker compose logs -f indexeur
docker compose logs -f backend
```

## Comment réinitialiser les données ?

Les données sont dans `donnees/`, sur la machine. Supprimer un dossier de `donnees/rendus/` ou une
fiche de `donnees/fiches/` force leur recalcul au passage suivant de l'indexeur ; supprimer
`donnees/chroma/` reconstruit l'index au redémarrage du backend. `docker compose down` ne touche pas
à ces fichiers.
