import { useRef, useState, type FormEvent } from 'react'
import { usePhase } from '../../features/phase/phaseContext'
import { useWorkspace } from '../../features/workspace/workspaceContext'
import { useWorkspaceData } from '../../features/workspace/workspaceDataContext'
import { sourceTitle } from '../../lib/foundryMappers'
import { createKnowledgeProject, type KnowledgeHome } from '../../lib/knowledgeApi'
import {
  IMAGE_ACCEPT,
  MAX_QUESTION_IMAGES,
  imageStatus,
  mergeImages,
  questionImageNames,
} from '../../lib/questionPackImages'
import { ErrorBanner } from './ErrorBanner'

const EVERY_SOURCE = 'every-source'
// Vercel Functions reject request bodies over 4.5 MB.
const MAX_REQUEST_BYTES = 4.5 * 1024 * 1024

function errorMessage(caught: unknown, fallback: string): string {
  return caught instanceof Error ? caught.message : fallback
}

function formatMegabytes(bytes: number): string {
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
}

function sourceTitleFor(source: Parameters<typeof sourceTitle>[0] | undefined): string {
  return source ? sourceTitle(source) : ''
}

/** The JSON file name without its extension, else the source it belongs to. */
function projectTitle(files: File[], homeName: string): string {
  const notes = files.find((file) => file.name.toLowerCase().endsWith('.json')) ?? files[0]
  const fromFile = notes ? notes.name.replace(/\.[^.]+$/, '').replace(/[_-]+/g, ' ').trim() : ''
  return fromFile || homeName.trim() || 'Knowledge notes'
}

export function KnowledgeUploadForm({
  onClose,
  onBusyChange,
}: {
  onClose: () => void
  onBusyChange?: (busy: boolean) => void
}) {
  const { activeWorkspace } = useWorkspace()
  const { phase } = usePhase()
  const { sources } = useWorkspaceData()
  const documentSources = sources.filter((source) => source.source_kind !== 'structured_data')
  const [home, setHome] = useState<KnowledgeHome>({
    kind: 'source',
    sourceId: documentSources[0]?.id ?? '',
  })
  const [file, setFile] = useState<File | null>(null)
  const [images, setImages] = useState<File[]>([])
  const [neededImages, setNeededImages] = useState<string[]>([])
  const [imageNotice, setImageNotice] = useState<string | null>(null)
  const imageInputRef = useRef<HTMLInputElement>(null)
  const pickedFileRef = useRef<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const selectedSourceId = home.kind === 'source'
    ? documentSources.find((source) => source.id === home.sourceId)?.id ?? documentSources[0]?.id ?? ''
    : ''
  const isJson = file !== null && file.name.toLowerCase().endsWith('.json')
  const files = file ? [file, ...(isJson ? images : [])] : []
  const status = imageStatus(isJson ? neededImages : [], isJson ? images : [])
  const totalBytes = files.reduce((sum, item) => sum + item.size, 0)
  const tooLarge = totalBytes > MAX_REQUEST_BYTES
  const homeReady = home.kind === 'sources' || selectedSourceId.length > 0
  const hasContent = files.length > 0
  const ready = homeReady && hasContent && status.missing.length === 0 && !tooLarge

  const pickFile = (next: File | null) => {
    pickedFileRef.current = next
    setFile(next)
    setNeededImages([])
    if (!next || !next.name.toLowerCase().endsWith('.json')) return
    next
      .text()
      .then((text) => {
        if (pickedFileRef.current === next) setNeededImages(questionImageNames(text))
      })
      .catch(() => undefined)
  }

  const addImages = (picked: File[]) => {
    const { files: next, dropped } = mergeImages(images, picked)
    setImages(next)
    setImageNotice(dropped > 0 ? `Only ${MAX_QUESTION_IMAGES} images fit. ${dropped} not added.` : null)
    if (imageInputRef.current) imageInputRef.current.value = ''
  }

  const homeName = home.kind === 'sources'
    ? 'Sources'
    : sourceTitleFor(documentSources.find((source) => source.id === selectedSourceId))

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!ready || !activeWorkspace || isSubmitting) return
    const nextHome: KnowledgeHome = home.kind === 'sources'
      ? { kind: 'sources' }
      : { kind: 'source', sourceId: selectedSourceId }
    setIsSubmitting(true)
    onBusyChange?.(true)
    setError(null)
    try {
      await createKnowledgeProject(activeWorkspace.id, {
        title: projectTitle(files, homeName),
        home: nextHome,
        files,
      }, phase)
      onClose()
    } catch (caught) {
      setError(errorMessage(caught, 'Could not import this file.'))
      setIsSubmitting(false)
      onBusyChange?.(false)
    }
  }

  return (
      <form className="as-console__dialog-form" onSubmit={(event) => void handleSubmit(event)}>
        {error ? <ErrorBanner message={error} /> : null}
        <label className="as-console__field-label" htmlFor="knowledge-source">
          Source
        </label>
        <select
          id="knowledge-source"
          className="as-console__select"
          value={home.kind === 'sources' ? EVERY_SOURCE : selectedSourceId}
          disabled={isSubmitting}
          onChange={(event) => {
            const value = event.target.value
            setHome(value === EVERY_SOURCE ? { kind: 'sources' } : { kind: 'source', sourceId: value })
          }}
        >
          <option value={EVERY_SOURCE}>Every source named in the file</option>
          {documentSources.length === 0 ? <option value="">No sources yet</option> : null}
          {documentSources.map((source) => (
            <option key={source.id} value={source.id}>
              {sourceTitle(source)}
            </option>
          ))}
        </select>
        {home.kind === 'sources' ? (
          <p className="dsn-hint">Each question's term must be the source title.</p>
        ) : (
          <p className="dsn-hint">The source this file belongs to.</p>
        )}
        <label className="as-console__field-label" htmlFor="knowledge-file">
          File
        </label>
        <input
          id="knowledge-file"
          className="as-wiki__input"
          type="file"
          accept=".json,.zip"
          disabled={isSubmitting}
          onChange={(event) => pickFile(event.target.files?.[0] ?? null)}
        />
        <p className="dsn-hint">
          Terms, lists, abbreviations, compares, and ELOs are written into the wiki. Questions become practice. A
          question pack with pictures can be a zip of the JSON and the images.
        </p>
        {isJson ? (
          <>
            <label className="as-console__field-label" htmlFor="knowledge-images">
              Question images
            </label>
            <input
              ref={imageInputRef}
              id="knowledge-images"
              className="as-wiki__input"
              type="file"
              multiple
              accept={IMAGE_ACCEPT}
              disabled={isSubmitting || images.length >= MAX_QUESTION_IMAGES}
              onChange={(event) => addImages(event.target.files ? Array.from(event.target.files) : [])}
            />
            <div className="kproj-file">
              <span className="kproj-file__name">
                {images.length} of {MAX_QUESTION_IMAGES}
              </span>
              {images.length > 0 ? (
                <button
                  type="button"
                  className="kproj-file__clear"
                  disabled={isSubmitting}
                  onClick={() => {
                    setImages([])
                    setImageNotice(null)
                    if (imageInputRef.current) imageInputRef.current.value = ''
                  }}
                >
                  Clear all
                </button>
              ) : null}
            </div>
            {images.length > 0 ? (
              <ul className="kproj-images">
                {images.map((image) => (
                  <li key={image.name} className={status.unused.includes(image.name) ? 'is-unused' : undefined}>
                    <span>{image.name}</span>
                    {status.unused.includes(image.name) ? <span className="kproj-images__tag">Not used</span> : null}
                    <button
                      type="button"
                      className="kproj-file__clear"
                      aria-label={`Remove ${image.name}`}
                      disabled={isSubmitting}
                      onClick={() => setImages(images.filter((item) => item !== image))}
                    >
                      Remove
                    </button>
                  </li>
                ))}
              </ul>
            ) : null}
            <p className={`dsn-hint${status.missing.length > 0 ? ' is-error' : ''}`}>
              {neededImages.length === 0
                ? 'No question in this file names an image.'
                : `${status.attached.length} of ${neededImages.length} images attached.`}
              {status.missing.length > 0 ? ` Missing: ${status.missing.join(', ')}.` : ''}
            </p>
            {imageNotice ? <p className="dsn-hint is-error">{imageNotice}</p> : null}
            <p className="dsn-hint">
              Add up to {MAX_QUESTION_IMAGES} PNG, JPEG, or WebP images. Each file name has to match the image filename
              on its question.
            </p>
          </>
        ) : null}
        {tooLarge ? (
          <p className="dsn-hint is-error">
            This upload is {formatMegabytes(totalBytes)}. The limit is {formatMegabytes(MAX_REQUEST_BYTES)}. Shrink the
            images or split the file.
          </p>
        ) : null}
        <div className="as-console__dialog-actions">
          <button
            type="button"
            className="as-console__cta as-console__cta--ghost"
            onClick={onClose}
            disabled={isSubmitting}
          >
            Cancel
          </button>
          <button type="submit" className="as-console__cta" disabled={isSubmitting || !ready}>
            {isSubmitting ? 'Uploading…' : 'Upload'}
          </button>
        </div>
      </form>
  )
}
