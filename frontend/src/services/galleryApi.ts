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
}

export interface ImportationProgression {
  id: string
  date_creation: string
  statut: 'en_attente_traitement' | 'en_cours' | 'terminee' | 'echec'
  nombre_modeles: number
  fichiers_modeles: string[]
  etapes: ImportationEtape[]
  message: string
}

interface ImportationReponse {
  importation: ImportationProgression
  modeles: ApiModelInfo[]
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

/** Uniformise accents et casse avant de comparer les termes de recherche. */
function normalize(value: string) {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLocaleLowerCase()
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

/** Envoie un lot de modèles et ressources en rapportant la progression réelle du transfert. */
export async function uploadModels(
  files: File[],
  onProgress?: (percentage: number) => void,
): Promise<ImportationReponse> {
  const formData = new FormData()
  files.forEach((file) => {
    formData.append('fichiers', file, file.webkitRelativePath || file.name)
  })

  return new Promise((resolve, reject) => {
    const request = new XMLHttpRequest()
    request.open('POST', '/api/models/uploads')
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
        reject(new Error("La réponse de l'API n'est pas un JSON valide."))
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

/** Récupère les importations persistées pour afficher leur état sur l'accueil. */
export async function listImportations(): Promise<ImportationProgression[]> {
  return request<ImportationProgression[]>('/api/imports')
}

/** Récupère le détail persistant d'une importation. */
export async function getImportation(id: string): Promise<ImportationProgression> {
  return request<ImportationProgression>(`/api/imports/${encodeURIComponent(id)}`)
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

/** Charge le catalogue complet et convertit chaque réponse au format frontend. */
export async function listModels(): Promise<GalleryModel[]> {
  const models = await request<ApiModelInfo[]>('/api/models')
  return models.map((model) => toModel(model))
}

/** Charge une fiche complète, sans exposer son vecteur d'embedding. */
export async function getModel(id: string): Promise<GalleryModelDetail> {
  const detail = await request<ApiModelDetail>(`/api/modeles/${encodeURIComponent(id)}`)
  return {
    ...toModel(detail),
    par_vue: detail.par_vue,
    divergences_entre_vues: detail.divergences_entre_vues,
    fichier_3d_disponible: detail.fichier_3d_disponible,
  }
}

/** Récupère le fichier source pour l'afficher dans ModelViewer. */
export async function getModelFile(id: string): Promise<File> {
  const response = await fetch(`/api/modeles/${encodeURIComponent(id)}/fichier`)
  if (!response.ok) {
    throw new Error(`L'API a répondu avec le statut ${response.status}.`)
  }

  const disposition = response.headers.get('content-disposition') || ''
  const filename = disposition.match(/filename="([^"]+)"/i)?.[1] || `${id}.obj`
  return new File([await response.blob()], filename)
}

/**
 * Recherche dans l'API en conservant son classement par score.
 * Un texte vide charge le catalogue ; sinon, un filtre local exige que chaque
 * terme normalisé figure dans les champs affichables du modèle.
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
  const terms = normalize(query).split(/\s+/).filter(Boolean)

  return response.resultats
    .map((result) => toModel(result, result.score))
    .filter((model) => {
      const searchableText = normalize(
        [model.title, model.description, model.category, model.color, ...model.tags].join(' '),
      )
      return terms.every((term) => searchableText.includes(term))
    })
}
