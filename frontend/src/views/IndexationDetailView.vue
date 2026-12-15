<script setup lang="ts">
import { ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { getImportation, type ImportationProgression } from '../services/galleryApi'
import './IndexationDetailView.css'

const route = useRoute()
const importation = ref<ImportationProgression | null>(null)
const loading = ref(true)
const error = ref('')

async function chargerImportation(id: string) {
  loading.value = true
  error.value = ''
  try {
    importation.value = await getImportation(id)
  } catch (cause) {
    importation.value = null
    error.value =
      cause instanceof Error ? cause.message : 'Impossible de charger cette importation.'
  } finally {
    loading.value = false
  }
}

watch(
  () => route.params.id,
  (id) => {
    if (typeof id === 'string') void chargerImportation(id)
  },
  { immediate: true },
)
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
            <span class="step-indicator" aria-hidden="true">
              {{ etape.statut === 'terminee' ? '✓' : etape.statut === 'en_attente' ? '◷' : '·' }}
            </span>
            <div>
              <strong>{{ etape.titre }}</strong>
              <span>
                {{
                  etape.statut === 'terminee'
                    ? 'Terminé'
                    : etape.statut === 'en_attente'
                      ? 'En attente'
                      : 'À venir'
                }}
              </span>
            </div>
          </li>
        </ol>

        <p class="indexation-notice" role="status">{{ importation.message }}</p>
        <p class="indexation-limitation">
          Le traitement Blender/Ollama des Lots A et B n’est pas encore lancé automatiquement depuis
          l’application.
        </p>

        <h2>Modèles détectés</h2>
        <ul class="indexation-files">
          <li v-for="fichier in importation.fichiers_modeles" :key="fichier">{{ fichier }}</li>
        </ul>
      </template>
    </section>
  </main>
</template>
