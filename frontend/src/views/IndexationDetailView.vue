<script setup lang="ts">
import { computed, defineAsyncComponent, onBeforeUnmount, reactive, ref, watch } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import {
  deleteImportation,
  enregistrerDescriptionManuelle,
  getImportedModelFile,
  getImportation,
  importedModelResourceBaseUrl,
  relancerAnalyseApprofondie,
  type DescriptionManuelle,
  type ImportationProgression,
} from '../services/galleryApi'
import './IndexationDetailView.css'

const ModelViewer = defineAsyncComponent(() => import('../components/ModelViewer.vue'))
const route = useRoute()
const importation = ref<ImportationProgression | null>(null)
const loading = ref(true)
const error = ref('')
const actionError = ref('')
const actionEnCours = ref('')
const suppressionEnCours = ref(false)
const formulaireModele = ref('')
const formulaire = reactive<DescriptionManuelle>({
  titre: '',
  description: '',
  categorie: '',
  mots_cles: [],
  etat: 'indetermine',
})
const motsClesSaisis = ref('')
const modelPreviewFiles = ref<Record<string, File>>({})
const modelPreviewLoading = ref<Record<string, boolean>>({})
const modelPreviewErrors = ref<Record<string, string>>({})
let requestGeneration = 0
let pollingTimer: number | undefined

const erreursRecuperables = computed(() => {
  const suivi = importation.value
  const etapes = suivi?.etapes ?? []
  return etapes.flatMap((etape) =>
    Object.entries(etape.codes_erreur)
      .filter(
        ([, code]) =>
          (etape.id === 'lot-b-vlm' &&
            (code === 'description_vlm_impossible' || code === 'modele_non_identifiable')) ||
          (etape.id === 'lot-b-llm' && code === 'erreur_technique'),
      )
      .map(([id, code]) => ({
        id,
        code,
        etape: etape.id,
        analyseFaite: suivi?.analyses_approfondies_effectuees.includes(id) ?? false,
        actionEnCours: suivi?.actions_en_cours.includes(id) ?? false,
      })),
  )
})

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
    modelPreviewFiles.value = {}
    modelPreviewLoading.value = {}
    modelPreviewErrors.value = {}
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

async function chargerApercuModele(id: string) {
  const importationId = importation.value?.id
  if (
    !importationId ||
    modelPreviewFiles.value[id] ||
    modelPreviewLoading.value[id]
  ) {
    return
  }

  modelPreviewLoading.value[id] = true
  modelPreviewErrors.value[id] = ''
  try {
    const fichier = await getImportedModelFile(importationId, id)
    if (importation.value?.id === importationId) modelPreviewFiles.value[id] = fichier
  } catch (cause) {
    if (importation.value?.id === importationId) {
      modelPreviewErrors.value[id] =
        cause instanceof Error ? cause.message : 'Impossible de charger le modèle 3D.'
    }
  } finally {
    modelPreviewLoading.value[id] = false
  }
}

function ouvrirFormulaire(id: string) {
  formulaireModele.value = id
  actionError.value = ''
  Object.assign(formulaire, {
    titre: '',
    description: '',
    categorie: '',
    mots_cles: [],
    etat: 'indetermine',
  })
  motsClesSaisis.value = ''
  void chargerApercuModele(id)
}

async function relancerAnalyse(id: string) {
  if (!importation.value) return
  actionEnCours.value = id
  actionError.value = ''
  try {
    const resultat = await relancerAnalyseApprofondie(importation.value.id, id)
    importation.value = resultat
    formulaireModele.value = ''
    arreterActualisation()
    void chargerImportation(resultat.id, requestGeneration)
  } catch (cause) {
    actionError.value =
      cause instanceof Error ? cause.message : 'Impossible de relancer cette analyse.'
  } finally {
    actionEnCours.value = ''
  }
}

async function soumettreDescription(id: string) {
  if (!importation.value) return
  formulaire.mots_cles = motsClesSaisis.value
    .split(',')
    .map((motCle) => motCle.trim())
    .filter(Boolean)
  actionEnCours.value = id
  actionError.value = ''
  try {
    importation.value = await enregistrerDescriptionManuelle(
      importation.value.id,
      id,
      formulaire,
    )
    formulaireModele.value = ''
  } catch (cause) {
    actionError.value =
      cause instanceof Error ? cause.message : 'Impossible d’enregistrer cette description.'
  } finally {
    actionEnCours.value = ''
  }
}

async function supprimerImportation() {
  if (!importation.value || suppressionEnCours.value) return
  if (
    !window.confirm(
      'Supprimer cette importation, y compris les modèles déjà indexés et leurs fichiers source ?',
    )
  ) {
    return
  }

  suppressionEnCours.value = true
  actionError.value = ''
  try {
    const resultat = await deleteImportation(importation.value.id)
    importation.value = resultat
    arreterActualisation()
    void chargerImportation(resultat.id, requestGeneration)
  } catch (cause) {
    actionError.value =
      cause instanceof Error ? cause.message : 'Impossible de supprimer cette importation.'
  } finally {
    suppressionEnCours.value = false
  }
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
        <div class="importation-actions">
          <button
            v-if="!importation.suppression_demandee && importation.statut !== 'suppression_terminee'"
            type="button"
            class="importation-delete"
            :disabled="suppressionEnCours"
            @click="supprimerImportation"
          >
            {{ suppressionEnCours ? 'Suppression…' : 'Supprimer cette importation' }}
          </button>
          <span v-if="importation.suppression_demandee" role="status">
            Suppression demandée; nettoyage après l’opération active.
          </span>
        </div>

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

        <section
          v-if="erreursRecuperables.length && !importation.suppression_demandee"
          class="recovery-section"
          aria-labelledby="recovery-title"
        >
          <h2 id="recovery-title">Modèles à compléter</h2>
          <p>
            Le traitement automatique n’a pas abouti pour ces modèles. Vous pouvez relancer l’analyse
            avec quatre vues ou saisir leur fiche vous-même.
          </p>
          <article
            v-for="{ id, code, etape, analyseFaite, actionEnCours: repriseEnCours } in erreursRecuperables"
            :key="id"
            class="recovery-model"
          >
            <div class="recovery-model-heading">
              <strong>{{ importation.fichiers_par_modele[id] || id }}</strong>
              <span>
                {{
                  etape === 'lot-b-llm'
                    ? 'Échec de la synthèse des descriptions'
                    : code === 'modele_non_identifiable'
                      ? 'Modèle non identifiable'
                      : 'Description visuelle impossible'
                }}
              </span>
            </div>
            <p v-if="repriseEnCours" class="recovery-exhausted" role="status">
              L’analyse avec quatre vues est en cours.
            </p>
            <p v-else-if="analyseFaite" class="recovery-exhausted">
              L’analyse avec quatre vues a déjà échoué. Il ne reste que la saisie manuelle.
            </p>
            <div class="recovery-actions">
              <button
                v-if="!analyseFaite"
                type="button"
                :disabled="Boolean(actionEnCours) || repriseEnCours"
                @click="relancerAnalyse(id)"
              >
                {{
                  actionEnCours === id || repriseEnCours
                    ? 'Analyse en cours…'
                    : 'Relancer avec quatre vues'
                }}
              </button>
              <button
                type="button"
                class="recovery-secondary"
                :disabled="Boolean(actionEnCours) || repriseEnCours"
                @click="formulaireModele === id ? (formulaireModele = '') : ouvrirFormulaire(id)"
              >
                Saisir la fiche
              </button>
            </div>
            <form
              v-if="formulaireModele === id"
              class="manual-form"
              @submit.prevent="soumettreDescription(id)"
            >
              <div class="manual-preview">
                <strong>Aperçu du modèle 3D</strong>
                <ModelViewer
                  v-if="modelPreviewFiles[id]"
                  :file="modelPreviewFiles[id]"
                  :resource-base-url="importedModelResourceBaseUrl(importation.id, id)"
                />
                <p v-else-if="modelPreviewLoading[id]" role="status">
                  Chargement du modèle 3D…
                </p>
                <p v-else-if="modelPreviewErrors[id]" class="indexation-error" role="alert">
                  {{ modelPreviewErrors[id] }}
                  <button type="button" class="preview-retry" @click="chargerApercuModele(id)">
                    Réessayer
                  </button>
                </p>
              </div>
              <label>
                Titre
                <input v-model="formulaire.titre" required maxlength="200" />
              </label>
              <label>
                Description
                <textarea v-model="formulaire.description" required rows="4" />
              </label>
              <label>
                Catégorie
                <input v-model="formulaire.categorie" required />
              </label>
              <label>
                Mots-clés (séparés par des virgules)
                <input v-model="motsClesSaisis" required />
              </label>
              <label>
                État
                <select v-model="formulaire.etat">
                  <option value="intact">Intact</option>
                  <option value="endommage">Endommagé</option>
                  <option value="ruine">En ruine</option>
                  <option value="incomplet">Incomplet</option>
                  <option value="indetermine">Indéterminé</option>
                </select>
              </label>
              <button type="submit" :disabled="Boolean(actionEnCours)">
                {{ actionEnCours === id ? 'Enregistrement…' : 'Enregistrer et indexer' }}
              </button>
            </form>
          </article>
        </section>
        <p v-if="actionError" class="indexation-message indexation-error" role="alert">
          {{ actionError }}
        </p>

        <h2>Modèles détectés</h2>
        <ul class="indexation-files">
          <li v-for="fichier in importation.fichiers_modeles" :key="fichier">{{ fichier }}</li>
        </ul>
      </template>
    </section>
  </main>
</template>
