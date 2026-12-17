<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getImportation, type ImportationProgression } from '../services/galleryApi'
import './IndexationDetailView.css'

const route = useRoute()
const importation = ref<ImportationProgression | null>(null)
const loading = ref(true)
const error = ref('')
let requestGeneration = 0
let pollingTimer: number | undefined

function arreterActualisation() {
  if (pollingTimer !== undefined) {
    window.clearTimeout(pollingTimer)
    pollingTimer = undefined
  }
}

async function chargerImportation(id: string, generation: number) {
  error.value = ''
  try {
    const resultat = await getImportation(id)
    if (generation !== requestGeneration) return
    importation.value = resultat
    if (resultat.statut === 'en_attente_traitement' || resultat.statut === 'en_cours') {
      pollingTimer = window.setTimeout(() => {
        void chargerImportation(id, generation)
      }, 2500)
    } else {
      arreterActualisation()
    }
  } catch (cause) {
    if (generation !== requestGeneration) return
    error.value =
      cause instanceof Error ? cause.message : 'Impossible de charger cette importation.'
  } finally {
    if (generation === requestGeneration) loading.value = false
  }
}

watch(
  () => route.params.id,
  (id) => {
    requestGeneration += 1
    arreterActualisation()
    importation.value = null
    error.value = ''
    loading.value = true
    if (typeof id === 'string') void chargerImportation(id, requestGeneration)
  },
  { immediate: true },
)

onBeforeUnmount(() => {
  requestGeneration += 1
  arreterActualisation()
})

function formaterDuree(dureeMs: number) {
  if (dureeMs < 1000) return `${dureeMs} ms`
  return `${(dureeMs / 1000).toLocaleString('fr-FR', { maximumFractionDigits: 2 })} s`
}
</script>

<template>
  <main class="indexation-page">
    <section class="indexation-card">
      <RouterLink class="indexation-back" to="/">← Retour à l’accueil</RouterLink>
      <p class="eyebrow">SUIVI DE L’IMPORTATION</p>
      <h1>Avancement du traitement</h1>

      <p v-if="loading" class="indexation-message">Chargement de l’avancement...</p>
      <p v-else-if="error" class="indexation-message indexation-error" role="alert">
        {{ error }}
      </p>
      <template v-else-if="importation">
        <p class="indexation-summary">
          {{ importation.nombre_modeles }} modèle(s) reçu(s) le
          {{ new Date(importation.date_creation).toLocaleString('fr-FR') }}.
        </p>

        <ol class="indexation-steps">
          <li v-for="etape in importation.etapes" :key="etape.id" :class="`step-${etape.statut}`">
            <span
              class="step-indicator"
              :class="{ 'step-indicator-running': etape.statut === 'en_cours' }"
              aria-hidden="true"
            >
              {{
                etape.statut === 'terminee'
                  ? '✓'
                  : etape.statut === 'en_attente' || etape.statut === 'en_cours'
                    ? '◷'
                    : '·'
              }}
            </span>
            <div class="step-content">
              <div class="step-heading">
                <strong>{{ etape.titre }}</strong>
                <span>
                  {{
                    etape.statut === 'terminee'
                      ? 'Terminé'
                      : etape.statut === 'en_attente'
                        ? 'En attente'
                        : etape.statut === 'en_cours'
                          ? 'En cours'
                          : etape.statut === 'echec'
                            ? 'Échec'
                            : 'À venir'
                  }}
                </span>
              </div>
              <div class="step-metrics">
                <span v-if="etape.nombre_modeles_total">
                  {{ etape.nombre_modeles_termines }}/{{ etape.nombre_modeles_total }} modèle(s)
                </span>
                <span v-if="etape.duree_ms !== null">
                  Temps : {{ formaterDuree(etape.duree_ms) }}
                </span>
                <span v-if="etape.tokens_total !== null">
                  Tokens : {{ etape.tokens_entree }} entrée · {{ etape.tokens_sortie }} sortie ·
                  {{ etape.tokens_total }} total
                </span>
                <span
                  v-else-if="etape.id === 'lot-a' || etape.id === 'lot-c' || etape.id === 'import'"
                >
                  Pas d’appel IA
                </span>
                <span v-else-if="etape.statut === 'terminee' || etape.statut === 'echec'">
                  Compteurs de tokens indisponibles
                </span>
              </div>
            </div>
          </li>
        </ol>

        <p class="indexation-notice" role="status">{{ importation.message }}</p>
        <p class="indexation-limitation">
          Le traitement des Lots A et B est assuré automatiquement par le service d’indexation.
        </p>

        <h2>Modèles détectés</h2>
        <ul class="indexation-files">
          <li v-for="fichier in importation.fichiers_modeles" :key="fichier">{{ fichier }}</li>
        </ul>
      </template>
    </section>
  </main>
</template>
