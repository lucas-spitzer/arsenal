import type { Phase } from '../features/phase/phase'
import { withPhase } from '../features/phase/phase'
import { apiRequest, apiRequestVoid } from './apiClient'

export type AssistantMode = 'discussion' | 'scenario'
export type DiscussionSubmode = 'socratic' | 'euclidean' | 'tbs'

export interface AssistantMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface Citation {
  kind: 'segment' | 'wiki' | 'lesson'
  label: string
  snippet: string
  similarity: number
  reader_link: string | null
  locator: Record<string, unknown>
}

export interface ScenarioEvaluation {
  passed: boolean
  score: number | null
  feedback: string
  met_criteria: string[]
  missed_criteria: string[]
}

export interface AssistantChatResponse {
  answer: string
  grounded: boolean
  citations: Citation[]
  evaluation: ScenarioEvaluation | null
}

export interface AssistantChatRequest {
  mode: AssistantMode
  submode?: DiscussionSubmode
  messages: AssistantMessage[]
  source_ids?: string[]
  lesson_ids?: string[]
  scenario_id?: string
}

export async function assistantChat(
  workspaceId: string,
  request: AssistantChatRequest,
): Promise<AssistantChatResponse> {
  return apiRequest<AssistantChatResponse>(
    `/workspaces/${workspaceId}/assistant/chat`,
    { method: 'POST', body: JSON.stringify(request) },
  )
}

// --- Persisted discussion threads -----------------------------------------

export interface DiscussionThread {
  id: string
  workspace_id: string
  title: string
  submode: DiscussionSubmode
  source_id: string | null
  /** Every document source in this phase and workspace. Mutually exclusive with source_id. */
  all_sources?: boolean
  /** Academy ELO class this thread focuses on ("Discuss this class"). */
  lesson_id?: string | null
  /** Wiki ELO the student asked about. The expected answer stays on the server. */
  wiki_entry_id?: string | null
  created_at: string
  updated_at: string
}

export interface DiscussionVisual {
  url: string | null
  alt: string
  width: number
  height: number
}

export interface DiscussionMessage {
  id: string
  thread_id: string
  role: 'user' | 'assistant'
  content: string
  citations: Citation[]
  visual?: DiscussionVisual | null
  created_at: string
}

export interface DiscussionThreadDetail extends DiscussionThread {
  messages: DiscussionMessage[]
}

export interface CreateThreadRequest {
  title: string
  submode?: DiscussionSubmode
  source_id?: string | null
  all_sources?: boolean
  lesson_id?: string | null
  wiki_entry_id?: string | null
  opening_question?: string | null
  seed_prompt?: string | null
}

export interface SendThreadMessageResponse {
  user_message: DiscussionMessage
  assistant_message: DiscussionMessage
  grounded: boolean
}

/** Thread names stay at five words. Longer text keeps its first five. */
export function threadTitle(value: string): string {
  const title = value.trim().split(/\s+/).filter(Boolean).slice(0, 5).join(' ')
  return title.replace(/[.,;:!?]+$/, '') || title
}

export async function listThreads(workspaceId: string, phase?: Phase | null): Promise<DiscussionThread[]> {
  return apiRequest<DiscussionThread[]>(withPhase(`/workspaces/${workspaceId}/assistant/threads`, phase))
}

export async function createThread(
  workspaceId: string,
  request: CreateThreadRequest,
  phase?: Phase | null,
): Promise<DiscussionThreadDetail> {
  return apiRequest<DiscussionThreadDetail>(
    withPhase(`/workspaces/${workspaceId}/assistant/threads`, phase),
    { method: 'POST', body: JSON.stringify(request) },
  )
}

export async function getThread(
  workspaceId: string,
  threadId: string,
): Promise<DiscussionThreadDetail> {
  return apiRequest<DiscussionThreadDetail>(
    `/workspaces/${workspaceId}/assistant/threads/${threadId}`,
  )
}

export async function updateThread(
  workspaceId: string,
  threadId: string,
  request: { title?: string; submode?: DiscussionSubmode },
): Promise<DiscussionThread> {
  return apiRequest<DiscussionThread>(
    `/workspaces/${workspaceId}/assistant/threads/${threadId}`,
    { method: 'PATCH', body: JSON.stringify(request) },
  )
}

export async function deleteThread(workspaceId: string, threadId: string): Promise<void> {
  await apiRequestVoid(
    `/workspaces/${workspaceId}/assistant/threads/${threadId}`,
    { method: 'DELETE' },
  )
}

export async function sendThreadMessage(
  workspaceId: string,
  threadId: string,
  content: string,
): Promise<SendThreadMessageResponse> {
  return apiRequest<SendThreadMessageResponse>(
    `/workspaces/${workspaceId}/assistant/threads/${threadId}/messages`,
    { method: 'POST', body: JSON.stringify({ content }) },
  )
}
