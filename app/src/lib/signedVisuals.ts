import { useEffect, useState } from 'react'

type AssessmentVisualKind = 'flashcard' | 'quiz' | 'scenario'
type VisualWithUrl = { url: string | null }

const SIGN_TTL_MS = 50 * 60 * 1000

type CachedUrl = { url: string; expiresAt: number }
const signedUrls = new Map<string, CachedUrl>()

export function applySignedUrls<T extends { id: string; visual?: VisualWithUrl | null }>(
  rows: T[],
  urls: ReadonlyMap<string, string>,
): T[] {
  return rows.map((row) => {
    const url = urls.get(row.id)
    if (!row.visual || row.visual.url || !url) return row
    return { ...row, visual: { ...row.visual, url } }
  })
}

function cacheKey(kind: AssessmentVisualKind, id: string): string {
  return `${kind}:${id}`
}

function freshUrl(key: string): string | null {
  const hit = signedUrls.get(key)
  if (!hit || hit.expiresAt <= Date.now()) return null
  return hit.url
}

export function useSignedVisuals<T extends { id: string; visual?: VisualWithUrl | null }>(
  workspaceId: string | null,
  kind: AssessmentVisualKind,
  rows: T[],
): T[] {
  const [signed, setSigned] = useState<ReadonlyMap<string, string>>(() => new Map())
  const pendingKey = rows
    .filter((row) => row.visual && !row.visual.url && !freshUrl(cacheKey(kind, row.id)))
    .map((row) => row.id)
    .join(',')

  useEffect(() => {
    if (!workspaceId || pendingKey.length === 0) return
    let cancelled = false
    const ids = pendingKey.split(',')
    void import('./workspaceApi')
      .then(({ signAssessmentVisuals }) => signAssessmentVisuals(workspaceId, kind, ids))
      .then((visuals) => {
        const expiresAt = Date.now() + SIGN_TTL_MS
        for (const visual of visuals) {
          signedUrls.set(cacheKey(kind, visual.id), { url: visual.url, expiresAt })
        }
        if (!cancelled) {
          setSigned((current) => {
            const next = new Map(current)
            for (const visual of visuals) next.set(visual.id, visual.url)
            return next
          })
        }
      })
      .catch(() => {
        // Study text still works when a signature request fails.
      })
    return () => {
      cancelled = true
    }
  }, [workspaceId, kind, pendingKey])

  const urls = new Map(signed)
  for (const row of rows) {
    const cached = freshUrl(cacheKey(kind, row.id))
    if (cached) urls.set(row.id, cached)
  }
  return applySignedUrls(rows, urls)
}
