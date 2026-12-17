<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView, useRouter } from 'vue-router'
import { listSharedUploads, type TeleversementPartage } from './services/galleryApi'

const router = useRouter()
const query = ref('')
const sharedUploads = ref<TeleversementPartage[]>([])
const sharedUploadError = ref('')
let sharedUploadsTimer: number | undefined

/** Ouvre les résultats seulement si la saisie contient un terme exploitable. */
function search() {
  const value = query.value.trim()
  if (value) {
    router.push({ name: 'search', query: { q: value } })
  }
}

function pourcentageEnvoi(televersement: TeleversementPartage) {
  if (televersement.statut === 'preparation') return 100
  if (televersement.octets_total <= 0) return 0
  return Math.min(100, Math.floor((televersement.octets_recus / televersement.octets_total) * 100))
}

async function actualiserTeleversements() {
  try {
    sharedUploads.value = await listSharedUploads()
    sharedUploadError.value = ''
  } catch (cause) {
    sharedUploadError.value =
      cause instanceof Error ? cause.message : 'Impossible d’actualiser les transferts.'
  } finally {
    sharedUploadsTimer = window.setTimeout(() => {
      void actualiserTeleversements()
    }, 1000)
  }
}

onMounted(() => {
  void actualiserTeleversements()
})

onBeforeUnmount(() => {
  if (sharedUploadsTimer !== undefined) window.clearTimeout(sharedUploadsTimer)
})
</script>

<template>
  <header class="site-header">
    <div class="header-content">
      <RouterLink class="brand" to="/">
        <span>Shape<span class="brand-accent">find</span></span>
      </RouterLink>

      <form class="header-search" role="search" @submit.prevent="search">
        <span class="search-icon" aria-hidden="true">⌕</span>
        <input
          v-model="query"
          type="search"
          placeholder="Rechercher un modèle 3D..."
          aria-label="Rechercher un modèle 3D"
        />
        <button type="submit">Rechercher</button>
      </form>

      <RouterLink class="add-model-mobile-link" to="/ajouter">
        <span aria-hidden="true">+</span> Ajouter
      </RouterLink>

      <nav aria-label="Navigation principale">
        <RouterLink to="/">Accueil</RouterLink>
        <RouterLink :to="{ name: 'search', query: { q: '' } }">Catalogue</RouterLink>
        <RouterLink to="/ajouter">Ajouter un modèle</RouterLink>
      </nav>
    </div>
  </header>

  <aside
    v-if="sharedUploads.length || sharedUploadError"
    class="shared-upload-panel"
    aria-label="État des transferts de modèles"
  >
    <p v-if="sharedUploadError" class="shared-upload-error" role="status">
      {{ sharedUploadError }}
    </p>
    <article
      v-for="upload in sharedUploads"
      :key="upload.id"
      class="shared-upload-item"
      :class="`shared-upload-${upload.statut}`"
      role="status"
      aria-live="polite"
    >
      <div class="shared-upload-heading">
        <span
          v-if="upload.statut === 'envoi'"
          class="shared-upload-spinner"
          aria-hidden="true"
        ></span>
        <strong>
          {{
            upload.statut === 'envoi'
              ? 'Un modèle est en cours d’envoi'
              : upload.statut === 'preparation'
                ? 'Fichiers reçus, préparation de l’import'
                : 'Un transfert de modèles a échoué'
          }}
        </strong>
        <span>{{ upload.nombre_fichiers }} fichier(s)</span>
        <span v-if="upload.statut !== 'echec'">{{ pourcentageEnvoi(upload) }} %</span>
      </div>
      <progress
        v-if="upload.statut !== 'echec'"
        class="shared-upload-progress"
        max="100"
        :value="pourcentageEnvoi(upload)"
        :aria-label="`Transfert de ${upload.nombre_fichiers} fichier(s)`"
      />
    </article>
  </aside>

  <RouterView />
</template>

<style scoped>
.shared-upload-panel {
  display: grid;
  gap: 8px;
  width: min(1120px, calc(100% - 48px));
  margin: 12px auto 0;
}

.shared-upload-item,
.shared-upload-error {
  padding: 10px 14px;
  border: 1px solid #dfe3f4;
  border-radius: 7px;
  color: #4a5060;
  background: #f7f8ff;
  font-size: 0.8rem;
}

.shared-upload-error,
.shared-upload-echec {
  border-color: #efcdd1;
  color: #9a4652;
  background: #fff6f6;
}

.shared-upload-heading {
  display: flex;
  align-items: center;
  gap: 10px;
}

.shared-upload-heading strong {
  color: #30374a;
}

.shared-upload-echec .shared-upload-heading strong {
  color: #9a4652;
}

.shared-upload-heading > span:last-child {
  margin-left: auto;
  color: #536cdb;
  font-weight: 700;
}

.shared-upload-echec .shared-upload-heading > span:last-child {
  color: #9a4652;
}

.shared-upload-spinner {
  width: 15px;
  height: 15px;
  flex: 0 0 15px;
  border: 2px solid #536cdb40;
  border-top-color: #536cdb;
  border-radius: 50%;
  animation: shared-upload-rotation 750ms linear infinite;
}

.shared-upload-progress {
  display: block;
  width: 100%;
  height: 5px;
  margin-top: 7px;
  accent-color: #536cdb;
}

@keyframes shared-upload-rotation {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 650px) {
  .shared-upload-panel {
    width: calc(100% - 30px);
  }

  .shared-upload-heading {
    flex-wrap: wrap;
    gap: 7px;
  }

  .shared-upload-heading > span:last-child {
    margin-left: auto;
  }
}

@media (prefers-reduced-motion: reduce) {
  .shared-upload-spinner {
    animation-duration: 1500ms;
  }
}
</style>
