<script setup lang="ts">
import { computed, defineAsyncComponent, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { uploadModels } from '../services/galleryApi'
import './AddModelView.css'

const ModelViewer = defineAsyncComponent(() => import('../components/ModelViewer.vue'))

const modelFormats = ['.obj', '.gltf', '.glb', '.stl', '.fbx']
const archiveFormats = ['.zip']
const acceptedResourceFormats = [
  '.bin',
  '.mtl',
  '.png',
  '.jpg',
  '.jpeg',
  '.tga',
  '.tif',
  '.tiff',
  '.bmp',
  '.exr',
  '.webp',
]
const acceptedFormats = [...modelFormats, ...archiveFormats, ...acceptedResourceFormats]
const previewFormats = ['.obj', '.gltf', '.glb', '.stl', '.fbx']
const maxModelFileBytes = 50 * 1024 * 1024
const maxArchiveFileBytes = 200 * 1024 * 1024
const maxImportBytes = 200 * 1024 * 1024
const selectedFiles = ref<File[]>([])
const uploading = ref(false)
const uploadProgress = ref<number | null>(null)
const uploaded = ref(false)
const dragging = ref(false)
const error = ref('')
const success = ref('')
const warning = ref('')

const modelFiles = computed(() =>
  selectedFiles.value.filter((file) =>
    modelFormats.includes(`.${file.name.split('.').pop()?.toLocaleLowerCase()}`),
  ),
)
const selectedFile = computed(
  () =>
    modelFiles.value.find((file) =>
      previewFormats.includes(`.${file.name.split('.').pop()?.toLocaleLowerCase()}`),
    ) || null,
)
const hasModelOrArchive = computed(() =>
  selectedFiles.value.some((file) => {
    const extension = `.${file.name.split('.').pop()?.toLocaleLowerCase()}`
    return modelFormats.includes(extension) || archiveFormats.includes(extension)
  }),
)
const supportingFiles = computed(() =>
  selectedFiles.value.filter((file) => file !== selectedFile.value),
)
const fileLabel = computed(() =>
  selectedFiles.value.length
    ? `${selectedFiles.value.length} fichier(s) sélectionné(s)`
    : 'Choisir des fichiers 3D ou une archive ZIP',
)
const selectedFolders = computed(() => {
  const counts = new Map<string, number>()
  for (const file of selectedFiles.value) {
    const chemin = file.webkitRelativePath
    const separateur = chemin.indexOf('/')
    if (separateur < 1) continue
    const dossier = chemin.slice(0, separateur)
    counts.set(dossier, (counts.get(dossier) || 0) + 1)
  }
  return Array.from(counts, ([nom, nombreFichiers]) => ({ nom, nombreFichiers }))
})
const importationCreee = ref('')

function cleFichierSelectionne(file: File) {
  return (file.webkitRelativePath || file.name).toLocaleLowerCase()
}

function extensionFichier(file: File) {
  return `.${file.name.split('.').pop()?.toLocaleLowerCase()}`
}

function messageFichiersIgnores(fichiers: string[]) {
  if (!fichiers.length) return ''
  const exemples = fichiers.slice(0, 3).join(' · ')
  const reste = fichiers.length > 3 ? ` · et ${fichiers.length - 3} autre(s)` : ''
  return `${fichiers.length} fichier(s) ignoré(s) : ${exemples}${reste}`
}

function setSelectedFiles(files: File[]) {
  error.value = ''
  success.value = ''
  const fichiersIgnores: string[] = []

  const cheminsDejaSelectionnes = new Set(selectedFiles.value.map(cleFichierSelectionne))
  const candidats: File[] = []
  for (const file of files) {
    const extension = extensionFichier(file)
    if (!acceptedFormats.includes(extension)) {
      fichiersIgnores.push(`${file.name} : format non pris en charge`)
      continue
    }

    const limiteFichier = archiveFormats.includes(extension)
      ? maxArchiveFileBytes
      : maxModelFileBytes
    if (file.size > limiteFichier) {
      const limiteMio = Math.round(limiteFichier / (1024 * 1024))
      fichiersIgnores.push(`${file.name} : dépasse la limite de ${limiteMio} Mio`)
      continue
    }

    const chemin = cleFichierSelectionne(file)
    if (cheminsDejaSelectionnes.has(chemin)) {
      fichiersIgnores.push(`${file.name} : déjà sélectionné`)
      continue
    }
    cheminsDejaSelectionnes.add(chemin)
    candidats.push(file)
  }

  const nouveauxFichiers: File[] = []
  let tailleSelection = selectedFiles.value.reduce((taille, file) => taille + file.size, 0)
  for (const file of candidats) {
    if (tailleSelection + file.size > maxImportBytes) {
      fichiersIgnores.push(`${file.name} : le lot dépasserait la limite de 200 Mio`)
      continue
    }
    nouveauxFichiers.push(file)
    tailleSelection += file.size
  }

  const selectionComplete = [...selectedFiles.value, ...nouveauxFichiers]
  const contientModele = selectionComplete.some((file) => {
    const extension = `.${file.name.split('.').pop()?.toLocaleLowerCase()}`
    return modelFormats.includes(extension) || archiveFormats.includes(extension)
  })
  if (!contientModele) {
    warning.value = messageFichiersIgnores(fichiersIgnores)
    error.value = nouveauxFichiers.length
      ? 'Ajoutez au moins un modèle 3D ou une archive ZIP avec les fichiers sélectionnés.'
      : 'Aucun nouveau fichier admissible à ajouter. Les fichiers déjà sélectionnés sont conservés.'
    return
  }

  if (!nouveauxFichiers.length) {
    warning.value = messageFichiersIgnores(fichiersIgnores)
    if (!warning.value) {
      error.value = 'Aucun nouveau fichier à ajouter.'
    }
    return
  }

  selectedFiles.value = selectionComplete
  warning.value = messageFichiersIgnores(fichiersIgnores)
  uploaded.value = false
  importationCreee.value = ''
}

function handleSelection(event: Event) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files || [])
  if (files.length) setSelectedFiles(files)
  input.value = ''
}

function handleDrop(event: DragEvent) {
  dragging.value = false
  if (event.dataTransfer?.files.length) {
    setSelectedFiles(Array.from(event.dataTransfer.files))
  }
}

function removeSelectedFile(index: number) {
  selectedFiles.value = selectedFiles.value.filter((_, fileIndex) => fileIndex !== index)
  uploaded.value = false
  success.value = ''
  warning.value = ''
  error.value =
    selectedFiles.value.length && !hasModelOrArchive.value
      ? 'Gardez au moins un modèle 3D ou une archive ZIP dans la sélection.'
      : ''
}

function removeSelectedFolder(nomDossier: string) {
  selectedFiles.value = selectedFiles.value.filter(
    (file) =>
      file.webkitRelativePath !== nomDossier &&
      !file.webkitRelativePath.startsWith(`${nomDossier}/`),
  )
  uploaded.value = false
  success.value = ''
  warning.value = ''
  importationCreee.value = ''
  error.value =
    selectedFiles.value.length && !hasModelOrArchive.value
      ? 'Gardez au moins un modèle 3D ou une archive ZIP dans la sélection.'
      : ''
}

/**
 * Envoie le lot : l'indexeur rend (Lot A) et décrit (Lot B) chaque modèle, puis l'API
 * l'indexe (Lot C) dès que sa fiche existe.
 */
async function submit() {
  if (!selectedFiles.value.length) {
    error.value = 'Sélectionnez au moins un fichier.'
    return
  }

  uploading.value = true
  uploadProgress.value = 0
  error.value = ''
  success.value = ''
  importationCreee.value = ''
  try {
    const resultat = await uploadModels(selectedFiles.value, (percentage) => {
      uploadProgress.value = percentage
    })
    importationCreee.value = resultat.importation.id
    success.value = `${resultat.modeles.length} modèle(s) reçu(s). Consultez le détail pour voir les prochaines étapes.`
    warning.value = messageFichiersIgnores(resultat.fichiers_ignores || [])
    uploaded.value = true
  } catch (cause) {
    error.value = cause instanceof Error ? cause.message : "Impossible d'ajouter le modèle."
  } finally {
    uploading.value = false
    uploadProgress.value = null
  }
}
</script>

<template>
  <main class="add-model-page">
    <section class="add-model-card">
      <div class="add-model-intro">
        <p class="eyebrow">NOUVEAU MODÈLE</p>
        <h1>Ajoutez un modèle <em>à la galerie.</em></h1>
        <p>
          Importez un fichier 3D pour le transmettre au pipeline de la galerie. Le fichier sera
          ensuite traité par les Lots A et B avant de devenir recherchable.
        </p>
      </div>

      <form class="upload-form" @submit.prevent="submit">
        <label
          class="drop-zone"
          :class="{ 'drop-zone-active': dragging }"
          for="model-file"
          @dragover.prevent="dragging = true"
          @dragleave.prevent="dragging = false"
          @drop.prevent="handleDrop"
        >
          <span class="upload-icon" aria-hidden="true">↥</span>
          <strong>{{ fileLabel }}</strong>
          <small>
            Déposez vos fichiers ou cliquez ici · OBJ, GLTF, GLB, STL, FBX ou ZIP · 50 Mio par
            fichier (ZIP : 200 Mio), 200 Mio par lot. Les fichiers hors limites sont ignorés, les
            autres restent sélectionnés.
          </small>
          <small v-if="selectedFiles.length">
            {{ modelFiles.length }} modèle(s) détecté(s),
            {{ selectedFiles.length - modelFiles.length }} ressource(s) ou archive(s)
          </small>
          <input
            id="model-file"
            type="file"
            :accept="acceptedFormats.join(',')"
            multiple
            @change="handleSelection"
          />
        </label>
        <label class="folder-picker" for="model-folder">Ou choisir un dossier complet</label>
        <input
          id="model-folder"
          class="folder-picker-input"
          type="file"
          :accept="acceptedFormats.join(',')"
          webkitdirectory
          directory
          multiple
          @change="handleSelection"
        />

        <ul
          v-if="selectedFolders.length"
          class="selected-file-list"
          aria-label="Dossiers sélectionnés"
        >
          <li v-for="folder in selectedFolders" :key="folder.nom">
            <span class="selected-file-name">
              {{ folder.nom }} ({{ folder.nombreFichiers }} fichier(s))
            </span>
            <button
              class="remove-selected-file"
              type="button"
              :aria-label="`Retirer le dossier ${folder.nom}`"
              :disabled="uploading || uploaded"
              @click="removeSelectedFolder(folder.nom)"
            >
              Retirer le dossier
            </button>
          </li>
        </ul>

        <ul
          v-if="selectedFiles.length"
          class="selected-file-list"
          aria-label="Fichiers sélectionnés"
        >
          <li
            v-for="(file, index) in selectedFiles"
            :key="`${file.webkitRelativePath || file.name}-${index}`"
          >
            <span class="selected-file-name" :title="file.webkitRelativePath || file.name">
              {{ file.webkitRelativePath || file.name }}
            </span>
            <button
              v-if="!uploaded"
              class="remove-selected-file"
              type="button"
              :aria-label="`Retirer ${file.webkitRelativePath || file.name} de la sélection`"
              :disabled="uploading"
              @click="removeSelectedFile(index)"
            >
              Retirer
            </button>
          </li>
        </ul>

        <button
          class="upload-button"
          type="submit"
          :disabled="uploading || uploaded || !hasModelOrArchive"
        >
          <span v-if="uploading" class="upload-spinner" aria-hidden="true"></span>
          <span>{{
            uploading
              ? 'Vérification et import en cours...'
              : uploaded
                ? 'Import terminé'
                : 'Importer le lot'
          }}</span>
        </button>

        <p v-if="error" class="upload-message upload-error" role="alert">{{ error }}</p>
        <p v-if="warning" class="upload-message upload-warning" role="status">{{ warning }}</p>
        <p v-if="success" class="upload-message upload-success" role="status" aria-live="polite">
          {{ success }}
        </p>
        <RouterLink
          v-if="importationCreee"
          class="importation-link"
          :to="{ name: 'indexation-detail', params: { id: importationCreee } }"
        >
          Voir l’avancement de cette importation
        </RouterLink>
      </form>

      <section v-if="selectedFile" class="preview-section" aria-labelledby="preview-heading">
        <div class="preview-heading">
          <div>
            <p class="eyebrow">APERÇU LOCAL</p>
            <h2 id="preview-heading">{{ selectedFile.name }}</h2>
          </div>
          <span>Le fichier reste visible même si son envoi ou son traitement échoue.</span>
        </div>
        <ModelViewer :file="selectedFile" :resources="supportingFiles" />
        <p class="resource-note">
          Les fichiers sélectionnés ensemble sont envoyés en conservant leur arborescence. Les ZIP
          sont vérifiés et chaque modèle détecté est importé séparément.
        </p>
      </section>
      <p v-else-if="modelFiles.length" class="resource-note">
        L’aperçu local n’est pas disponible pour ce format, mais l’import reste possible.
      </p>

      <div class="pipeline-note">
        <span aria-hidden="true">i</span>
        <p>
          L’import sauvegarde le fichier, mais ne crée pas de fiche sémantique. Le modèle apparaîtra
          dans la recherche après son traitement par les Lots A et B et son indexation ChromaDB.
        </p>
      </div>
      <p v-if="uploading" class="upload-progress" role="status" aria-live="polite">
        {{
          uploadProgress === 100
            ? 'Envoi terminé, vérification du lot en cours...'
            : uploadProgress === null
              ? 'Envoi des fichiers en cours...'
              : `Envoi des fichiers : ${uploadProgress} %`
        }}
      </p>
      <progress
        v-if="uploading && uploadProgress !== null"
        class="upload-progress-bar"
        max="100"
        :value="uploadProgress"
        aria-label="Progression du transfert des fichiers"
      />
    </section>
  </main>
</template>
