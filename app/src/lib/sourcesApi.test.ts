import { beforeEach, describe, expect, it, vi } from 'vitest'

vi.mock('./apiClient', () => ({
  apiRequest: vi.fn(),
}))

import { apiRequest } from './apiClient'
import {
  listAllSourceSegments,
  listSourceNarration,
  narrationPagePath,
  type NarrationSegment,
} from './sourcesApi'

const request = vi.mocked(apiRequest)

function narrationRow(id: string): NarrationSegment {
  return {
    id,
    source_id: 'source-1',
    workspace_id: 'workspace-1',
    chapter_id: null,
    segment_id: id,
    provider: 'eleven',
    voice_id: 'voice-1',
    model_id: 'eleven_v3',
    text_hash: 'hash',
    duration_seconds: 1,
    words: [],
    alignment_source: 'provider',
    alignment_quality: {},
    created_at: '2026-01-01T00:00:00Z',
  }
}

beforeEach(() => {
  request.mockReset()
})

describe('narrationPagePath', () => {
  it('adds the voice only after the first page has one', () => {
    expect(narrationPagePath('workspace-1', 'source-1', { limit: 2000, offset: 0 })).toBe(
      '/workspaces/workspace-1/sources/source-1/narration?limit=2000&offset=0',
    )
    expect(
      narrationPagePath('workspace-1', 'source-1', {
        limit: 2000,
        offset: 2000,
        modelId: 'eleven_v3',
        voiceId: 'voice-1',
      }),
    ).toBe(
      '/workspaces/workspace-1/sources/source-1/narration?limit=2000&offset=2000&model_id=eleven_v3&voice_id=voice-1',
    )
  })
})

describe('listAllSourceSegments', () => {
  it('keeps page order when later pages are requested together', async () => {
    const page = (count: number, start: number) =>
      Array.from({ length: count }, (_, index) => ({ id: `seg-${start + index}` }))
    request
      .mockResolvedValueOnce(page(1000, 0))
      .mockResolvedValueOnce(page(1000, 1000))
      .mockResolvedValueOnce(page(2, 2000))
      .mockResolvedValueOnce([])

    const rows = await listAllSourceSegments('workspace-1', 'source-1')

    expect(rows).toHaveLength(2002)
    expect(rows[0]?.id).toBe('seg-0')
    expect(rows[1000]?.id).toBe('seg-1000')
    expect(rows[2001]?.id).toBe('seg-2001')
    expect(request).toHaveBeenCalledTimes(4)
  })
})

describe('listSourceNarration', () => {
  it('sends the first page voice on the next page and forwards the abort signal', async () => {
    const first = Array.from({ length: 2000 }, (_, index) => narrationRow(`row-${index}`))
    request.mockResolvedValueOnce(first).mockResolvedValueOnce([narrationRow('tail')])
    const controller = new AbortController()

    const rows = await listSourceNarration('workspace-1', 'source-1', { signal: controller.signal })

    expect(rows).toHaveLength(2001)
    expect(request).toHaveBeenNthCalledWith(
      1,
      '/workspaces/workspace-1/sources/source-1/narration?limit=2000&offset=0',
      { signal: controller.signal },
    )
    expect(request).toHaveBeenNthCalledWith(
      2,
      '/workspaces/workspace-1/sources/source-1/narration?limit=2000&offset=2000&model_id=eleven_v3&voice_id=voice-1',
      { signal: controller.signal },
    )
  })
})
