import type { Phase } from '../features/phase/phase'
import { withPhase } from '../features/phase/phase'
import type { AnswerPool } from './answerPool'
import { getAccessToken } from '../features/auth/authService'
import {
  ApiError,
  apiRequest,
  apiRequestVoid,
  apiUrl,
  hasApiBaseUrl,
  parseApiErrorMessage,
} from './apiClient'

export interface Workspace {
  id: string
  owner_id: string
  name: string
  slug: string
  description: string | null
  status: string
  created_at: string
  updated_at: string
}

export interface Source {
  id: string
  workspace_id: string
  filename: string
  slug: string
  mime_type: string
  storage_path: string
  file_hash: string
  file_size_bytes: number
  source_metadata: Record<string, unknown>
  status: string
  source_kind?: 'document' | 'structured_data'
  created_at: string
  updated_at: string
}

export interface WikiListItem {
  name: string
  details?: string
  a?: string
  b?: string
}

export interface WikiEntry {
  id: string
  workspace_id: string
  preferred_label: string
  definition: string
  significance: string | null
  category: string | null
  items: WikiListItem[]
  entry_kind: string
  importance: string
  status: string
  canonical_slug: string
  aliases: string[]
  prerequisites: string[]
  pronunciation: string | null
  evidence: {
    source_id?: string
    segment_id?: string | null
    sequence_index?: number | null
    page?: number | null
    reader_link?: string | null
  }[]
  origin: Record<string, unknown>
  created_at: string
  updated_at: string
}

export interface Artifact {
  id: string
  workspace_id: string
  source_id: string | null
  production_run_id: string | null
  artifact_type: string
  format: string
  filename: string
  storage_path: string
  file_size_bytes: number
  manifest: Record<string, unknown>
  created_at: string
}

export interface AssessmentVisual {
  kind: string
  placement: string
  alt: string | null
  mime_type: string | null
  filename: string | null
  url: string | null
}

export interface Flashcard {
  id: string
  source_id?: string | null
  knowledge_project_id?: string | null
  production_run_id?: string | null
  item_id?: string | null
  subtype?: string | null
  front: string
  back: string
  difficulty: string
  tags: string[]
  citations?: { uri?: string; type?: string }[]
  origin?: Record<string, unknown> | null
  visual?: AssessmentVisual | null
  created_at: string
}

export interface Quiz {
  id: string
  source_id?: string | null
  lesson_id?: string | null
  knowledge_project_id?: string | null
  production_run_id?: string | null
  item_id?: string | null
  subtype?: string | null
  question: string
  question_type: string
  options: string[]
  correct_answer: string
  answer_pool?: AnswerPool | null
  evaluation_criteria?: string[]
  bloom_level?: string | null
  explanation: string | null
  difficulty: string
  citations?: { uri?: string; type?: string }[]
  origin?: Record<string, unknown> | null
  visual?: AssessmentVisual | null
  created_at: string
}

export interface Scenario {
  id: string
  source_id?: string | null
  knowledge_project_id?: string | null
  production_run_id?: string | null
  item_id?: string | null
  subtype?: string | null
  title: string
  prompt: string
  context: string | null
  evaluation_criteria: string[]
  difficulty: string
  visual?: AssessmentVisual | null
  created_at: string
}

export interface PipelineStep {
  step: string
  type: string
  status: string
  module?: string
  stage_id?: string
  stage_run_id?: string
  detail?: string
}

export interface ProductionRun {
  id: string
  workspace_id: string
  label: string | null
  source_ids: string[]
  target_artifacts: string[]
  pipeline: PipelineStep[]
  status: string
  error: string | null
  created_at: string
  updated_at: string
  completed_at: string | null
  cost_usd: number
}

export interface StageRun {
  id: string
  production_run_id: string
  workspace_id: string
  stage_id: string
  stage_version: string
  module: string
  status: string
  inputs: Record<string, unknown>
  output: Record<string, unknown> | null
  promoted: Record<string, unknown> | null
  model: string | null
  token_usage: Record<string, number> | null
  api_usage: Record<string, unknown> | null
  cost_usd: number
  error: string | null
  started_at: string | null
  completed_at: string | null
}

// Learning/export outputs; any combination may be generated.
export const ARTIFACT_OPTIONS = [
  { value: 'electronic_book', label: 'Electronic Book' },
  { value: 'narration_audio', label: 'Audio Narration' },
  { value: 'wiki_json', label: 'Wiki Export' },
] as const

export async function listWorkspaces(): Promise<Workspace[]> {
  return apiRequest<Workspace[]>('/workspaces')
}

export async function createWorkspace(name: string, description?: string): Promise<Workspace> {
  return apiRequest<Workspace>('/workspaces', {
    method: 'POST',
    body: JSON.stringify({ name, description }),
  })
}

export async function listSources(workspaceId: string): Promise<Source[]> {
  return apiRequest<Source[]>(`/workspaces/${workspaceId}/sources`)
}

export async function uploadMultipart<TResponse>(
  path: string,
  file: File,
  fields?: Record<string, string>,
): Promise<TResponse> {
  if (!hasApiBaseUrl()) {
    throw new ApiError('Missing VITE_API_BASE_URL.', 0)
  }

  const token = await getAccessToken()

  if (!token) {
    throw new ApiError('Missing access token.', 401)
  }

  const formData = new FormData()
  formData.append('file', file)
  if (fields) {
    for (const [key, value] of Object.entries(fields)) {
      formData.append(key, value)
    }
  }

  const response = await fetch(apiUrl(path), {
    method: 'POST',
    headers: {
      Authorization: `Bearer ${token}`,
    },
    body: formData,
  })

  if (!response.ok) {
    const message = await parseApiErrorMessage(response)
    throw new ApiError(message, response.status)
  }

  return response.json() as Promise<TResponse>
}

export async function deleteSource(workspaceId: string, sourceId: string): Promise<void> {
  await apiRequestVoid(`/workspaces/${workspaceId}/sources/${sourceId}`, { method: 'DELETE' })
}

export async function uploadSource(
  workspaceId: string,
  file: File,
  phase?: Phase | null,
  details?: ReferenceSourceRequest,
): Promise<Source> {
  const fields = details
    ? {
        name: details.name,
        ...(details.background ? { background: details.background } : {}),
        ...(details.document_type ? { document_type: details.document_type } : {}),
        ...(details.issuing_authority ? { issuing_authority: details.issuing_authority } : {}),
      }
    : undefined
  return uploadMultipart<Source>(withPhase(`/workspaces/${workspaceId}/sources`, phase), file, fields)
}

export interface ReferenceSourceRequest {
  name: string
  background?: string
  document_type?: string
  issuing_authority?: string
}

export async function createReferenceSource(
  workspaceId: string,
  request: ReferenceSourceRequest,
  phase?: Phase | null,
): Promise<Source> {
  return apiRequest<Source>(withPhase(`/workspaces/${workspaceId}/sources/reference`, phase), {
    method: 'POST',
    body: JSON.stringify(request),
  })
}

export async function uploadStructuredData(
  workspaceId: string,
  file: File,
  phase?: Phase | null,
): Promise<Source> {
  return uploadMultipart<Source>(withPhase(`/workspaces/${workspaceId}/sources/structured-data`, phase), file)
}

const WIKI_PAGE = 1000

export async function listWikiEntries(
  workspaceId: string,
  search?: string,
): Promise<WikiEntry[]> {
  const rows: WikiEntry[] = []
  let offset = 0
  for (;;) {
    const params = new URLSearchParams()
    if (search) params.set('search', search)
    params.set('limit', String(WIKI_PAGE))
    params.set('offset', String(offset))
    const page = await apiRequest<WikiEntry[]>(
      `/workspaces/${workspaceId}/wiki/entries?${params.toString()}`,
    )
    rows.push(...page)
    if (page.length < WIKI_PAGE) return rows
    offset += page.length
  }
}

export async function listArtifacts(workspaceId: string): Promise<Artifact[]> {
  return apiRequest<Artifact[]>(`/workspaces/${workspaceId}/artifacts`)
}

export async function uploadArtifact(workspaceId: string, file: File, phase?: Phase | null): Promise<Artifact> {
  return uploadMultipart<Artifact>(withPhase(`/workspaces/${workspaceId}/artifacts`, phase), file)
}

export type LibraryArtifactKind = 'audiobook' | 'knowledge'

export interface LibraryArtifactUploadRequest {
  sourceId: string
  artifactType: LibraryArtifactKind
  title: string
  file: File
}

export interface LibraryArtifactUploadResult {
  artifact_type: LibraryArtifactKind
  source_id: string
  title: string
  artifact: Artifact | null
  wiki_entry_count: number
  question_count: number
}

export async function uploadLibraryArtifact(
  workspaceId: string,
  request: LibraryArtifactUploadRequest,
  phase?: Phase | null,
): Promise<LibraryArtifactUploadResult> {
  return uploadMultipart<LibraryArtifactUploadResult>(
    withPhase(`/workspaces/${workspaceId}/library-artifacts`, phase),
    request.file,
    {
      source_id: request.sourceId,
      artifact_type: request.artifactType,
      title: request.title,
    },
  )
}

export interface ArtifactDownloadResult {
  artifact_id: string
  filename: string
  download_url: string | null
  expires_in: number
  status: 'ready' | 'preparing'
}

export async function getArtifactDownloadUrl(
  artifactId: string,
): Promise<ArtifactDownloadResult> {
  return apiRequest<ArtifactDownloadResult>(`/artifacts/${artifactId}/download`)
}

export interface KnowledgeRunTitle {
  id: string
  source_id: string | null
  title: string
}

export interface LibraryCatalog {
  sources: Source[]
  artifacts: Artifact[]
  wiki_entries: WikiEntry[]
  flashcards: Flashcard[]
  quizzes: Quiz[]
  scenarios: Scenario[]
  knowledge_titles: KnowledgeRunTitle[]
}

export async function listKnowledgeRunTitles(workspaceId: string): Promise<KnowledgeRunTitle[]> {
  return apiRequest<KnowledgeRunTitle[]>(`/workspaces/${workspaceId}/knowledge-titles`)
}

export async function getLibrary(workspaceId: string, phase?: Phase | null): Promise<LibraryCatalog> {
  return apiRequest<LibraryCatalog>(withPhase(`/workspaces/${workspaceId}/library`, phase))
}

export type AssessmentVisualKind = 'flashcard' | 'quiz' | 'scenario'

export async function signAssessmentVisuals(
  workspaceId: string,
  kind: AssessmentVisualKind,
  ids: string[],
): Promise<{ id: string; url: string }[]> {
  if (ids.length === 0) return []
  const body = {
    flashcard_ids: kind === 'flashcard' ? ids : [],
    quiz_ids: kind === 'quiz' ? ids : [],
    scenario_ids: kind === 'scenario' ? ids : [],
  }
  const response = await apiRequest<{ visuals: { id: string; url: string }[] }>(
    `/workspaces/${workspaceId}/assessment-visuals`,
    { method: 'POST', body: JSON.stringify(body) },
  )
  return response.visuals
}

export async function getQuiz(quizId: string): Promise<Quiz> {
  return apiRequest<Quiz>(`/quizzes/${quizId}`)
}

export async function listFlashcards(workspaceId: string): Promise<Flashcard[]> {
  return apiRequest<Flashcard[]>(`/workspaces/${workspaceId}/flashcards`)
}

export async function listQuizzes(workspaceId: string): Promise<Quiz[]> {
  return apiRequest<Quiz[]>(`/workspaces/${workspaceId}/quizzes`)
}

export async function listScenarios(workspaceId: string): Promise<Scenario[]> {
  return apiRequest<Scenario[]>(`/workspaces/${workspaceId}/scenarios`)
}

export async function listProductionRuns(workspaceId: string, phase?: Phase | null): Promise<ProductionRun[]> {
  return apiRequest<ProductionRun[]>(withPhase(`/workspaces/${workspaceId}/production-runs`, phase))
}

export async function createProductionRun(
  workspaceId: string,
  payload: {
    source_ids: string[]
    target_artifacts: string[]
    narration_restart_source_ids?: string[]
  },
  phase?: Phase | null,
): Promise<ProductionRun> {
  return apiRequest<ProductionRun>(withPhase(`/workspaces/${workspaceId}/production-runs`, phase), {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export async function deleteProductionRun(workspaceId: string, runId: string): Promise<void> {
  await apiRequestVoid(`/workspaces/${workspaceId}/production-runs/${runId}`, {
    method: 'DELETE',
  })
}

export async function listStageRuns(runId: string): Promise<StageRun[]> {
  return apiRequest<StageRun[]>(`/production-runs/${runId}/stage-runs`)
}

export interface CatalogModel {
  model: string
  provider: string
  display_name: string
  capability_tier: number
  supports_reasoning: boolean
  reasoning_modes: string[]
  context_window: number | null
  input_per_million: number | null
  output_per_million: number | null
}

export interface TtsVoice {
  id: string
  display_name: string
}

export interface TtsCatalogModel {
  model: string
  provider: string
  display_name: string
  default_voice_id: string
  voices: TtsVoice[]
  price_per_million: number | null
  capability_tier: number
}

export interface ImageCatalogModel {
  model: string
  provider: string
  display_name: string
  price_per_image: number | null
  capability_tier: number
  qualities: string[]
  default_quality: string
}

export interface StageSetting {
  stage_action: string
  label: string
  provider: string
  model: string
  reasoning_effort: string | null
  reasoning_tokens: number | null
  voice_id: string | null
  image_quality: string | null
  is_overridden: boolean
  default_provider: string
  default_model: string
  default_voice_id: string | null
  default_image_quality: string | null
}

export async function getModelCatalog(): Promise<CatalogModel[]> {
  const response = await apiRequest<{ models: CatalogModel[] }>('/llm/catalog')
  return response.models
}

export async function getTtsCatalog(): Promise<TtsCatalogModel[]> {
  const response = await apiRequest<{ models: TtsCatalogModel[] }>('/tts/catalog')
  return response.models
}

export async function getImageCatalog(): Promise<ImageCatalogModel[]> {
  const response = await apiRequest<{ models: ImageCatalogModel[] }>('/image/catalog')
  return response.models
}

export async function getStageSettings(workspaceId: string): Promise<StageSetting[]> {
  const response = await apiRequest<{ settings: StageSetting[] }>(
    `/workspaces/${workspaceId}/stage-settings`,
  )
  return response.settings
}

export async function putStageSetting(
  workspaceId: string,
  stageAction: string,
  payload: {
    provider: string
    model: string
    reasoning_effort?: string | null
    reasoning_tokens?: number | null
    voice_id?: string | null
    image_quality?: string | null
  },
): Promise<StageSetting> {
  return apiRequest<StageSetting>(
    `/workspaces/${workspaceId}/stage-settings/${stageAction}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    },
  )
}

export async function deleteStageSetting(
  workspaceId: string,
  stageAction: string,
): Promise<void> {
  await apiRequestVoid(`/workspaces/${workspaceId}/stage-settings/${stageAction}`, {
    method: 'DELETE',
  })
}
