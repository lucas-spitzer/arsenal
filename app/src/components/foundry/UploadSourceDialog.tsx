import { useState } from 'react'
import type { LibraryArtifactUploadRequest, ReferenceSourceRequest, Source } from '../../lib/workspaceApi'
import { ArtifactUploadForm } from './UploadArtifactsDialog'
import { ReferenceSourceForm } from './CreateSourceDialog'
import { FoundryDialog } from './FoundryDialog'
import { KnowledgeUploadForm } from './UploadKnowledgeDialog'

type SourceType = 'document' | 'artifact' | 'data'

const SOURCE_TYPES: { id: SourceType; label: string }[] = [
  { id: 'document', label: 'Document' },
  { id: 'artifact', label: 'Artifact' },
  { id: 'data', label: 'Data' },
]

export function UploadSourceDialog({
  open,
  sources,
  onClose,
  onUploadDocument,
  onUploadArtifact,
}: {
  open: boolean
  sources: Source[]
  onClose: () => void
  onUploadDocument: (file: File, request: ReferenceSourceRequest) => Promise<void>
  onUploadArtifact: (request: LibraryArtifactUploadRequest) => Promise<void>
}) {
  const [sourceType, setSourceType] = useState<SourceType>('document')
  const [busy, setBusy] = useState(false)

  const chooseType = (next: SourceType) => {
    if (busy || next === sourceType) return
    setSourceType(next)
  }

  return (
    <FoundryDialog title="Upload source" open={open} onClose={busy ? () => undefined : onClose}>
      <div className="as-console__dialog-form">
        <span className="as-console__field-label" id="upload-source-type-label">
          Source type
        </span>
        <div className="kproj-switch" role="tablist" aria-labelledby="upload-source-type-label">
          {SOURCE_TYPES.map((type) => (
            <button
              key={type.id}
              type="button"
              role="tab"
              aria-selected={sourceType === type.id}
              className={sourceType === type.id ? 'is-active' : undefined}
              disabled={busy}
              onClick={() => chooseType(type.id)}
            >
              {type.label}
            </button>
          ))}
        </div>
        {sourceType === 'document' ? (
          <ReferenceSourceForm
            key="document"
            idPrefix="upload-document"
            onClose={onClose}
            onUpload={onUploadDocument}
            onBusyChange={setBusy}
          />
        ) : null}
        {sourceType === 'artifact' ? (
          <ArtifactUploadForm
            key="artifact"
            sources={sources}
            onClose={onClose}
            onUpload={onUploadArtifact}
            onBusyChange={setBusy}
          />
        ) : null}
        {sourceType === 'data' ? (
          <KnowledgeUploadForm key="data" onClose={onClose} onBusyChange={setBusy} />
        ) : null}
      </div>
    </FoundryDialog>
  )
}
