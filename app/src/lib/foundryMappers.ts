import type {
  Artifact,
  PipelineStep,
  ProductionRun,
  StageRun,
  Source,
} from './workspaceApi'
import {
  artifactKindLabel,
  artifactKindShortLabel,
  documentTypeLabel,
  formatBytes,
  mimeLabel,
} from './foundryFormat'
import {
  filenameStem,
  sourceBibliographicTitle,
  sourceDisplayName,
} from './sourceDisplay'

function metadataRecord(value: unknown): Record<string, unknown> | null {
  if (value && typeof value === 'object' && !Array.isArray(value)) {
    return value as Record<string, unknown>
  }
  return null
}

function researchMetadata(source: Source): Record<string, unknown> | null {
  return metadataRecord(source.source_metadata.research)
}

function parseMetadata(source: Source): Record<string, unknown> | null {
  return metadataRecord(source.source_metadata.parse)
}

function metadataString(value: unknown): string | null {
  if (typeof value !== 'string') return null
  const trimmed = value.trim()
  return trimmed || null
}

/** Primary UI label for a source — filename stem. */
export function sourceTitle(source: Source): string {
  return sourceDisplayName(source)
}

export function sourceDocumentType(source: Source): string | null {
  const research = researchMetadata(source)
  const researchedType = metadataString(research?.document_type)
  if (researchedType) return documentTypeLabel(researchedType)

  const meta = source.source_metadata
  const flatType = metadataString(meta.document_type)
  return flatType ? documentTypeLabel(flatType) : null
}

export function sourceIssuingAuthority(source: Source): string | null {
  const research = researchMetadata(source)
  const researchedAuthority = metadataString(research?.issuing_authority)
  if (researchedAuthority) return researchedAuthority

  const meta = source.source_metadata
  return metadataString(meta.issuing_authority)
}

export function sourceAbstract(source: Source): string | null {
  const research = researchMetadata(source)
  const researchedAbstract = metadataString(research?.abstract)
  if (researchedAbstract) return researchedAbstract

  const meta = source.source_metadata
  return metadataString(meta.abstract)
}

export function sourceIdentifier(source: Source): string | null {
  const research = researchMetadata(source)
  return metadataString(research?.identifier)
}

export function sourcePurpose(source: Source): string | null {
  const research = researchMetadata(source)
  return metadataString(research?.purpose) ?? metadataString(source.source_metadata.background)
}

export function sourceAudience(source: Source): string | null {
  const research = researchMetadata(source)
  return metadataString(research?.target_audience)
}

export function artifactCardTitle(artifact: Artifact, source: Source | undefined): string {
  if (artifact.artifact_type === 'study_material' && typeof artifact.manifest.title === 'string') {
    return artifact.manifest.title
  }
  const name = source ? sourceDisplayName(source) : filenameStem(artifact.filename)
  return `${name} ${artifactKindShortLabel(artifact.artifact_type)}`
}

const DOWNLOAD_NAME_CHARS = new Set([' ', '.', '_', '-', "'"])

function epubDownloadName(title: string): string {
  const cleaned = Array.from(title)
    .map((character) =>
      DOWNLOAD_NAME_CHARS.has(character) || /^[\p{L}\p{N}]$/u.test(character) ? character : ' ',
    )
    .join('')
  const collapsed = cleaned.split(/\s+/).join(' ').replace(/^[ .]+|[ .]+$/g, '')
  return `${collapsed || 'Book'}.epub`
}

/** Filename shown for an artifact. EPUBs use the book title, not the storage key book.epub. */
export function artifactFileLabel(
  artifact: Pick<Artifact, 'artifact_type' | 'filename' | 'manifest'>,
): string {
  if (artifact.artifact_type !== 'electronic_book') return artifact.filename
  const title = artifact.manifest.title
  if (typeof title === 'string' && title.trim()) return epubDownloadName(title)
  const stored = artifact.filename.trim()
  if (stored.toLowerCase().endsWith('.epub') && stored.toLowerCase() !== 'book.epub') return stored
  return 'Book.epub'
}

export function narrationArtifactStatusLabel(artifact: Artifact): string | null {
  if (artifact.artifact_type !== 'narration_audio') return null
  if (artifact.manifest.status !== 'in_progress') return null
  const done = Number(artifact.manifest.clip_count)
  const total = Number(artifact.manifest.clips_total)
  if (Number.isFinite(done) && Number.isFinite(total) && total > 0) {
    return `In progress · ${done}/${total} clips`
  }
  return 'In progress'
}

function narrationArtifactKey(artifact: Artifact): string {
  return [
    artifact.source_id ?? '',
    String(artifact.manifest.voice_id ?? ''),
    String(artifact.manifest.model_id ?? ''),
  ].join('\0')
}

function narrationArtifactStamp(artifact: Artifact): string {
  const updated = artifact.manifest.updated_at
  return typeof updated === 'string' && updated ? updated : artifact.created_at
}

function isNewerNarrationArtifact(candidate: Artifact, current: Artifact): boolean {
  const candidateStamp = narrationArtifactStamp(candidate)
  const currentStamp = narrationArtifactStamp(current)
  if (candidateStamp !== currentStamp) return candidateStamp > currentStamp
  return candidate.id > current.id
}

/** One card per source+model+voice. Extra rows from failed restarts share narration.json. */
export function collapseDuplicateNarrationArtifacts(artifacts: Artifact[]): Artifact[] {
  const winners = new Map<string, Artifact>()
  const visible: Artifact[] = []

  for (const artifact of artifacts) {
    if (artifact.artifact_type !== 'narration_audio') {
      visible.push(artifact)
      continue
    }
    const key = narrationArtifactKey(artifact)
    const existing = winners.get(key)
    if (!existing) {
      winners.set(key, artifact)
      visible.push(artifact)
      continue
    }
    if (!isNewerNarrationArtifact(artifact, existing)) continue
    visible[visible.indexOf(existing)] = artifact
    winners.set(key, artifact)
  }

  return visible
}

export function sourcePages(source: Source): number | null {
  const parse = parseMetadata(source)
  if (typeof parse?.page_count === 'number') return parse.page_count

  const meta = source.source_metadata
  if (typeof meta.pages === 'number') return meta.pages
  return null
}

export function sourceSegments(source: Source): number | null {
  const parse = parseMetadata(source)
  if (typeof parse?.segment_count === 'number') return parse.segment_count
  return null
}

export function sourceConfidence(source: Source): number | null {
  const research = researchMetadata(source)
  const confidence = metadataRecord(research?.confidence)
  if (!confidence) return null

  const values = Object.values(confidence).filter((value): value is number => typeof value === 'number')
  if (!values.length) return null
  return values.reduce((sum, value) => sum + value, 0) / values.length
}

export function productionRunTargetLabel(targetArtifacts: string[]): string {
  return targetArtifacts.length > 0
    ? targetArtifacts.map((artifact) => artifactKindLabel(artifact)).join(', ')
    : 'Upload'
}

export function productionRunLabel(run: ProductionRun, sources: Source[]): string {
  if (run.label) return `${run.label} → ${productionRunTargetLabel(run.target_artifacts)}`
  const titles = run.source_ids
    .map((id) => sources.find((s) => s.id === id))
    .filter((s): s is Source => Boolean(s))
    .map((s) => sourceTitle(s))

  const sourcePart = titles.length ? titles.join(', ') : `${run.source_ids.length} source(s)`
  return `${sourcePart} → ${productionRunTargetLabel(run.target_artifacts)}`
}

export function productionRunProgress(
  run: ProductionRun,
  stageRuns: StageRun[] = [],
): number {
  const steps = run.pipeline
  if (!steps.length) return 0
  const completed = steps.filter((step) => step.status === 'completed').length
  let units = completed

  const activeNarration = stageRuns.find(
    (stageRun) =>
      stageRun.stage_id === 'generate-narration' &&
      (stageRun.status === 'running' || stageRun.status === 'queued'),
  )
  const narrationProgress = activeNarration
    ? narrationSegmentProgress(activeNarration)
    : null
  if (narrationProgress) {
    units += Math.min(1, narrationProgress.done / narrationProgress.total)
  }

  return Math.round((units / steps.length) * 100)
}

export function productionRunDurationSec(run: ProductionRun): number {
  const start = new Date(run.created_at).getTime()
  const end = run.completed_at ? new Date(run.completed_at).getTime() : Date.now()
  return Math.max(0, Math.round((end - start) / 1000))
}

export function stageRunDurationSec(stageRun: StageRun): number {
  if (!stageRun.started_at) return 0
  const start = new Date(stageRun.started_at).getTime()
  const end = stageRun.completed_at ? new Date(stageRun.completed_at).getTime() : Date.now()
  return Math.max(0, Math.round((end - start) / 1000))
}

export function narrationSegmentProgress(
  stageRun: StageRun,
): { done: number; total: number } | null {
  const output = stageRun.output
  if (!output) return null
  const total = Number(output.segments_total)
  if (!Number.isFinite(total) || total <= 0) return null
  const reused = Number(output.segments_reused)
  const narrated = Number(output.segments_narrated)
  const covered =
    Number.isFinite(reused) && Number.isFinite(narrated)
      ? reused + narrated
      : Number(output.segments_done)
  if (!Number.isFinite(covered)) return null
  return { done: covered, total }
}

/** Paragraphs the Reader will skip because they have no audio yet. */
export function narrationParagraphsMissing(stageRun: StageRun): number {
  const missing = Number(stageRun.output?.paragraphs_missing)
  return Number.isFinite(missing) && missing > 0 ? missing : 0
}

/** Missing paragraphs from the run's latest narration stage run. */
export function productionRunParagraphsMissing(stageRuns: StageRun[]): number {
  const latest = [...stageRuns]
    .reverse()
    .find((stageRun) => stageRun.stage_id === 'generate-narration')
  return latest ? narrationParagraphsMissing(latest) : 0
}

/** When a narration stage run paused on a provider quota, the time it resumes. */
export function stageRunResumeAt(stageRun: StageRun): Date | null {
  if (stageRun.status !== 'queued') return null
  const raw = stageRun.output?.resume_at
  if (typeof raw !== 'string') return null
  const at = new Date(raw)
  return Number.isNaN(at.getTime()) ? null : at
}

export function stageRunSummary(stageRun: StageRun): string {
  const resumeAt = stageRunResumeAt(stageRun)
  if (resumeAt) {
    const when = resumeAt.toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: 'numeric',
      minute: '2-digit',
    })
    return `Waiting for quota, resumes at ${when}`
  }
  const progress = narrationSegmentProgress(stageRun)
  if (progress) {
    const clips = `${progress.done}/${progress.total} clips`
    const missing = narrationParagraphsMissing(stageRun)
    return missing ? `${clips} · Incomplete: ${missing} paragraphs missing` : clips
  }
  if (stageRun.error) return 'Execution failed.'
  if (stageRun.output && typeof stageRun.output.summary === 'string') {
    return stageRun.output.summary
  }
  if (stageRun.status === 'completed') return 'Completed successfully.'
  if (stageRun.status === 'running') return 'In progress…'
  if (stageRun.status === 'queued') return 'Queued.'
  return stageRun.status
}

export function stageRunTokens(stageRun: StageRun): { in: number; out: number } {
  const usage = stageRun.token_usage
  if (!usage) return { in: 0, out: 0 }
  return {
    in: usage.input_tokens ?? usage.prompt_tokens ?? 0,
    out: usage.output_tokens ?? usage.completion_tokens ?? 0,
  }
}

export function stageRunApiUsageTotals(stageRun: StageRun): { costUsd: number } {
  const usage = stageRun.api_usage

  if (!usage || typeof usage !== 'object' || Array.isArray(usage)) {
    return { costUsd: 0 }
  }

  const totals = (usage as { totals?: Record<string, unknown> }).totals

  if (!totals || typeof totals !== 'object') {
    return { costUsd: 0 }
  }

  const costUsd = typeof totals.cost_usd === 'number' ? totals.cost_usd : 0

  return { costUsd }
}

export function stageRunCostUsd(stageRun: StageRun): number {
  const stored = typeof stageRun.cost_usd === 'number' ? stageRun.cost_usd : 0

  if (stored > 0) {
    return stored
  }

  return stageRunApiUsageTotals(stageRun).costUsd
}

export function productionRunCostUsd(
  run: ProductionRun,
  stageRuns: StageRun[] = [],
): number {
  const rolledUp = typeof run.cost_usd === 'number' ? run.cost_usd : 0
  const fromStages = stageRuns.reduce((total, stageRun) => total + stageRunCostUsd(stageRun), 0)
  return Math.max(rolledUp, fromStages)
}

export function sumWorkspaceCostUsd(
  productionRuns: ProductionRun[],
  stageRunsByRunId: Record<string, StageRun[]>,
): number {
  return productionRuns.reduce(
    (total, run) => total + productionRunCostUsd(run, stageRunsByRunId[run.id] ?? []),
    0,
  )
}

// Single source of truth for pipeline-step display names, shared by the
// production-run step list (pipelineStepLabel) and the API-request log
// (stageRunDisplayName / apiRequestStageLabel) so both views always agree.
const PIPELINE_STEP_LABELS: Record<string, string> = {
  store: 'Store Source',
  parse: 'Parse Document',
  'normalize-document': 'Normalize',
  'trim-document-boundaries': 'Trim Document',
  'structure-document': 'Structure',
  'restyle-figures': 'Restyle Figures',
  'validate-structure': 'Validate',
  chunk: 'Chunk Document',
  'source-research': 'Source Research',
  'web-enrichment': 'Web Enrichment',
  'transcribe-wiki-notes': 'Transcribe Wiki Notes',
  'structure-wiki-notes': 'Structure Wiki Notes',
  'create-ebook': 'Create EBook',
  'generate-narration': 'Generate Narration',
  'export-wiki-json': 'Export Wiki JSON',
  'generate-diagrams': 'Generate Diagrams',
  'generate-images': 'Generate Images',
  'generate-text': 'Generate Text',
  'introduce-theme': 'Introduce Theme',
  'organize-components': 'Organize Components',
  'orchestrate-layout': 'Orchestrate Layout',
  'render-pdf': 'Render PDF',
  'generate-flashcards': 'Generate Flashcards',
  'generate-questions': 'Generate Questions',
  'generate-scenarios': 'Generate Scenarios',
  'attach-visuals': 'Attach Images',
}

export function stageRunDisplayName(stageRun: StageRun): string {
  return apiRequestStageLabel(stageRun.stage_id) ?? stageRun.stage_id
    .split('-')
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(' ')
}

const API_REQUEST_STAGES: Record<string, { tool: string }> = {
  parse: { tool: 'LlamaParse' },
  'normalize-document': { tool: 'Local' },
  'trim-document-boundaries': { tool: 'Local' },
  'structure-document': { tool: 'Local' },
  'validate-structure': { tool: 'Local' },
  'source-research': { tool: 'OpenAI' },
  'web-enrichment': { tool: 'Claude' },
  'transcribe-wiki-notes': { tool: 'LlamaParse' },
  'structure-wiki-notes': { tool: 'OpenAI' },
  'create-ebook': { tool: 'Local' },
  'generate-narration': { tool: 'Speechify' },
  'export-wiki-json': { tool: 'Local' },
  // Study Material models are chosen per workspace or per component, so the
  // tool label comes from the recorded API calls.
  'generate-diagrams': { tool: '' },
  'generate-images': { tool: '' },
  'generate-text': { tool: '' },
  'orchestrate-layout': { tool: '' },
  'generate-flashcards': { tool: 'Claude' },
  'generate-questions': { tool: 'Claude' },
  'generate-scenarios': { tool: 'Claude' },
  'attach-visuals': { tool: 'Local' },
}

const API_PROVIDER_LABELS: Record<string, string> = {
  tavily: 'Tavily',
  llamaparse: 'LlamaParse',
  openai: 'OpenAI',
  anthropic: 'Claude',
  google: 'Gemini',
  elevenlabs: 'ElevenLabs',
  speechify: 'Speechify',
  cartesia: 'Cartesia',
}

function apiUsageRecord(stageRun: StageRun): Record<string, unknown> | null {
  const usage = stageRun.api_usage
  if (!usage || typeof usage !== 'object' || Array.isArray(usage)) return null
  return usage as Record<string, unknown>
}

export function stageRunApiCalls(stageRun: StageRun): Record<string, unknown>[] {
  const usage = apiUsageRecord(stageRun)
  const calls = usage?.calls
  if (!Array.isArray(calls)) return []
  return calls.filter((call): call is Record<string, unknown> => Boolean(call) && typeof call === 'object')
}

function providerToolLabel(provider: unknown): string | null {
  if (typeof provider !== 'string' || !provider.trim()) return null
  return API_PROVIDER_LABELS[provider.trim().toLowerCase()] ?? provider
}

function stringField(record: Record<string, unknown> | null | undefined, key: string): string {
  if (!record) return ''
  const value = record[key]
  return typeof value === 'string' ? value.trim() : ''
}

function modelToolLabel(model: string): string | null {
  const normalized = model.trim().toLowerCase()
  if (!normalized || normalized === 'unknown' || normalized === 'deterministic-passthrough') {
    return null
  }
  if (normalized.startsWith('eleven') || normalized.includes('elevenlabs')) return 'ElevenLabs'
  if (normalized.startsWith('sonic') || normalized.includes('cartesia')) return 'Cartesia'
  if (normalized.startsWith('simba') || normalized.includes('speechify')) return 'Speechify'
  if (normalized.includes('tts')) return 'Google TTS'
  if (normalized.includes('image')) {
    if (normalized.includes('gemini') || normalized.includes('google')) return 'Gemini Image'
    return 'OpenAI Image'
  }
  if (normalized === 'llamaparse') return 'LlamaParse'
  if (normalized.includes('claude') || normalized.includes('anthropic')) return 'Claude'
  if (normalized.includes('gpt') || normalized.includes('openai')) return 'OpenAI'
  if (normalized.includes('gemini') || normalized.includes('google')) return 'Gemini'
  return null
}

function callToolLabel(call: Record<string, unknown>, stageId: string): string | null {
  const fromModel = typeof call.model === 'string' ? modelToolLabel(call.model) : null
  if (fromModel) return fromModel

  const provider = typeof call.provider === 'string' ? call.provider.trim().toLowerCase() : ''
  if (stageId === 'generate-narration' && provider === 'google') return 'Google TTS'
  if (stageId === 'generate-images' && provider === 'google') return 'Gemini Image'
  if (stageId === 'generate-images' && provider === 'openai') return 'OpenAI Image'
  return providerToolLabel(call.provider)
}

function stageRunModelCandidates(stageRun: StageRun): string[] {
  return [
    (stageRun.model ?? '').trim(),
    stringField(stageRun.output, 'model_id'),
    stringField(stageRun.inputs, 'model_id'),
  ].filter((model) => model.length > 0)
}

export function apiRequestStageLabel(stageId: string): string | null {
  return API_REQUEST_STAGES[stageId] ? (PIPELINE_STEP_LABELS[stageId] ?? stageId) : null
}

export function stageRunApiToolLabel(stageRun: StageRun): string {
  const labels = new Set<string>()
  for (const call of stageRunApiCalls(stageRun)) {
    const label = callToolLabel(call, stageRun.stage_id)
    if (label) labels.add(label)
  }
  if (labels.size > 0) return [...labels].join(' · ')

  for (const model of stageRunModelCandidates(stageRun)) {
    const label = modelToolLabel(model)
    if (label) return label
  }

  const configuredTool = API_REQUEST_STAGES[stageRun.stage_id]?.tool
  if (configuredTool) return configuredTool
  return stageRun.model ?? '—'
}

export function stageRunCredits(stageRun: StageRun): number {
  const usage = apiUsageRecord(stageRun)
  const totals = usage?.totals
  if (totals && typeof totals === 'object' && !Array.isArray(totals)) {
    const creditCount = (totals as Record<string, unknown>).credit_count
    if (typeof creditCount === 'number' && creditCount > 0) return creditCount
  }

  let credits = 0
  for (const call of stageRunApiCalls(stageRun)) {
    const creditCount = call.credit_count
    if (typeof creditCount === 'number') credits += creditCount
  }

  if (credits > 0) return credits

  if (stageRun.stage_id === 'parse') {
    const pageCount = stageRun.output?.page_count
    if (typeof pageCount === 'number' && pageCount > 0) return pageCount
  }

  return 0
}

export function isApiRequestStageRun(stageRun: StageRun): boolean {
  if (!API_REQUEST_STAGES[stageRun.stage_id]) return false
  if (stageRun.model === 'deterministic-passthrough') return false

  // Narration is billed via TTS characters, not LLM tokens — surface
  // in-flight runs so the API log can show live "N/M segments" progress.
  if (
    stageRun.stage_id === 'generate-narration' &&
    (stageRun.status === 'running' || stageRun.status === 'queued')
  ) {
    return true
  }

  const tokens = stageRunTokens(stageRun)
  if (tokens.in + tokens.out > 0) return true
  if (stageRunApiCalls(stageRun).length > 0) return true
  if (stageRunCredits(stageRun) > 0) return true

  const model = (stageRun.model ?? '').trim().toLowerCase()
  if (model && model !== 'unknown') return true
  // Failed TTS and image calls keep the model on the progress output when the
  // stage row itself never got a model column.
  if (modelToolLabel(stringField(stageRun.output, 'model_id'))) return true

  return false
}

export function flattenApiRequests(
  runs: ProductionRun[],
  stageRunsByRunId: Record<string, StageRun[]>,
  sources: Source[],
): StageRunWithContext[] {
  return flattenStageRuns(runs, stageRunsByRunId, sources).filter(isApiRequestStageRun)
}

export function pipelineStepLabel(step: PipelineStep): string {
  return (
    PIPELINE_STEP_LABELS[step.step] ??
    step.step
      .split('-')
      .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
      .join(' ')
  )
}

export type PipelineStepDisplayStatus = 'completed' | 'running' | 'failed' | 'queued'

export function pipelineStepDisplayStatus(
  step: PipelineStep,
  pipeline: PipelineStep[],
  stageRuns: StageRun[],
  runStatus: string,
): PipelineStepDisplayStatus {
  if (step.status === 'completed') return 'completed'
  if (step.status === 'failed') return 'failed'

  if (step.stage_id) {
    const activeStageRun = stageRuns.find(
      (stageRun) =>
        stageRun.stage_id === step.stage_id &&
        (stageRun.status === 'running' || stageRun.status === 'queued'),
    )
    if (activeStageRun) {
      return activeStageRun.status === 'running' ? 'running' : 'queued'
    }

    const failedStageRun = stageRuns.find(
      (stageRun) => stageRun.stage_id === step.stage_id && stageRun.status === 'failed',
    )
    if (failedStageRun) return 'failed'
  }

  if (runStatus === 'running' || runStatus === 'queued') {
    const currentStep = pipeline.find(
      (pipelineStep) => pipelineStep.status !== 'completed' && pipelineStep.status !== 'failed',
    )
    if (currentStep?.step === step.step) {
      return runStatus === 'running' ? 'running' : 'queued'
    }
  }

  return 'queued'
}

export function pipelineStepDetail(
  step: PipelineStep,
  pipeline: PipelineStep[],
  stageRuns: StageRun[],
  runStatus: string,
): string {
  if (step.stage_id) {
    const pausedRun = stageRuns.find(
      (stageRun) => stageRun.stage_id === step.stage_id && stageRunResumeAt(stageRun),
    )
    if (pausedRun) return stageRunSummary(pausedRun)
  }

  if (step.detail) return step.detail

  if (step.stage_id) {
    const narrationRun = [...stageRuns]
      .reverse()
      .find((stageRun) => stageRun.stage_id === step.stage_id)
    if (narrationRun && narrationSegmentProgress(narrationRun)) {
      return stageRunSummary(narrationRun)
    }

    const activeStageRun = stageRuns.find(
      (stageRun) =>
        stageRun.stage_id === step.stage_id &&
        (stageRun.status === 'running' || stageRun.status === 'queued'),
    )
    if (activeStageRun) return stageRunSummary(activeStageRun)
  }

  const displayStatus = pipelineStepDisplayStatus(step, pipeline, stageRuns, runStatus)
  if (displayStatus === 'running') return 'In progress…'
  if (displayStatus === 'queued') return 'Queued.'
  return displayStatus.charAt(0).toUpperCase() + displayStatus.slice(1)
}

export function artifactModule(artifact: Artifact): string {
  const manifest = artifact.manifest
  if (typeof manifest.module === 'string') return manifest.module
  if (
    artifact.artifact_type === 'electronic_book' ||
    artifact.artifact_type === 'narration_audio' ||
    artifact.artifact_type === 'wiki_json' ||
    artifact.artifact_type === 'study_material' ||
    artifact.artifact_type === 'audiobook' ||
    artifact.artifact_type === 'uploaded'
  ) {
    return 'mathesys'
  }
  return 'intellex'
}

export interface SourceDisplay {
  id: string
  filename: string
  title: string
  bibliographicTitle: string | null
  identifier: string | null
  documentType: string | null
  issuingAuthority: string | null
  purpose: string | null
  audience: string | null
  mimeLabel: string
  sizeLabel: string
  pages: number | null
  segments: number | null
  confidence: number | null
  status: string
  uploadedAt: string
  isStructuredData: boolean
}

export const STRUCTURED_DATA_LABEL = 'Structured data'

export function mapSourceDisplay(source: Source): SourceDisplay {
  const isStructuredData = source.source_kind === 'structured_data'
  const awaitingFile = source.status === 'awaiting_file'
  return {
    id: source.id,
    filename: source.filename,
    title: sourceDisplayName(source),
    bibliographicTitle: sourceBibliographicTitle(source),
    identifier: sourceIdentifier(source),
    documentType: isStructuredData ? STRUCTURED_DATA_LABEL : sourceDocumentType(source),
    issuingAuthority: sourceIssuingAuthority(source),
    purpose: sourcePurpose(source),
    audience: sourceAudience(source),
    mimeLabel: awaitingFile ? '—' : mimeLabel(source.mime_type),
    sizeLabel: awaitingFile ? '—' : formatBytes(source.file_size_bytes),
    pages: sourcePages(source),
    segments: sourceSegments(source),
    confidence: sourceConfidence(source),
    status: source.status,
    uploadedAt: source.created_at,
    isStructuredData,
  }
}

export interface StageRunWithContext extends StageRun {
  runId: string
  runLabel: string
}

export function flattenStageRuns(
  runs: ProductionRun[],
  stageRunsByRunId: Record<string, StageRun[]>,
  sources: Source[],
): StageRunWithContext[] {
  return runs
    .flatMap((run) =>
      (stageRunsByRunId[run.id] ?? []).map((stageRun) => ({
        ...stageRun,
        runId: run.id,
        runLabel: productionRunLabel(run, sources),
      })),
    )
    .sort((a, b) => {
      const aTime = a.started_at ? new Date(a.started_at).getTime() : 0
      const bTime = b.started_at ? new Date(b.started_at).getTime() : 0
      return bTime - aTime
    })
}
