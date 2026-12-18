import { apiRequest } from './apiClient'

export interface NdrSegment {
  id: string
  source_id: string
  workspace_id: string
  sequence_index: number
  kind: 'heading' | 'paragraph' | 'list_item' | 'table' | 'caption' | 'figure'
  text: string
  md?: string | null
  locator: Record<string, unknown>
  created_at: string
}

export interface ChapterSection {
  title: string
  level: number
  sequence_index: number
  heading_segment_id: string
  segment_ids: string[]
}

export interface DocumentChapter {
  id: string
  source_id: string
  workspace_id: string
  sequence_index: number
  title: string
  level: number
  segment_ids: string[]
  sections: ChapterSection[]
  created_at: string
}

type ListOptions = { signal?: AbortSignal }

const READER_PAGE_CONCURRENCY = 3

// First page, then up to three further pages at once. A short page ends the read.
async function collectPages<T>(
  pageSize: number,
  fetchPage: (offset: number) => Promise<T[]>,
): Promise<T[]> {
  const first = await fetchPage(0)
  if (first.length < pageSize) return first
  const rows = [...first]
  let offset = pageSize
  for (;;) {
    const offsets = Array.from(
      { length: READER_PAGE_CONCURRENCY },
      (_, index) => offset + index * pageSize,
    )
    const pages = await Promise.all(offsets.map((value) => fetchPage(value)))
    let filled = true
    for (const page of pages) {
      rows.push(...page)
      if (page.length < pageSize) {
        filled = false
        break
      }
    }
    if (!filled) return rows
    offset += READER_PAGE_CONCURRENCY * pageSize
  }
}

// Fetch every segment for a source, paging past the endpoint's 1000-row cap.
export async function listAllSourceSegments(
  workspaceId: string,
  sourceId: string,
  options: ListOptions = {},
): Promise<NdrSegment[]> {
  const pageSize = 1000
  return collectPages(pageSize, (offset) =>
    apiRequest<NdrSegment[]>(
      `/workspaces/${workspaceId}/sources/${sourceId}/segments?limit=${pageSize}&offset=${offset}`,
      { signal: options.signal },
    ),
  )
}

export async function listSourceChapters(
  workspaceId: string,
  sourceId: string,
  options: ListOptions = {},
): Promise<DocumentChapter[]> {
  return apiRequest<DocumentChapter[]>(
    `/workspaces/${workspaceId}/sources/${sourceId}/chapters`,
    { signal: options.signal },
  )
}

// Synthesized narration: one row per paragraph, usually sharing a chapter MP3,
// with word-level timings ({i, w, s, e} — word index, word, start/end seconds
// on that shared clip).
export interface NarrationWord {
  i: number
  w: string
  s: number
  e: number
  cs?: number
  ce?: number
}

export interface NarrationSegment {
  id: string
  source_id: string
  workspace_id: string
  chapter_id: string | null
  segment_id: string
  provider: string
  voice_id: string
  model_id: string
  text_hash: string
  duration_seconds: number
  audio_path?: string | null
  words: NarrationWord[]
  alignment_source: 'provider' | 'forced' | 'estimated'
  alignment_quality: Record<string, unknown>
  created_at: string
}

export interface NarrationAudio {
  narration_id: string
  segment_id: string
  audio_url: string
  expires_in: number
}

export function narrationPagePath(
  workspaceId: string,
  sourceId: string,
  page: { limit: number; offset: number; modelId?: string; voiceId?: string },
): string {
  const params = new URLSearchParams({
    limit: String(page.limit),
    offset: String(page.offset),
  })
  if (page.modelId && page.voiceId) {
    params.set('model_id', page.modelId)
    params.set('voice_id', page.voiceId)
  }
  return `/workspaces/${workspaceId}/sources/${sourceId}/narration?${params.toString()}`
}

export async function listSourceNarration(
  workspaceId: string,
  sourceId: string,
  options: ListOptions = {},
): Promise<NarrationSegment[]> {
  const pageSize = 2000
  const first = await apiRequest<NarrationSegment[]>(
    narrationPagePath(workspaceId, sourceId, { limit: pageSize, offset: 0 }),
    { signal: options.signal },
  )
  if (first.length < pageSize || !first[0]) return first
  const modelId = first[0].model_id
  const voiceId = first[0].voice_id
  const rest = await collectPages(pageSize, (offset) =>
    apiRequest<NarrationSegment[]>(
      narrationPagePath(workspaceId, sourceId, {
        limit: pageSize,
        offset: pageSize + offset,
        modelId,
        voiceId,
      }),
      { signal: options.signal },
    ),
  )
  return [...first, ...rest]
}

export async function getNarrationAudioUrl(
  workspaceId: string,
  sourceId: string,
  narrationId: string,
): Promise<NarrationAudio> {
  return apiRequest<NarrationAudio>(
    `/workspaces/${workspaceId}/sources/${sourceId}/narration/${narrationId}/audio`,
  )
}
