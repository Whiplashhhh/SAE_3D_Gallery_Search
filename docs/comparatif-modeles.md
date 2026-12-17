# Comparatif des modèles Ollama (VLM, LLM, embedding)

Banc d'essai du 17-12-2026 sur le serveur Ollama de l'IUT (`OLLAMA_BASE_URL`), avec les
**vrais appels du pipeline** : mêmes prompts (`backend/src/semantique/prompts/`), même schéma JSON
imposé (`format`), mêmes rendus Blender 512 × 512 de `donnees/rendus/`.

!!! abstract "En une phrase"
    **`gemma4:26b` sans réflexion (`think: false`) est le meilleur choix pour le VLM comme pour le
    LLM** : le plus rapide (≈ 10 s par appel), le plus fidèle aux consignes, et un seul modèle en
    mémoire. **La réflexion (« thinking ») est à couper partout** : jusqu'à 8 × plus lente, sans gain
    de qualité, et parfois une réponse vide. On **garde `embeddinggemma`** pour l'embedding.

---

## 1. Le serveur et les modèles disponibles

| | |
|---|---|
| Version d'Ollama | 0.33.3 |
| Matériel | **CPU uniquement** : `size_vram = 0` pour tous les modèles chargés |
| Contexte par défaut | 4096 tokens (`context_length` de `/api/ps`) |
| Usage | **partagé** : d'autres clients s'en servaient pendant les mesures |

| Modèle | Rôle possible | Paramètres | Quantif. | Disque | Réflexion | Particularité |
|---|---|---|---|---|---|---|
| `qwen3-vl:8b-instruct` | VLM, LLM | 8,2 B | Q4_K_M | 6,2 Go | non | **VLM actuel** (`MODELE_VLM`) |
| `qwen3-vl:8b` | VLM, LLM | 8,2 B | Q4_K_M | 6,2 Go | oui | variante « thinking » du précédent |
| `qwen3.5:9b` | VLM, LLM | 9,0 B | Q4_K_M | 6,6 Go | oui | |
| `gemma4:26b` | VLM, LLM | 25,2 B | Q4_K_M | 18,7 Go | oui | **LLM actuel** (`MODELE_LLM`) ; MoE : 8 experts actifs sur 128 |
| `qwen3.8:27b` | VLM, LLM | 27,3 B | Q4_K_M | 17,7 Go | oui | dense, le plus gros |
| `llama3.2:3b` | LLM seul | 3,2 B | Q4_K_M | 2,0 Go | non | pas de vision |
| `embeddinggemma` | embedding | 308 M | BF16 | 0,6 Go | – | **embedding actuel**, 768 dim., contexte 2048 |
| `qwen3-embedding:0.6b` | embedding | 596 M | Q8_0 | 0,6 Go | – | 1024 dim., contexte 32 768 |

Tous les modèles de chat sauf `llama3.2:3b` acceptent les images.

---

## 2. Méthode

- **VLM** : décrire une vue (`avant_droite_haut`) avec le prompt `vue.md` et le schéma
  `SortieVueVlm`.
- **LLM** : fusionner les deux vues d'un objet avec le prompt `fusion.md` et le schéma
  `SortieFusionLlm`. Tous les LLM reçoivent **les mêmes descriptions d'entrée**, écrites par
  `qwen3-vl:8b-instruct`.
- **Embedding** : un corpus de 30 descriptions (les 9 fiches réelles + 21 objets « intrus » écrits
  au même style, dont des pièges : tabouret, caisse en bois, seau, pion d'échecs…) et 20 requêtes
  en langage naturel, dont 3 en anglais. On regarde à quel rang sort la bonne fiche.
- **Objets testés** : goéland en vol, château de Jemeppe, tonneau (3 objets pour tous les modèles),
  plus la maison, la chaise et la sculpture torsadée pour le VLM actuel (6 objets).
- **Mesures** (renvoyées par Ollama) : durée totale, tokens d'entrée (`prompt_eval_count`), tokens
  de sortie (`eval_count`), vitesse de génération (tokens/s), et respect du schéma JSON (validé
  par les classes Pydantic du projet).
- **Qualité** : identification de l'objet + relecture de chaque sortie (hallucinations, respect
  des règles du prompt).
- Les modèles « thinking » sont testés **comme le pipeline les appelle aujourd'hui** (aucune
  option `think`, donc réflexion active) **et** avec `think: false`.
- Le timeout est celui du pipeline : `OLLAMA_TIMEOUT_S = 600 s`.

!!! warning "Limites"
    Peu d'objets (3 à 6) et une seule passe par appel : les écarts de quelques secondes ne sont
    pas significatifs, les écarts de × 2 ou plus le sont. Le serveur était partagé : les appels
    faits pendant qu'un autre client l'utilisait ont été **remesurés serveur calme** ; ce sont ces
    valeurs qui figurent ci-dessous.

---

## 3. VLM : décrire une vue

Serveur calme, 3 objets, sans réflexion (`think: false`) pour les modèles qui en ont une.

| Modèle | Temps médian | Tokens entrée | Tokens sortie | Vitesse | JSON valides | Objet reconnu |
|---|---|---|---|---|---|---|
| **`gemma4:26b`** | **10,7 s** | **654** | 121 | **32,6 tok/s** | 3/3 | 3/3 — « mouette », « maquette de château » |
| `qwen3-vl:8b-instruct` *(actuel)* | 23,2 s | 1563 | 131 | 23,0 tok/s | 3/3 (+ 6/6) | 3/3 — « oiseau », pas l'espèce |
| `qwen3.5:9b` | 23,0 s | 785 | 155 | 19,7 tok/s | 3/3 | 3/3 — mais hallucinations |
| `qwen3.8:27b` | 43,7 s | 785 | 183 | 7,3 tok/s | 3/3 | 3/3 — « mouette », le plus détaillé |
| `qwen3-vl:8b` | 119 à 422 s | 1563 | 82 | 0,3 à 0,7 tok/s | **0/3** | – réponse vide |

**Ce que montre la relecture**

- **`gemma4:26b`** : descriptions courtes et justes ; il applique la règle du socle (« maquette de
  château […] repose sur un socle représentant un terrain ») et nomme l'espèce (« ressemblant à
  une mouette »). Le plus rapide **malgré ses 25 B** : c'est un MoE, seuls 8 experts sur 128
  calculent chaque token. Il découpe aussi l'image en 2,4 × moins de tokens que `qwen3-vl`.
- **`qwen3-vl:8b-instruct`** : fiable et sans invention, mais générique (« un oiseau blanc ») ; il
  rate la torsion de la sculpture (« objet en forme de i stylisé »).
- **`qwen3.5:9b`** : hallucine. Il liste un **« dossier »** dans les éléments visibles du tonneau,
  le dit « partiellement ouvert ou absent », et écrit des matériaux hors format
  (« béton ou plastique (simulant la pierre) »).
- **`qwen3.8:27b`** : le plus riche (« douves », « cour intérieure »), mais 4 × plus lent que
  `gemma4:26b` et quelques erreurs (« quatre cerclages » au lieu de trois, « murs crénelés »).
- **`qwen3-vl:8b`** : avec `think: false` et un schéma imposé, **il réfléchit quand même et rend un
  contenu vide** (3 fois sur 3). Inutilisable dans le pipeline.

---

## 4. LLM : fusionner les vues en une fiche

Serveur calme, 3 objets, mêmes descriptions en entrée (≈ 790 tokens).

| Modèle | Temps médian | Tokens sortie | Vitesse | JSON valides | Qualité de la fiche |
|---|---|---|---|---|---|
| `llama3.2:3b` | **4,1 s** | 138 | 50,7 tok/s | 3/3 | ❌ invente des contradictions |
| `qwen3-vl:8b-instruct` | 9,6 s | 129 | 24,2 tok/s | 3/3 | ⚠️ parle du socle malgré la consigne |
| **`gemma4:26b`** (`think: false`) | **9,9 s** | 156 | 34,4 tok/s | 3/3 | ✅ la meilleure |
| `qwen3.5:9b` (`think: false`) | 16,7 s | 167 | 19,8 tok/s | 3/3 | ⚠️ mots-clés parasites |
| `qwen3.8:27b` (`think: false`) | 53,2 s | 210 | 9,1 tok/s | 3/3 | ⚠️ trop prudent |

- **`llama3.2:3b`** : rapide, mais il recopie l'exemple du prompt comme une vraie divergence :
  pour le **château**, il écrit *« La vue de face montre 4 pieds, la vue de dessus en montre 5 »*.
  Il classe aussi le tonneau en « mobilier ». À écarter.
- **`gemma4:26b`** : titres justes (« Maquette de château avec jardin »), catégories cohérentes
  (« animal », « maquette », « contenant ») et aucun socle dans la description, comme demandé.
  Un défaut : une fausse divergence (« la première vue ne précise pas le nombre de bandes »).
- **`qwen3-vl:8b-instruct`** : correct, mais garde le socle dans la description et les mots-clés.
- **`qwen3.5:9b`** : mots-clés hors sujet (« maison » pour le château, « art » pour le tonneau),
  tonneau en « mobilier ».
- **`qwen3.8:27b`** : met l'état `indetermine` à chaque fois et classe les objets en « jouet » ou
  « figurine » ; 5 × plus lent que `gemma4:26b`.

---

## 5. Le coût de la réflexion (« thinking »)

Même objet (goéland), réflexion active comme dans le pipeline actuel, comparée à `think: false`.

| Étape | Modèle | Réflexion active | `think: false` | Surcoût |
|---|---|---|---|---|
| VLM | `qwen3-vl:8b` | 204 s, 1440 tokens — **et un timeout > 15 min** | réponse vide | – |
| VLM | `qwen3.5:9b` | 132 s, 1888 tokens | 24 s, 112 tokens | × 5,5 |
| VLM | `gemma4:26b` | 109 s, 920 tokens | 13 s, 135 tokens | × 8,5 |
| LLM | `gemma4:26b` | 52 s, 1393 tokens | 11 s, 129 tokens | × 4,6 |
| LLM | `qwen3.5:9b` | 183 s, 3310 tokens, puis **réponse vide** (`done_reason = length`) | 19 s, 127 tokens | – |
| LLM | `qwen3.8:27b` | 82 s, 450 tokens | 57 s, 210 tokens | × 1,4 |

- Le texte de réflexion compte dans les tokens générés : 2 à 17 × plus de tokens pour **la même
  fiche** (relecture : aucune information en plus).
- Avec le contexte de 4096 tokens du serveur, la réflexion peut **remplir tout le contexte avant
  la réponse** : `qwen3.5:9b` rend alors un texte vide (c'est le cas `ReponseVide` du client).
- **Aujourd'hui, le pipeline n'envoie pas `think`** : l'étape LLM avec `gemma4:26b` réfléchit donc
  à chaque fiche et paie ce surcoût.

---

## 6. Embedding : la recherche

30 fiches, 20 requêtes, similarité cosinus, textes sans préfixe (comme le pipeline, D36).

| Modèle | Dim. | R@1 | R@3 | MRR | Marge cible / 1er intrus | Latence (1 texte) | 30 textes en un appel | Tokens / fiche |
|---|---|---|---|---|---|---|---|---|
| **`embeddinggemma`** *(actuel)* | 768 | 13/20 | 17/20 | 0,75 | **+0,054** | 69 ms | **1,7 s** | 37 |
| `qwen3-embedding:0.6b` | 1024 | 14/20 | 18/20 | 0,79 | +0,021 | 83 ms | 3,8 s | 42 |

- R@1 : la bonne fiche sort en premier ; R@3 : dans les 3 premières ; MRR : moyenne de 1/rang.
- **Égalité en pratique** : une seule requête d'écart sur 20.
- `embeddinggemma` **sépare mieux** la bonne fiche du premier intrus (marge 2,5 × plus grande), ce
  qui compte pour le seuil de 0,30 de la recherche (D36). Changer de modèle changerait l'échelle
  des scores, la dimension (`DIMENSION_EMBEDDING`) et obligerait à revectoriser toutes les fiches.
- Les deux ratent les mêmes pièges : *« fût cerclé de métal »* → le seau, *« wooden barrel »* → la
  caisse ou l'épée, *« tenue colorée de super-héros »*.
- `qwen3-embedding` est prévu pour une instruction devant la requête (`Instruct: … Query: …`), non
  testée ici : son score est peut-être sous-estimé.

---

## 7. Chargement à froid

Temps du premier appel quand le modèle n'est pas en mémoire (RAM, puisque pas de GPU) :

| `llama3.2:3b` | `qwen3-embedding` | `qwen3-vl:8b-instruct` | `qwen3.5:9b` | `embeddinggemma` | `gemma4:26b` | `qwen3.8:27b` |
|---|---|---|---|---|---|---|
| 1,9 s | 1,3 s | 5,4 s | 8,8 s | 10,6 s | 10,4 s | 18,5 s |

Avec un VLM et un LLM différents, le serveur doit garder deux modèles en mémoire ou les
recharger. Avec `gemma4:26b` pour les deux étapes, un seul modèle reste chargé.

---

## 8. Recommandation

| Étape | Aujourd'hui | Recommandé | Pourquoi |
|---|---|---|---|
| VLM | `qwen3-vl:8b-instruct` | **`gemma4:26b`**, `think: false` | 2 × plus rapide, 2,4 × moins de tokens d'image, reconnaît mieux et respecte la règle du socle |
| LLM | `gemma4:26b`, réflexion active | **`gemma4:26b`**, `think: false` | même modèle, 5 × plus rapide, même qualité |
| Embedding | `embeddinggemma` | **`embeddinggemma`** (inchangé) | qualité équivalente, meilleure marge, aucune revectorisation |

**Gain estimé pour un modèle 3D** (2 vues + fusion + embedding), d'après les temps médians ci-dessus :

| | VLM (× 2 vues) | LLM | Embedding | **Total** |
|---|---|---|---|---|
| Aujourd'hui | 2 × 23 s | ≈ 52 s | < 0,1 s | **≈ 98 s** |
| Recommandé | 2 × 11 s | ≈ 10 s | < 0,1 s | **≈ 32 s** (≈ 3 × plus rapide) |

**Appliqué le 17-12-2026 (D38)** :

1. `.env` et `.env.example` : `MODELE_VLM=gemma4:26b` et `MODELE_LLM=gemma4:26b`.
2. Les clients Ollama (`ClientOllama` et `AsyncClientOllama`, utilisé par l'indexation) envoient
   `"think": false` à chaque appel de `/api/chat`.
   Les modèles sans réflexion (`qwen3-vl:8b-instruct`, `llama3.2:3b`) l'acceptent sans effet
   (vérifié : HTTP 200).
3. Reste à faire : revalider sur tout le catalogue de test, les mesures ci-dessus portent sur
   3 objets. Les fiches déjà écrites l'ont été avec l'ancien VLM ; elles ne sont refaites que si
   leurs modèles sont indexés de nouveau.

---

## Annexe : reproduire les mesures

Le banc est un script jetable (hors dépôt) qui appelle directement `/api/chat` et `/api/embed`
avec les prompts et schémas du projet, et écrit une ligne JSON par appel : modèle, option
`think`, objet, `total_duration`, `prompt_eval_count`, `eval_count`, `eval_duration`,
`done_reason`, validité du schéma et modèles utilisés par d'autres clients pendant l'appel
(échéances `expires_at` de `/api/ps` qui changent).
