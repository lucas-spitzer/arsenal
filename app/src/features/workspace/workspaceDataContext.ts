import { createContext, useContext } from 'react'
import type {
  Artifact,
  Flashcard,
  ProductionRun,
  Quiz,
  Scenario,
  StageRun,
  Source,
  WikiEntry,
  KnowledgeRunTitle,
  LibraryArtifactUploadRequest,
  LibraryArtifactUploadResult,
  ReferenceSourceRequest,
} from '../../lib/workspaceApi'

export interface WorkspaceDataContextValue {
  /** Document sources only. Structured data lives in `structuredSources`. */
  sources: Source[]
  structuredSources: Source[]
  productionRuns: ProductionRun[]
  stageRunsByRunId: Record<string, StageRun[]>
  artifacts: Artifact[]
  wikiEntries: WikiEntry[]
  flashcards: Flashcard[]
  quizzes: Quiz[]
  scenarios: Scenario[]
  knowledgeRunTitles: KnowledgeRunTitle[]
  isLoading: boolean
  error: string | null
  activeRunCount: number
  uploadSource: (file: File, details?: ReferenceSourceRequest) => Promise<Source>
  deleteSource: (sourceId: string) => Promise<void>
  createReferenceSource: (request: ReferenceSourceRequest) => Promise<Source>
  uploadStructuredData: (file: File) => Promise<Source>
  uploadLibraryArtifact: (request: LibraryArtifactUploadRequest) => Promise<LibraryArtifactUploadResult>
  uploadArtifact: (file: File) => Promise<Artifact>
  createProductionRun: (payload: {
    source_ids: string[]
    target_artifacts: string[]
    narration_restart_source_ids?: string[]
  }) => Promise<ProductionRun>
  deleteProductionRun: (runId: string) => Promise<void>
  downloadArtifact: (artifactId: string) => Promise<void>
  addWikiEntry: (entry: WikiEntry) => void
  refresh: () => Promise<void>
}

export const WorkspaceDataContext = createContext<WorkspaceDataContextValue | undefined>(
  undefined,
)

export function useWorkspaceData(): WorkspaceDataContextValue {
  const context = useContext(WorkspaceDataContext)

  if (!context) {
    throw new Error('useWorkspaceData must be used within WorkspaceDataProvider.')
  }

  return context
}
