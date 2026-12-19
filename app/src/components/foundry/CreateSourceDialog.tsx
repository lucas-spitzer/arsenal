import { useState, type FormEvent } from 'react'
import type { ReferenceSourceRequest } from '../../lib/workspaceApi'
import { ErrorBanner } from './ErrorBanner'
import { FoundryDialog } from './FoundryDialog'

const DOCUMENT_FILE_ACCEPT = '.pdf,.md,.markdown,application/pdf,text/markdown'

export function ReferenceSourceForm({
  onClose,
  onCreate,
  onUpload,
  onBusyChange,
  idPrefix = 'reference-source',
}: {
  onClose: () => void
  onCreate?: (request: ReferenceSourceRequest) => Promise<void>
  onUpload?: (file: File, request: ReferenceSourceRequest) => Promise<void>
  onBusyChange?: (busy: boolean) => void
  idPrefix?: string
}) {
  const [name, setName] = useState('')
  const [background, setBackground] = useState('')
  const [documentType, setDocumentType] = useState('')
  const [issuingAuthority, setIssuingAuthority] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [isCreating, setIsCreating] = useState(false)
  const uploadsFile = onUpload !== undefined

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault()
    const trimmedName = name.trim()
    if (!trimmedName || isCreating) return
    if (uploadsFile && !file) return
    const request: ReferenceSourceRequest = {
      name: trimmedName,
      background: background.trim() || undefined,
      document_type: documentType.trim() || undefined,
      issuing_authority: issuingAuthority.trim() || undefined,
    }
    setIsCreating(true)
    onBusyChange?.(true)
    setError(null)
    try {
      if (onUpload && file) await onUpload(file, request)
      else if (onCreate) await onCreate(request)
      else throw new Error('Could not save that source.')
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : uploadsFile ? 'Upload failed.' : 'Could not create that source.')
      setIsCreating(false)
      onBusyChange?.(false)
    }
  }

  return (
      <form className="as-console__dialog-form" onSubmit={(event) => void handleSubmit(event)}>
        {error ? <ErrorBanner message={error} /> : null}
        <label className="as-console__field-label" htmlFor={`${idPrefix}-name`}>
          Name
        </label>
        <input
          id={`${idPrefix}-name`}
          className="as-wiki__input"
          value={name}
          disabled={isCreating}
          onChange={(event) => setName(event.target.value)}
          required
        />
        <label className="as-console__field-label" htmlFor={`${idPrefix}-background`}>
          Background
        </label>
        <textarea
          id={`${idPrefix}-background`}
          className="as-wiki__textarea"
          value={background}
          disabled={isCreating}
          rows={4}
          onChange={(event) => setBackground(event.target.value)}
        />
        <label className="as-console__field-label" htmlFor={`${idPrefix}-type`}>
          Document type
        </label>
        <input
          id={`${idPrefix}-type`}
          className="as-wiki__input"
          value={documentType}
          disabled={isCreating}
          onChange={(event) => setDocumentType(event.target.value)}
        />
        <label className="as-console__field-label" htmlFor={`${idPrefix}-authority`}>
          Issuing authority
        </label>
        <input
          id={`${idPrefix}-authority`}
          className="as-wiki__input"
          value={issuingAuthority}
          disabled={isCreating}
          onChange={(event) => setIssuingAuthority(event.target.value)}
        />
        {uploadsFile ? (
          <>
            <label className="as-console__field-label" htmlFor={`${idPrefix}-file`}>
              File
            </label>
            <input
              id={`${idPrefix}-file`}
              className="as-wiki__input"
              type="file"
              accept={DOCUMENT_FILE_ACCEPT}
              disabled={isCreating}
              onChange={(event) => setFile(event.target.files?.[0] ?? null)}
            />
          </>
        ) : null}
        <div className="as-console__dialog-actions">
          <button
            type="button"
            className="as-console__cta as-console__cta--ghost"
            onClick={onClose}
            disabled={isCreating}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="as-console__cta"
            disabled={isCreating || !name.trim() || (uploadsFile && !file)}
          >
            {uploadsFile ? (isCreating ? 'Uploading…' : 'Upload') : isCreating ? 'Creating…' : 'Create source'}
          </button>
        </div>
      </form>
  )
}

export function CreateSourceDialog({
  open,
  onClose,
  onCreate,
}: {
  open: boolean
  onClose: () => void
  onCreate: (request: ReferenceSourceRequest) => Promise<void>
}) {
  const [busy, setBusy] = useState(false)

  return (
    <FoundryDialog title="Create source" open={open} onClose={busy ? () => undefined : onClose}>
      <ReferenceSourceForm onClose={onClose} onCreate={onCreate} onBusyChange={setBusy} />
    </FoundryDialog>
  )
}
