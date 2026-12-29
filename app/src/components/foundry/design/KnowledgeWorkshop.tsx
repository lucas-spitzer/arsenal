import { useCallback, useEffect, useState } from 'react'
import { usePhase } from '../../../features/phase/phaseContext'
import { useWorkspace } from '../../../features/workspace/workspaceContext'
import { useWorkspaceData } from '../../../features/workspace/workspaceDataContext'
import {
  activeKnowledgeRunId,
  attachKnowledgeVisuals,
  deleteKnowledgeProject,
  getKnowledgeProject,
  listKnowledgeProjects,
  uploadPlanVisual,
  type KnowledgeDraftItem,
  type KnowledgeProjectDetail,
  type KnowledgeProjectSummary,
} from '../../../lib/knowledgeApi'
import { ErrorBanner } from '../ErrorBanner'
import { FoundryDialog } from '../FoundryDialog'
import { Loader } from '../../shared/Loader'
import { KnowledgeComposer } from './KnowledgeComposer'
import { RunSteps } from './RunSteps'

type KnowledgeView = { kind: 'list' } | { kind: 'project'; id: string }

const POLL_MS = 3000
const KINDS = ['icon', 'diagram', 'example'] as const
const FLASHCARD_PLACEMENTS = [
  { value: 'back', label: 'Back, instead of the definition' },
  { value: 'front', label: 'Front, instead of the label' },
  { value: 'beside', label: 'Beside the text' },
] as const

function errorMessage(caught: unknown, fallback: string): string {
  return caught instanceof Error ? caught.message : fallback
}

export function KnowledgeWorkshop({ onShowStudy, onShowContent }: { onShowContent: () => void; onShowStudy: () => void }) {
  const [view, setView] = useState<KnowledgeView>({ kind: 'list' })
  if (view.kind === 'project') {
    return (
      <KnowledgeProject
        projectId={view.id}
        onBack={() => setView({ kind: 'list' })}
        onShowStudy={onShowStudy} onShowContent={onShowContent}
      />
    )
  }
  return <KnowledgeList onOpen={(id) => setView({ kind: 'project', id })} onShowStudy={onShowStudy} onShowContent={onShowContent} />
}

function ProductSwitch({ knowledge, onShowStudy, onShowContent }: { onShowContent: () => void; knowledge: boolean; onShowStudy: () => void }) {
  return (
    <div className="kproj-switch" role="tablist" aria-label="Forge Knowledge">
      <button type="button" role="tab" aria-selected={!knowledge} onClick={onShowStudy}>
        Study material
      </button>
      <button type="button" role="tab" aria-selected={knowledge} className="is-active">
        Knowledge
      </button>
      <button type="button" role="tab" aria-selected={false} onClick={onShowContent}>
        Content
      </button>
    </div>
  )
}

function KnowledgeList({
  onOpen,
  onShowStudy,
  onShowContent,
}: {
  onOpen: (id: string) => void
  onShowStudy: () => void
  onShowContent: () => void
}) {
  const { activeWorkspace } = useWorkspace()
  const { phase } = usePhase()
  const [projects, setProjects] = useState<KnowledgeProjectSummary[] | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!activeWorkspace) return
    let cancelled = false
    listKnowledgeProjects(activeWorkspace.id, phase)
      .then((rows) => {
        if (!cancelled) setProjects(rows)
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(errorMessage(caught, 'Could not load knowledge projects.'))
      })
    return () => {
      cancelled = true
    }
  }, [activeWorkspace, phase])

  return (
    <>
      <header className="as-console__header">
        <div>
          <div className="as-console__eyebrow">Knowledge</div>
          <h2>Design Forge</h2>
        </div>
        <ProductSwitch knowledge onShowStudy={onShowStudy} onShowContent={onShowContent} />
      </header>
      <div className="as-console__scroll">
        {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}
        {projects === null ? (
          <Loader label="Loading knowledge projects" size="sm" />
        ) : projects.length === 0 ? (
          <div className="as-console__empty">
            <p>No knowledge projects yet. Use Upload source on Source Intelligence and choose Data.</p>
          </div>
        ) : (
          <ul className="kproj-list">
            {projects.map((project) => (
              <li key={project.id}>
                <button type="button" className="kproj-list__item" onClick={() => onOpen(project.id)}>
                  <span>{project.title}</span>
                  <span className="kproj-list__status">{project.status}</span>
                </button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </>
  )
}

function KnowledgeProject({
  projectId,
  onBack,
  onShowStudy,
  onShowContent,
}: {
  projectId: string
  onBack: () => void
  onShowStudy: () => void
  onShowContent: () => void
}) {
  const { refresh } = useWorkspaceData()
  const [project, setProject] = useState<KnowledgeProjectDetail | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [deleteOpen, setDeleteOpen] = useState(false)
  const [isDeleting, setIsDeleting] = useState(false)
  const status = project?.status

  const reload = useCallback(() => {
    getKnowledgeProject(projectId)
      .then(setProject)
      .catch((caught: unknown) => setError(errorMessage(caught, 'Could not load the project.')))
  }, [projectId])

  useEffect(reload, [reload])

  useEffect(() => {
    if (status !== 'structuring' && status !== 'drafting') return
    const intervalId = window.setInterval(reload, POLL_MS)
    return () => window.clearInterval(intervalId)
  }, [status, reload])

  useEffect(() => {
    if (status === 'composing' || status === 'ready' || status === 'failed') void refresh()
  }, [status, refresh])

  if (!project) {
    return (
      <div className="as-console__scroll">
        {error ? <ErrorBanner message={error} /> : <Loader label="Loading" size="sm" />}
      </div>
    )
  }

  const runId = activeKnowledgeRunId(project)
  if (project.status === 'structuring' || project.status === 'drafting') {
    const label = project.status === 'structuring' ? 'Structuring notes into wiki entries' : 'Drafting study items'
    return (
      <>
        <header className="as-console__header">
          <div>
            <div className="as-console__eyebrow">Knowledge</div>
            <h2>Design Forge</h2>
          </div>
          <div className="dsn-header-actions">
            <button type="button" className="as-console__cta as-console__cta--ghost" onClick={onBack}>
              All projects
            </button>
          </div>
        </header>
        <div className="as-console__scroll">
          <h3 className="kproj-doc-title">{project.title}</h3>
          <section className="as-console__panel">
            <Loader label={label} />
            <p className="dsn-hint">Progress also shows in Production Operations.</p>
          </section>
          <RunSteps runId={runId} />
        </div>
      </>
    )
  }

  return (
    <>
      <header className="as-console__header">
        <div>
          <div className="as-console__eyebrow">Knowledge</div>
          <h2>Design Forge</h2>
        </div>
        <ProductSwitch knowledge onShowStudy={onShowStudy} onShowContent={onShowContent} />
        <div className="dsn-header-actions">
          <button type="button" className="as-console__cta as-console__cta--ghost" onClick={onBack}>
            All projects
          </button>
          {project.status === 'composing' || project.status === 'failed' ? (
            <button
              type="button"
              className="as-console__cta as-console__cta--ghost dsn-cta--danger"
              onClick={() => setDeleteOpen(true)}
            >
              Delete
            </button>
          ) : null}
        </div>
      </header>
      <div className="as-console__scroll">
        <div className={project.status === 'ready' ? 'kproj-column' : undefined}>
          <h3 className="kproj-doc-title">{project.title}</h3>
          {error ? <ErrorBanner message={error} onDismiss={() => setError(null)} /> : null}
          {project.error ? <ErrorBanner message={project.error} /> : null}
          {project.status === 'failed' ? (
            <p className="dsn-hint">Structuring failed. Start a new project to try the notes again.</p>
          ) : null}
          {project.status === 'composing' ? (
            <KnowledgeComposer project={project} onChange={setProject} onError={setError} />
          ) : null}
          {project.status === 'ready' ? (
            <ReviewView project={project} onChange={setProject} onError={setError} onDone={onBack} />
          ) : null}
        </div>
      </div>
      <FoundryDialog
        title="Delete knowledge draft"
        open={deleteOpen}
        onClose={() => {
          if (!isDeleting) setDeleteOpen(false)
        }}
      >
        <p className="as-console__confirm-copy">
          Delete "{project.title}"? Wiki entries already saved stay in the library.
        </p>
        <div className="as-console__dialog-actions">
          <button
            type="button"
            className="as-console__cta as-console__cta--ghost"
            onClick={() => setDeleteOpen(false)}
            disabled={isDeleting}
            autoFocus
          >
            Cancel
          </button>
          <button
            type="button"
            className="as-console__cta"
            disabled={isDeleting}
            onClick={() => {
              if (isDeleting) return
              setIsDeleting(true)
              setError(null)
              void deleteKnowledgeProject(project.id)
                .then(() => {
                  void refresh()
                  onBack()
                })
                .catch((caught: unknown) => {
                  setError(errorMessage(caught, 'Could not delete.'))
                  setIsDeleting(false)
                  setDeleteOpen(false)
                })
            }}
          >
            {isDeleting ? 'Deleting…' : 'Delete'}
          </button>
        </div>
      </FoundryDialog>
    </>
  )
}

function ReviewView({
  project,
  onChange,
  onError,
  onDone,
}: {
  project: KnowledgeProjectDetail
  onChange: (project: KnowledgeProjectDetail) => void
  onError: (message: string) => void
  onDone: () => void
}) {
  const [isBusy, setIsBusy] = useState(false)
  const hasImage = project.items.some((item) => item.visual != null)
  const actionLabel = isBusy ? 'Saving…' : 'Save and finish'

  return (
    <div className="kproj-compose">
      <div className="kproj-switches">
        {hasImage ? null : (
          <p className="dsn-hint">These questions are saved. Images are optional.</p>
        )}
        <button
          type="button"
          className="as-console__cta"
          disabled={isBusy}
          onClick={() => {
            setIsBusy(true)
            void attachKnowledgeVisuals(project.id)
              .then((next) => {
                onChange(next)
                onDone()
              })
              .catch((caught: unknown) => onError(errorMessage(caught, 'Could not update images.')))
              .finally(() => setIsBusy(false))
          }}
        >
          {actionLabel}
        </button>
      </div>
      <ul className="kproj-entries">
        {project.items.map((item) => (
          <ReviewItem key={item.plan_id} projectId={project.id} item={item} onChange={onChange} onError={onError} />
        ))}
      </ul>
    </div>
  )
}

function ReviewItem({
  projectId,
  item,
  onChange,
  onError,
}: {
  projectId: string
  item: KnowledgeDraftItem
  onChange: (project: KnowledgeProjectDetail) => void
  onError: (message: string) => void
}) {
  const placement = item.item_type === 'flashcard' ? 'back' : item.item_type === 'question' ? 'stem' : 'situation'
  const [kind, setKind] = useState(item.visual?.kind ?? 'diagram')
  const [chosenPlacement, setChosenPlacement] = useState(item.visual?.placement ?? placement)
  const [alt, setAlt] = useState(item.visual?.alt ?? '')

  return (
    <li className="kproj-entry">
      <p className="kproj-entry__meta">{item.item_type}</p>
      <strong>{item.title}</strong>
      <p>{item.body}</p>
      {item.visual?.url ? <img src={item.visual.url} alt={item.visual.alt || item.title} /> : null}
      <div className="kproj-visual">
        <label>
          Kind
          <select className="as-wiki__input kproj-select" value={kind} onChange={(event) => setKind(event.target.value)}>
            {KINDS.map((value) => (
              <option key={value} value={value}>
                {value}
              </option>
            ))}
          </select>
        </label>
        {item.item_type === 'flashcard' ? (
          <label>
            Placement
            <select className="as-wiki__input kproj-select" value={chosenPlacement} onChange={(event) => setChosenPlacement(event.target.value)}>
              {FLASHCARD_PLACEMENTS.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p className="dsn-hint">{item.item_type === 'question' ? 'Shown above the question.' : 'Shown with the situation.'}</p>
        )}
        <label>
          Alt text
          <input className="as-wiki__input" value={alt} onChange={(event) => setAlt(event.target.value)} placeholder="Optional" />
        </label>
        <input
          type="file"
          accept="image/png,image/jpeg,image/webp"
          aria-label={`Image for ${item.title}`}
          onChange={(event) => {
            const file = event.target.files?.[0]
            if (!file) return
            void uploadPlanVisual(projectId, item.plan_id, {
              file,
              kind,
              placement: item.item_type === 'flashcard' ? chosenPlacement : placement,
              alt,
            })
              .then(onChange)
              .catch((caught: unknown) => onError(errorMessage(caught, 'Could not upload the image.')))
          }}
        />
      </div>
    </li>
  )
}
