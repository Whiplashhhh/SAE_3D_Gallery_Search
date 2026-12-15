# 3D Gallery Search

3D Gallery Search est une galerie de modèles 3D où l'on peut chercher en langage naturel.
Blender rend chaque modèle sous plusieurs vues (Lot A), un modèle de vision et un LLM en écrivent
la description (Lot B), puis une API FastAPI et ChromaDB la rendent cherchable depuis une
interface Vue 3 (Lot C). Les modèles d'IA tournent sur un serveur Ollama distant.

## Démarrer rapidement

Depuis la racine du dépôt, avec Docker Desktop et Docker Compose installés :

```powershell
docker compose up --build
```

Il faut au préalable un fichier `.env` (copie de `.env.example`) qui désigne le serveur Ollama
distant. Ouvrez ensuite <http://localhost:8080>. Au premier démarrage, Docker télécharge les images
et Blender ; cette étape peut prendre plusieurs minutes.

Consultez [Installation & déploiement](technique/deploiement.md) pour les commandes, les données
persistantes et le dépannage.

## Fonctionnalités disponibles

- Chercher un modèle en langage naturel : les résultats portent un niveau de pertinence, et les
  moins pertinents s'affichent à la demande.
- Ouvrir une fiche détaillée : description générale, vues rendues par Blender avec leur
  description, divergences entre les vues, et aperçu 3D interactif quand le format le permet.
- Importer des modèles (`.obj`, `.gltf`, `.glb`, `.stl`, `.fbx`), seuls, par dossier ou en archive
  `.zip` avec leurs textures : ils sont rendus, décrits et indexés automatiquement en quelques
  minutes.

Cinq fiches de démonstration (chaise, maison, voiture, arbre, épée) peuvent être chargées à la
demande pour essayer la recherche.

## Architecture

```mermaid
flowchart LR
    U[Utilisateur] --> F[Vue 3 / Nginx]
    F -->|/api| A[FastAPI]
    A --> C[ChromaDB]
    A --> D[Fiches JSON]
    I[Indexeur : Blender + Lot B] --> D
    I --> O[Ollama distant]
    A --> O
```

Les services et leurs échanges sont décrits dans [Architecture](technique/architecture.md).

## Parcours conseillés

1. Suivez le [guide d'utilisation](utilisateur/guide.md) pour effectuer une recherche et ouvrir
   une fiche.
2. Consultez la [FAQ](utilisateur/faq.md) en cas de problème de démarrage ou d'aperçu.
3. La [référence Recherche (Lot C)](reference/recherche.md) décrit les routes de l'API.
