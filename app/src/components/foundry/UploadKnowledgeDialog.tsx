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
import { useLessons } from '../../lib/useLessons'
import { ErrorBanner } from './ErrorBanner'

const EVERY_CLASS = 'every-class'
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

/** The JSON file name without its extension, else the book or class it belongs to. */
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
  const { lessons, isLoading: lessonsLoading } = useLessons(activeWorkspace?.id ?? null)
  const readySources = sources.filter((source) => source.status === 'ready')
  const [home, setHome] = useState<KnowledgeHome>({ kind: 'book', sourceId: readySources[0]?.id ?? '' })
  const [file, setFile] = useState<File | null>(null)
  const [fileInputKey, setFileInputKey] = useState(0)
  const [images, setImages] = useState<File[]>([])
  const [neededImages, setNeededImages] = useState<string[]>([])
  const [imageNotice, setImageNotice] = useState<string | null>(null)
  const imageInputRef = useRef<HTMLInputElement>(null)
  const pickedFileRef = useRef<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isSubmitting, setIsSubmitting] = useState(false)
  const isClass = home.kind === 'lesson' || home.kind === 'lessons'
  const selectedLessonId = home.kind === 'lesson'
    ? lessons.find((lesson) => lesson.id === home.lessonId)?.id ?? lessons[0]?.id ?? ''
    : ''
  const isJson = file !== null && file.name.toLowerCase().endsWith('.json')
  const files = file ? [file, ...(isJson ? images : [])] : []
  const status = imageStatus(isJson ? neededImages : [], isJson ? images : [])
  const totalBytes = files.reduce((sum, item) => sum + item.size, 0)
  const tooLarge = totalBytes > MAX_REQUEST_BYTES
  const homeReady = home.kind === 'book'
    ? home.sourceId.length > 0
    : home.kind === 'lessons' || selectedLessonId.length > 0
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

  const clearUploads = () => {
    pickFile(null)
    setImages([])
    setImageNotice(null)
    setFileInputKey((key) => key + 1)
    if (imageInputRef.current) imageInputRef.current.value = ''
  }

  const addImages = (picked: File[]) => {
    const { files: next, dropped } = mergeImages(images, picked)
    setImages(next)
    setImageNotice(dropped > 0 ? `Only ${MAX_QUESTION_IMAGES} images fit. ${dropped} not added.` : null)
    if (imageInputRef.current) imageInputRef.current.value = ''
  }

  const homeName = home.kind === 'book'
    ? sourceTitleFor(readySources.find((source) => source.id === home.sourceId))
    : home.kind === 'lessons'
      ? 'Classes'
      : lessons.find((lesson) => lesson.id === selectedLessonId)?.title ?? ''

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    if (!ready || !activeWorkspace || isSubmitting) return
    const nextHome: KnowledgeHome = home.kind === 'lesson'
      ? { kind: 'lesson', lessonId: selectedLessonId }
      : home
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
        <span className="as-console__field-label" id="knowledge-home-label">
          Belongs to
        </span>
        <div className="kproj-switch" role="tablist" aria-labelledby="knowledge-home-label">
          <button
            type="button"
            role="tab"
            aria-selected={home.kind === 'book'}
            className={home.kind === 'book' ? 'is-active' : undefined}
            disabled={isSubmitting}
            onClick={() => {
              if (home.kind === 'book') return
              setHome({ kind: 'book', sourceId: readySources[0]?.id ?? '' })
              clearUploads()
            }}
          >
            Book
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={isClass}
            className={isClass ? 'is-active' : undefined}
            disabled={isSubmitting}
            onClick={() => {
              if (isClass) return
              setHome({ kind: 'lesson', lessonId: lessons[0]?.id ?? '' })
              clearUploads()
            }}
          >
            Class
          </button>
        </div>
        {home.kind === 'book' ? (
          <>
            <label className="as-console__field-label" htmlFor="knowledge-source">
              Book
            </label>
            <select
              id="knowledge-source"
              className="as-console__select"
              value={home.sourceId}
              disabled={isSubmitting || readySources.length === 0}
              onChange={(event) => setHome({ kind: 'book', sourceId: event.target.value })}
            >
              {readySources.length === 0 ? <option value="">No ingested books</option> : null}
              {readySources.map((source) => (
                <option key={source.id} value={source.id}>
                  {sourceTitle(source)}
                </option>
              ))}
            </select>
            <p className="dsn-hint">The book this file belongs to.</p>
          </>
        ) : (
          <>
            <label className="as-console__field-label" htmlFor="knowledge-source">
              Class
            </label>
            <select
              id="knowledge-source"
              className="as-console__select"
              value={home.kind === 'lessons' ? EVERY_CLASS : selectedLessonId}
              disabled={isSubmitting}
              onChange={(event) => {
                const value = event.target.value
                setHome(value === EVERY_CLASS ? { kind: 'lessons' } : { kind: 'lesson', lessonId: value })
              }}
            >
              <option value={EVERY_CLASS}>Every class named in the file</option>
              {lessons.length === 0 ? (
                <option value="">{lessonsLoading ? 'Loading classes' : 'No classes yet'}</option>
              ) : null}
              {lessons.map((lesson) => (
                <option key={lesson.id} value={lesson.id}>
                  {lesson.title}
                </option>
              ))}
            </select>
            {home.kind === 'lessons' ? (
              <p className="dsn-hint">Each question's term must be the class title.</p>
            ) : null}
          </>
        )}
        <label className="as-console__field-label" htmlFor="knowledge-file">
          File
        </label>
        <input
          id="knowledge-file"
          key={fileInputKey}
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
