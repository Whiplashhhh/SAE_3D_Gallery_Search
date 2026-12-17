<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  deleteImportation,
  getImportation,
  listImportations,
  listModels,
  type GalleryModel,
  type ImportationProgression,
} from '../services/galleryApi'
import ModelRender from '../components/ModelRender.vue'

const router = useRouter()
const query = ref('')
const products = ref<GalleryModel[]>([])
const loading = ref(true)
const error = ref('')
const importations = ref<ImportationProgression[]>([])
const importationsError = ref('')
const suppressionError = ref('')
const suppressionEnCours = ref('')
const suppressionNotice = ref('')
let suppressionTimer: number | undefined

function libelleStatutImportation(importation: ImportationProgression) {
  const libelles: Record<ImportationProgression['statut'], string> = {
    en_attente_traitement: 'En attente',
    en_cours: 'Indexation en cours',
    terminee: 'Terminée',
    echec: 'Échec',
    suppression_terminee: 'Supprimée',
  }
  if (importation.suppression_demandee) return 'Suppression demandée'
  return libelles[importation.statut]
}

async function supprimerLot(importation: ImportationProgression) {
  if (
    !window.confirm(
      'Supprimer cette importation, y compris les modèles déjà indexés et leurs fichiers source ?',
    )
  ) {
    return
  }

  suppressionEnCours.value = importation.id
  suppressionError.value = ''
  suppressionNotice.value = ''
  try {
    const resultat = await deleteImportation(importation.id)
    remplacerImportation(resultat)
    suppressionNotice.value = resultat.message
    programmerSuiviSuppressions()
  } catch (cause) {
    suppressionError.value =
      cause instanceof Error ? cause.message : 'Impossible de supprimer cette importation.'
  } finally {
    suppressionEnCours.value = ''
  }
}

function remplacerImportation(resultat: ImportationProgression) {
  importations.value = importations.value.map((importation) =>
    importation.id === resultat.id ? resultat : importation,
  )
}

function programmerSuiviSuppressions() {
  if (suppressionTimer !== undefined) return
  suppressionTimer = window.setTimeout(() => {
    suppressionTimer = undefined
    void actualiserSuppressions()
  }, 2500)
}

async function actualiserSuppressions() {
  const suppressions = importations.value.filter((importation) => importation.suppression_demandee)
  await Promise.all(
    suppressions.map(async (importation) => {
      try {
        const resultat = await getImportation(importation.id)
        if (resultat.statut === 'suppression_terminee') {
          importations.value = importations.value.filter((lot) => lot.id !== resultat.id)
          suppressionNotice.value = resultat.message
        } else {
          remplacerImportation(resultat)
        }
      } catch (cause) {
        suppressionError.value =
          cause instanceof Error
            ? cause.message
            : 'Impossible d’actualiser la suppression de cette importation.'
      }
    }),
  )
  if (importations.value.some((importation) => importation.suppression_demandee)) {
    programmerSuiviSuppressions()
  }
}

onMounted(async () => {
  // La page d'accueil n'affiche qu'un aperçu ; le catalogue complet reste accessible via la recherche.
  try {
    products.value = (await listModels())
      .filter((model) => model.dateCreated)
      .sort((left, right) => Date.parse(right.dateCreated) - Date.parse(left.dateCreated))
      .slice(0, 3)
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : 'Impossible de charger les modèles.'
  } finally {
    loading.value = false
  }

  try {
    importations.value = await listImportations()
    if (importations.value.some((importation) => importation.suppression_demandee)) {
      programmerSuiviSuppressions()
    }
  } catch (cause) {
    importationsError.value =
      cause instanceof Error ? cause.message : 'Impossible de charger les importations.'
  }
})

onBeforeUnmount(() => {
  if (suppressionTimer !== undefined) {
    window.clearTimeout(suppressionTimer)
  }
})

/** Transmet la recherche à la page dédiée via le paramètre d'URL ``q``. */
function search() {
  const value = query.value.trim()
  if (value) {
    router.push({ name: 'search', query: { q: value } })
  }
}
</script>

<template>
  <main class="home-page">
    <section class="hero">
      <div class="hero-content">
        <div class="hero-copy">
          <p class="eyebrow">GALERIE DE MODÈLES 3D</p>
          <h1>Trouvez le modèle<br /><em>qui vous inspire.</em></h1>
          <p class="hero-text">
            Décrivez ce que vous cherchez, en quelques mots. Notre collection de modèles 3D est là
            pour donner vie à vos idées.
          </p>
          <form class="hero-search" role="search" @submit.prevent="search">
            <span class="search-icon" aria-hidden="true">⌕</span>
            <input
              v-model="query"
              type="search"
              placeholder="Ex. chaise de bureau rouge"
              aria-label="Décrire le modèle à rechercher"
            />
            <button type="submit">Rechercher <span aria-hidden="true">→</span></button>
          </form>
          <p class="suggestion">
            Essayez : <button @click="query = 'chaise'">chaise</button> ·
            <button @click="query = 'maison'">maison</button> ·
            <button @click="query = 'voiture'">voiture</button>
          </p>
        </div>
        <div class="hero-art" aria-hidden="true">
          <div class="orb orb-large"></div>
          <div class="orb orb-small"></div>
          <div class="cube">◈</div>
        </div>
      </div>
    </section>

    <section v-if="importations.length || importationsError" class="importations-section">
      <div class="section-heading">
        <div>
          <p class="eyebrow">SUIVI</p>
          <h2>Importations récentes</h2>
        </div>
      </div>
      <p v-if="importationsError" class="catalogue-status catalogue-error">
        {{ importationsError }}
      </p>
      <p v-if="suppressionNotice" class="catalogue-status" role="status">
        {{ suppressionNotice }}
      </p>
      <p v-if="suppressionError" class="catalogue-status catalogue-error" role="alert">
        {{ suppressionError }}
      </p>
      <div v-if="!importationsError" class="importations-list">
        <article
          v-for="importation in importations"
          :key="importation.id"
          class="importation-card"
        >
          <RouterLink
            class="importation-card-main"
            :to="{ name: 'indexation-detail', params: { id: importation.id } }"
          >
            <div>
              <strong>{{ importation.nombre_modeles }} modèle(s) importé(s)</strong>
              <p>{{ importation.message }}</p>
            </div>
            <span class="importation-status" :class="`status-${importation.statut}`">
              {{ libelleStatutImportation(importation) }}
            </span>
            <span class="importation-card-link">Voir le détail →</span>
          </RouterLink>
          <button
            type="button"
            class="importation-delete"
            :disabled="Boolean(suppressionEnCours) || importation.suppression_demandee"
            @click="supprimerLot(importation)"
          >
            {{
              suppressionEnCours === importation.id || importation.suppression_demandee
                ? 'Suppression…'
                : 'Supprimer'
            }}
          </button>
        </article>
      </div>
    </section>

    <section id="catalogue" class="featured-section">
      <div class="section-heading">
        <div>
          <p class="eyebrow">RÉCEMMENT INDEXÉS</p>
          <h2>Derniers modèles importés</h2>
        </div>
        <RouterLink class="text-link" :to="{ name: 'search', query: { q: '' } }">
          Voir le catalogue <span aria-hidden="true">→</span>
        </RouterLink>
      </div>
      <p v-if="loading" class="catalogue-status">Chargement des modèles...</p>
      <p v-else-if="error" class="catalogue-status catalogue-error">{{ error }}</p>
      <div v-else-if="products.length" class="product-grid">
        <RouterLink
          v-for="product in products"
          :key="product.id"
          class="product-card home-model-link"
          :to="{ name: 'model-detail', params: { id: product.id } }"
        >
          <div class="product-image" :style="{ '--product-color': product.color }">
            <ModelRender :model-id="product.id" nom="vignette" :alt="`Aperçu de ${product.title}`">
              <span>{{ product.emoji }}</span>
            </ModelRender>
            <small>{{ product.category }}</small>
          </div>
          <div class="product-info">
            <div>
              <h3>{{ product.title }}</h3>
              <p>{{ product.description }}</p>
            </div>
          </div>
        </RouterLink>
      </div>
      <p v-else class="catalogue-status">Aucun modèle récemment importé.</p>
    </section>
  </main>
</template>
