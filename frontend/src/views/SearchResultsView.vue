<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import ModelRender from '../components/ModelRender.vue'
import {
  deleteModel,
  exportModelsArchive,
  isRelevant,
  listModels,
  relevanceLabel,
  searchModels,
  type GalleryModel,
  type ModelExportEdit,
  updateModelMetadata,
} from '../services/galleryApi'
import './SearchResultsView.css'

const route = useRoute()
const router = useRouter()
const query = ref(typeof route.query.q === 'string' ? route.query.q : '')
const categorie = ref(typeof route.query.categorie === 'string' ? route.query.categorie : '')
const results = ref<GalleryModel[]>([])
const loading = ref(false)
const error = ref('')
const deletingId = ref('')
const showLessRelevant = ref(false)
const exportOpen = ref(false)
const exportLoading = ref(false)
const exporting = ref(false)
const exportError = ref('')
const exportModels = ref<ModelExportEdit[]>([])
const editingModelId = ref('')
const editName = ref('')
const editDescription = ref('')
const editError = ref('')
const savingModelId = ref('')
const hasQuery = computed(() => Boolean(query.value.trim()))
const exportValid = computed(
  () =>
    exportModels.value.length > 0 &&
    exportModels.value.every((model) => model.nom.trim() && model.description.trim()),
)

// L'API classe du meilleur au pire : les moins pertinents sont déjà à la fin.
const relevantResults = computed(() => results.value.filter(isRelevant))
const lessRelevantCount = computed(() => results.value.length - relevantResults.value.length)
const visibleResults = computed(() =>
  showLessRelevant.value ? results.value : relevantResults.value,
)
const toggleLabel = computed(() => {
  if (showLessRelevant.value) return 'Masquer les modèles moins pertinents'
  const pluriel = lessRelevantCount.value > 1 ? 's' : ''
  return `Voir ${lessRelevantCount.value} modèle${pluriel} moins pertinent${pluriel}`
})

/** Échappe les caractères HTML spéciaux avant tout affichage via v-html. */
function escapeHtml(value: string) {
  // La valeur est ensuite rendue avec v-html : échapper les deux côtés empêche l'injection HTML.
  return value
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#039;')
}

/**
 * Échappe d'abord le contenu, puis les termes avant de les utiliser comme regex.
 * Le surlignage ne peut ainsi ni interpréter du HTML fourni par l'API ni des
 * caractères de recherche comme des opérateurs d'expression régulière.
 */
function highlighted(value: string) {
  const escapedValue = escapeHtml(value)
  const terms = query.value
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .map((term) => escapeHtml(term).replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))

  if (!terms.length) return escapedValue
  return escapedValue.replace(new RegExp(`(${terms.join('|')})`, 'gi'), '<mark>$1</mark>')
}

/** Gère le cycle chargement/résultats/erreur pour chaque requête API. */
async function loadResults(value: string) {
  loading.value = true
  error.value = ''
  showLessRelevant.value = false
  if (value.trim()) exportOpen.value = false
  try {
    results.value = await searchModels(value, categorie.value)
  } catch (cause) {
    results.value = []
    error.value = cause instanceof Error ? cause.message : 'Impossible de charger les résultats.'
  } finally {
    loading.value = false
  }
}

async function ouvrirExport() {
  if (exportOpen.value) {
    exportOpen.value = false
    return
  }

  exportOpen.value = true
  exportLoading.value = true
  exportError.value = ''
  try {
    const models = await listModels()
    exportModels.value = models.map(({ id, title, description }) => ({
      id,
      nom: title,
      description,
    }))
  } catch (cause) {
    exportError.value =
      cause instanceof Error ? cause.message : 'Impossible de charger le catalogue complet.'
  } finally {
    exportLoading.value = false
  }
}

async function telechargerExport() {
  exporting.value = true
  exportError.value = ''
  try {
    const archive = await exportModelsArchive(exportModels.value)
    const url = URL.createObjectURL(archive)
    const lien = document.createElement('a')
    lien.href = url
    lien.download = 'modeles-renommes.zip'
    document.body.append(lien)
    lien.click()
    lien.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  } catch (cause) {
    exportError.value =
      cause instanceof Error ? cause.message : 'Impossible de préparer le ZIP des modèles.'
  } finally {
    exporting.value = false
  }
}

function commencerModification(model: GalleryModel) {
  editingModelId.value = model.id
  editName.value = model.title
  editDescription.value = model.description
  editError.value = ''
}

function annulerModification() {
  editingModelId.value = ''
  editError.value = ''
}

async function enregistrerModification(model: GalleryModel) {
  if (!editName.value.trim() || !editDescription.value.trim()) {
    editError.value = 'Le nom et la description sont obligatoires.'
    return
  }

  savingModelId.value = model.id
  editError.value = ''
  try {
    const updated = await updateModelMetadata(model.id, {
      nom: editName.value,
      description: editDescription.value,
    })
    results.value = results.value.map((result) =>
      result.id === updated.id ? { ...updated, score: result.score } : result,
    )
    exportModels.value = exportModels.value.map((item) =>
      item.id === updated.id
        ? { ...item, nom: updated.title, description: updated.description }
        : item,
    )
    editingModelId.value = ''
  } catch (cause) {
    editError.value =
      cause instanceof Error ? cause.message : 'Impossible d’enregistrer les modifications.'
  } finally {
    savingModelId.value = ''
  }
}

watch(
  () => [route.query.q, route.query.categorie],
  ([q, categorieUrl]) => {
    // L'URL est la source de vérité : navigation, rechargement et recherche restent synchronisés.
    query.value = typeof q === 'string' ? q : ''
    categorie.value = typeof categorieUrl === 'string' ? categorieUrl : ''
    void loadResults(query.value)
  },
  { immediate: true },
)

/** Met à jour l'URL ; le watcher déclenche ensuite le chargement correspondant. */
function search() {
  router.push({
    name: 'search',
    query: {
      q: query.value.trim(),
      categorie: categorie.value || undefined,
    },
  })
}

/** Vide la requête pour afficher tout le catalogue. */
function showCatalogue() {
  query.value = ''
  search()
}

/** Demande confirmation, supprime côté serveur puis retire la carte de la vue. */
async function removeModel(model: GalleryModel) {
  if (!window.confirm(`Supprimer « ${model.title} » ? Cette action est définitive.`)) return

  deletingId.value = model.id
  error.value = ''
  try {
    await deleteModel(model.id)
    results.value = results.value.filter((item) => item.id !== model.id)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Impossible de supprimer le modèle.'
  } finally {
    deletingId.value = ''
  }
}
</script>

<template>
  <main class="results-page">
    <div class="results-container">
      <div class="results-top">
        <div>
          <p class="eyebrow">CATALOGUE 3D</p>
          <h1 v-if="hasQuery">
            Résultats pour <em>« {{ query }} »</em>
          </h1>
          <h1 v-else>Tous les modèles</h1>
        </div>
        <form class="results-search" role="search" @submit.prevent="search">
          <span class="search-icon" aria-hidden="true">⌕</span>
          <input
            v-model="query"
            type="search"
            aria-label="Modifier la recherche"
            placeholder="Rechercher un modèle 3D..."
          />
          <select v-model="categorie" aria-label="Filtrer par catégorie">
            <option value="">Toutes les catégories</option>
            <option value="habitat">Habitat</option>
            <option value="mobilier">Mobilier</option>
            <option value="nature">Nature</option>
            <option value="vehicule">Véhicule</option>
            <option value="arme">Arme</option>
          </select>
          <button type="submit">Rechercher</button>
        </form>
      </div>

      <div class="results-meta">
        <span v-if="loading">Chargement des résultats...</span>
        <span v-else>
          {{ relevantResults.length }} modèle{{ relevantResults.length > 1 ? 's' : '' }} trouvé{{
            relevantResults.length > 1 ? 's' : ''
          }}
        </span>
        <span class="sort-label">Triés par pertinence <span aria-hidden="true">⌄</span></span>
      </div>

      <section v-if="!hasQuery && results.length" class="batch-export">
        <div class="batch-export-heading">
          <div>
            <h2>Exporter le catalogue</h2>
            <p>Modifiez les noms et descriptions, puis téléchargez tous les modèles dans un ZIP.</p>
          </div>
          <button type="button" class="batch-export-toggle" @click="ouvrirExport">
            {{ exportOpen ? 'Fermer' : 'Modifier et exporter' }}
          </button>
        </div>

        <div v-if="exportOpen" class="batch-export-editor">
          <p class="batch-export-note">
            Les changements faits ici ne modifient que le ZIP. Pour enregistrer une fiche, utilisez
            « Modifier » sur sa carte.
          </p>
          <p v-if="exportLoading" class="catalogue-status" role="status">
            Chargement de tous les modèles...
          </p>
          <template v-else>
            <div class="batch-export-list">
              <article v-for="model in exportModels" :key="model.id" class="batch-export-item">
                <label>
                  Nom du modèle
                  <input v-model="model.nom" type="text" maxlength="200" required />
                </label>
                <label>
                  Description
                  <textarea v-model="model.description" rows="3" required />
                </label>
              </article>
            </div>
            <button
              class="batch-export-download"
              type="button"
              :disabled="!exportValid || exporting"
              @click="telechargerExport"
            >
              {{
                exporting
                  ? 'Création du ZIP...'
                  : `Télécharger les ${exportModels.length} modèles (.zip)`
              }}
            </button>
          </template>
        </div>
        <p v-if="exportError" class="catalogue-status catalogue-error" role="alert">
          {{ exportError }}
        </p>
      </section>

      <p v-if="error" class="catalogue-status catalogue-error">{{ error }}</p>
      <template v-else-if="!loading">
        <div v-if="visibleResults.length" class="product-grid results-grid">
          <article
            v-for="product in visibleResults"
            :key="product.id"
            class="product-card"
            :class="{ 'less-relevant': !isRelevant(product) }"
          >
            <RouterLink
              class="result-model-link"
              :to="{ name: 'model-detail', params: { id: product.id } }"
            >
              <div class="product-image" :style="{ '--product-color': product.color }">
                <ModelRender
                  :model-id="product.id"
                  nom="vignette"
                  :alt="`Aperçu de ${product.title}`"
                >
                  <span>{{ product.emoji }}</span>
                </ModelRender>
                <small>{{ product.category }}</small>
              </div>
              <div class="product-info">
                <div>
                  <!-- Au-dessus du titre : sur une carte étroite, il n'y a pas la place à côté -->
                  <span
                    v-if="product.score !== undefined"
                    class="match-score"
                    :title="`Similarité : ${Math.round(product.score * 100)} %`"
                  >
                    {{ relevanceLabel(product.score) }}
                  </span>
                  <h2 v-html="highlighted(product.title)"></h2>
                  <p v-html="highlighted(product.excerpt || product.description)"></p>
                  <div class="tags">
                    <span v-for="tag in product.tags" :key="tag" v-html="highlighted(tag)"></span>
                  </div>
                </div>
              </div>
            </RouterLink>
            <form
              v-if="editingModelId === product.id"
              class="result-model-editor"
              @submit.prevent="enregistrerModification(product)"
            >
              <label>
                Nom
                <input v-model="editName" type="text" maxlength="200" required />
              </label>
              <label>
                Description
                <textarea v-model="editDescription" rows="3" required />
              </label>
              <p v-if="editError" class="result-edit-error" role="alert">{{ editError }}</p>
              <div class="result-edit-actions">
                <button type="submit" :disabled="savingModelId === product.id">
                  {{ savingModelId === product.id ? 'Enregistrement...' : 'Enregistrer' }}
                </button>
                <button
                  type="button"
                  :disabled="Boolean(savingModelId)"
                  @click="annulerModification"
                >
                  Annuler
                </button>
              </div>
            </form>
            <div class="result-card-actions">
              <button
                class="edit-model-button"
                type="button"
                :disabled="Boolean(savingModelId)"
                @click="commencerModification(product)"
              >
                Modifier
              </button>
              <button
                class="delete-model-button"
                type="button"
                :disabled="deletingId === product.id || savingModelId === product.id"
                @click="removeModel(product)"
              >
                {{ deletingId === product.id ? 'Suppression...' : 'Supprimer' }}
              </button>
            </div>
          </article>
        </div>
        <div v-else class="empty-state">
          <span class="empty-icon" aria-hidden="true">⌕</span>
          <h2>Aucun modèle trouvé</h2>
          <p>Essayez une autre description ou recherchez par catégorie, couleur ou objet.</p>
          <button type="button" @click="showCatalogue">Voir tous les modèles</button>
        </div>

        <button
          v-if="lessRelevantCount"
          class="less-relevant-toggle"
          type="button"
          :aria-expanded="showLessRelevant"
          @click="showLessRelevant = !showLessRelevant"
        >
          {{ toggleLabel }}
        </button>
      </template>
    </div>
  </main>
</template>
