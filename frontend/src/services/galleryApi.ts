export interface GalleryModel {
  id: string
  title: string
  description: string
  category: string
  color: string
  format: string
  originalFilename: string
  dateCreated: string
  tags: string[]
  score?: number
  excerpt?: string
  emoji: string
}

export interface ModelViewDescription {
  nom: string
  description: string
}

export interface GalleryModelDetail extends GalleryModel {
  par_vue: ModelViewDescription[]
  divergences_entre_vues: string[]
  fichier_3d_disponible: boolean
  mode_description: 'ia' | 'manuelle'
}

export interface ModelExportEdit {
  id: string
  nom: string
  description: string
}

interface ApiModelInfo {
  id: string
  nom: string
  metadonnees: Record<string, string>
}

interface ApiModelDetail extends ApiModelInfo {
  par_vue: ModelViewDescription[]
  divergences_entre_vues: string[]
  fichier_3d_disponible: boolean
  mode_description: 'ia' | 'manuelle'
}

export interface ImportationEtape {
  id: string
  titre: string
  statut: 'terminee' | 'en_attente' | 'a_venir' | 'en_cours' | 'echec'
  duree_ms: number | null
  tokens_entree: number | null
  tokens_sortie: number | null
  tokens_total: number | null
  nombre_modeles_termines: number
  nombre_modeles_total: number
  codes_erreur: Record<
    string,
    'description_vlm_impossible' | 'modele_non_identifiable' | 'erreur_technique'
  >
}

export interface ImportationProgression {
  id: string
  date_creation: string
  statut: 'en_attente_traitement' | 'en_cours' | 'terminee' | 'echec' | 'suppression_terminee'
  nombre_modeles: number
  fichiers_modeles: string[]
  etapes: ImportationEtape[]
  message: string
  actions_en_cours: string[]
  fichiers_par_modele: Record<string, string>
  suppression_demandee: boolean
  analyses_approfondies_effectuees: string[]
}

export interface TeleversementPartage {
  id: string
  nombre_fichiers: number
  octets_recus: number
  octets_total: number
  statut: 'envoi' | 'preparation' | 'echec'
  mis_a_jour: string
}

export interface DescriptionManuelle {
  titre: string
  description: string
  categorie: string
  mots_cles: string[]
  etat: 'intact' | 'endommage' | 'ruine' | 'incomplet' | 'indetermine'
}

interface ImportationReponse {
  importation: ImportationProgression
  modeles: ApiModelInfo[]
  fichiers_ignores?: string[]
}

function isImportationReponse(value: unknown): value is ImportationReponse {
  return (
    typeof value === 'object' &&
    value !== null &&
    'importation' in value &&
    'modeles' in value &&
    Array.isArray(value.modeles)
  )
}

interface SearchResponse {
  resultats: Array<{
    id: string
    score: number
    extrait: string
    metadonnees: Record<string, string>
  }>
  nb_total: number
  temps_ms: number
}

function getEmoji(category: string) {
  const value = category.toLocaleLowerCase()
  if (value.includes('mobil')) return '🪑'
  if (value.includes('architect')) return '🏠'
  if (value.includes('véhic') || value.includes('vehic')) return '🏎️'
  if (value.includes('nature')) return '🌳'
  return '◈'
}

function getColorValue(color: string) {
  const colorValues: Record<string, string> = {
    beige: '#eee2c8',
    gris: '#d9dde5',
    rouge: '#f2caca',
    vert: '#d7eadb',
    bleu: '#d4e2fa',
    jaune: '#f8e7ae',
    noir: '#d2d3d6',
    blanc: '#f1f2f3',
    marron: '#e5d2bd',
    orange: '#f8d4b2',
    violet: '#e3d7f4',
  }

  return colorValues[color.toLocaleLowerCase().trim()] || '#e5e8f7'
}

/** Adapte les noms du contrat français de l'API au modèle consommé par Vue. */
function toModel(
  model: ApiModelInfo | SearchResponse['resultats'][number],
  score?: number,
): GalleryModel {
  const metadata = model.metadonnees
  const category = metadata.categorie || 'Modèle 3D'

  return {
    id: model.id,
    title: 'nom' in model ? model.nom : metadata.nom || model.id,
    description: metadata.description || 'Modèle 3D disponible dans la galerie.',
    category,
    color: getColorValue(metadata.couleur || ''),
    format: metadata.format_fichier || '',
    originalFilename: metadata.nom_fichier_original || '',
    dateCreated: metadata.date_creation || '',
    tags: [category, metadata.couleur, metadata.format_fichier].filter((tag): tag is string =>
      Boolean(tag),
    ),
    score,
    excerpt: 'extrait' in model ? model.extrait : undefined,
    emoji: getEmoji(category),
  }
}

/** Centralise les GET JSON et transforme les réponses HTTP en erreurs lisibles. */
async function request<T>(path: string): Promise<T> {
  const response = await fetch(path)
  if (!response.ok) {
    throw new Error(`L'API a répondu avec le statut ${response.status}.`)
  }
  return response.json() as Promise<T>
}

async function postRequest<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method: 'POST',
    headers: body === undefined ? undefined : { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!response.ok) {
    let detail = `L'API a répondu avec le statut ${response.status}.`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload.detail) detail = payload.detail
    } catch {
      // Le message HTTP reste utile si l'API ne renvoie pas de détail JSON.
    }
    throw new Error(detail)
  }
  return response.json() as Promise<T>
}

/** Envoie un lot de modèles et ressources en rapportant la progression réelle du transfert. */
export async function uploadModels(
  files: File[],
  onProgress?: (percentage: number) => void,
): Promise<ImportationReponse> {
  const formData = new FormData()
  const uploadId = crypto.randomUUID()
  files.forEach((file) => {
    formData.append('fichiers', file, file.webkitRelativePath || file.name)
  })

  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', '/api/models/uploads')
    request.setRequestHeader('X-Upload-ID', uploadId)
    request.setRequestHeader('X-Upload-Files', String(files.length))
    request.upload.addEventListener('progress', (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    })
    request.addEventListener('load', () => {
      let payload: unknown
      try {
        payload = JSON.parse(request.responseText) as unknown
      } catch {
        const detail = request.responseText
          .replace(/<[^>]*>/g, ' ')
          .replace(/\s+/g, ' ')
          .trim()
          .slice(0, 200)
        reject(
          new Error(
            request.status >= 400
              ? `L'API a répondu avec le statut ${request.status}${detail ? ` : ${detail}` : '.'}`
              : "La réponse de l'API n'est pas un JSON valide.",
          ),
        )
        return
      }

      if (request.status < 200 || request.status >= 300) {
        const detail =
          typeof payload === 'object' &&
          payload !== null &&
          'detail' in payload &&
          typeof payload.detail === 'string'
            ? payload.detail
            : undefined
        reject(new Error(detail || `L'API a répondu avec le statut ${request.status}.`))
        return
      }
      if (!isImportationReponse(payload)) {
        reject(
          new Error("La réponse de l'API ne contient pas les données d'importation attendues."),
        )
        return
      }
      resolve(payload)
    })
    request.addEventListener('error', () => reject(new Error("Erreur réseau lors de l'import.")))
    request.addEventListener('abort', () => reject(new Error("L'import a été interrompu.")))
    request.send(formData)
  })
}

/** Retourne les transferts que tous les clients doivent afficher en temps réel. */
export async function listSharedUploads(): Promise<TeleversementPartage[]> {
  return request<TeleversementPartage[]>('/api/televersements/actifs')
}

/** Récupère les importations persistées pour afficher leur état sur l'accueil. */
export async function listImportations(): Promise<ImportationProgression[]> {
  return request<ImportationProgression[]>('/api/imports')
}

/** Récupère le détail persistant d'une importation. */
export async function getImportation(id: string): Promise<ImportationProgression> {
  return request<ImportationProgression>(`/api/imports/${encodeURIComponent(id)}`)
}

export async function deleteImportation(id: string): Promise<ImportationProgression> {
  const response = await fetch(`/api/imports/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    let detail = `L'API a répondu avec le statut ${response.status}.`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload.detail) detail = payload.detail
    } catch {
      // Le message HTTP reste utile si l'API ne renvoie pas de détail JSON.
    }
    throw new Error(detail)
  }
  return response.json() as Promise<ImportationProgression>
}

export async function relancerAnalyseApprofondie(
  importationId: string,
  modelId: string,
): Promise<ImportationProgression> {
  return postRequest<ImportationProgression>(
    `/api/imports/${encodeURIComponent(importationId)}/modeles/${encodeURIComponent(modelId)}/analyse-approfondie`,
  )
}

export async function enregistrerDescriptionManuelle(
  importationId: string,
  modelId: string,
  description: DescriptionManuelle,
): Promise<ImportationProgression> {
  return postRequest<ImportationProgression>(
    `/api/imports/${encodeURIComponent(importationId)}/modeles/${encodeURIComponent(modelId)}/description-manuelle`,
    description,
  )
}

/** Supprime un modèle via son identifiant encodé dans l'URL. */
export async function deleteModel(id: string): Promise<void> {
  const response = await fetch(`/api/modeles/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  })
  if (!response.ok) {
    let detail = `L'API a répondu avec le statut ${response.status}.`
    try {
      const body = (await response.json()) as { detail?: string }
      if (body.detail) detail = body.detail
    } catch {
      // Le message de statut reste utile si l'API ne renvoie pas de JSON.
    }
    throw new Error(detail)
  }
}

/** Met à jour le nom et la description enregistrés d'une fiche du catalogue. */
export async function updateModelMetadata(
  id: string,
  metadata: Pick<ModelExportEdit, 'nom' | 'description'>,
): Promise<GalleryModel> {
  const response = await fetch(`/api/modeles/${encodeURIComponent(id)}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(metadata),
  })
  if (!response.ok) {
    let detail = `L'API a répondu avec le statut ${response.status}.`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload.detail) detail = payload.detail
    } catch {
      // Le message HTTP reste utile si l'API ne renvoie pas de détail JSON.
    }
    throw new Error(detail)
  }
  return toModel((await response.json()) as ApiModelInfo)
}

/** Charge le catalogue complet et convertit chaque réponse au format frontend. */
export async function listModels(): Promise<GalleryModel[]> {
  const models = await request<ApiModelInfo[]>('/api/models')
  return models.map((model) => toModel(model))
}

/** Crée un ZIP des modèles avec les noms et descriptions édités dans le catalogue. */
export async function exportModelsArchive(modeles: ModelExportEdit[]): Promise<Blob> {
  const response = await fetch('/api/modeles/exporter', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ modeles }),
  })
  if (!response.ok) {
    let detail = `L'API a répondu avec le statut ${response.status}.`
    try {
      const payload = (await response.json()) as { detail?: string }
      if (payload.detail) detail = payload.detail
    } catch {
      // Le message HTTP reste utile si l'API ne renvoie pas de détail JSON.
    }
    throw new Error(detail)
  }
  return response.blob()
}

/** Charge une fiche complète, sans exposer son vecteur d'embedding. */
export async function getModel(id: string): Promise<GalleryModelDetail> {
  const detail = await request<ApiModelDetail>(`/api/modeles/${encodeURIComponent(id)}`)
  return {
    ...toModel(detail),
    par_vue: detail.par_vue,
    divergences_entre_vues: detail.divergences_entre_vues,
    fichier_3d_disponible: detail.fichier_3d_disponible,
    mode_description: detail.mode_description,
  }
}

/** Adresse d'une image rendue par Blender : « vignette » ou le nom d'une vue de la fiche. */
export function imageUrl(id: string, nom: string): string {
  return `/api/modeles/${encodeURIComponent(id)}/images/${encodeURIComponent(nom)}`
}

/** Adresse d'une texture ou d'un fichier associé au modèle. */
export function modelResourceBaseUrl(id: string): string {
  return `/api/modeles/${encodeURIComponent(id)}/ressources`
}

/** Base des ressources du modèle importé, accessible avant l'indexation. */
export function importedModelResourceBaseUrl(importationId: string, modelId: string): string {
  return `/api/imports/${encodeURIComponent(importationId)}/modeles/${encodeURIComponent(modelId)}/ressources`
}

async function fichierDepuisUrl(url: string, fallbackName: string): Promise<File> {
  const response = await fetch(url)
  if (!response.ok) {
    throw new Error(`L'API a répondu avec le statut ${response.status}.`)
  }

  const disposition = response.headers.get('content-disposition') || ''
  const filename = disposition.match(/filename="([^"]+)"/i)?.[1] || fallbackName
  return new File([await response.blob()], filename)
}

/** Récupère le fichier source pour l'afficher dans ModelViewer. */
export async function getModelFile(id: string): Promise<File> {
  return fichierDepuisUrl(`/api/modeles/${encodeURIComponent(id)}/fichier`, `${id}.obj`)
}

/** Récupère le modèle importé avant qu'une fiche de catalogue n'existe. */
export async function getImportedModelFile(importationId: string, modelId: string): Promise<File> {
  return fichierDepuisUrl(
    `/api/imports/${encodeURIComponent(importationId)}/modeles/${encodeURIComponent(modelId)}/fichier`,
    `${modelId}.obj`,
  )
}

/**
 * Similarité cosinus sous laquelle un modèle n'est montré qu'à la demande. Mesuré sur le
 * catalogue de test : un modèle pertinent obtient 0,32 à 0,65, un modèle hors
 * sujet 0,15 à 0,26 sur une requête courte (jusqu'à 0,30 sur une longue).
 */
export const SEUIL_PERTINENCE = 0.3

/**
 * Libellé affiché à la place du score brut : une similarité cosinus entre une
 * requête courte et une description reste bien sous 100 %, même pour le bon
 * modèle, et un pourcentage laisserait croire à une mauvaise correspondance.
 */
export function relevanceLabel(score: number): string {
  if (score >= 0.45) return 'Très pertinent'
  if (score >= 0.35) return 'Pertinent'
  if (score >= SEUIL_PERTINENCE) return 'Peut correspondre'
  return 'Peu pertinent'
}

/** Un modèle du catalogue (sans score) ou au-dessus du seuil est affiché d'emblée. */
export function isRelevant(model: GalleryModel): boolean {
  return model.score === undefined || model.score >= SEUIL_PERTINENCE
}

/**
 * Recherche dans l'API en conservant son classement par score.
 * Un texte vide charge le catalogue ; sinon, les résultats sont ceux de l'API, tels quels.
 */
export async function searchModels(query: string, categorie?: string): Promise<GalleryModel[]> {
  if (!query.trim()) {
    const models = await listModels()
    return categorie
      ? models.filter(
          (model) => model.category.toLocaleLowerCase() === categorie.toLocaleLowerCase(),
        )
      : models
  }

  const httpResponse = await fetch('/api/recherche', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      texte: query.trim(),
      top_k: 12,
      categorie: categorie || null,
    }),
  })
  if (!httpResponse.ok) {
    throw new Error(`L'API a répondu avec le statut ${httpResponse.status}.`)
  }
  const response = (await httpResponse.json()) as SearchResponse
  // Pas de filtre par mot ici : la recherche est sémantique (« oiseau » doit trouver
  // une colombe), l'ordre et le choix des résultats sont ceux de l'API.
  return response.resultats.map((result) => toModel(result, result.score))
}
