import { describe, expect, it } from 'vitest'
import { applySignedUrls } from './signedVisuals'

const visual = {
  kind: 'diagram',
  placement: 'back',
  alt: 'Hill',
  mime_type: 'image/png',
  filename: 'hill.png',
  url: null,
}

describe('applySignedUrls', () => {
  it('fills an empty url and leaves signed rows alone', () => {
    const rows = [
      { id: 'card-1', visual },
      { id: 'card-2', visual: { ...visual, url: 'https://files.example/kept.png' } },
      { id: 'card-3', visual: null },
    ]
    const signed = applySignedUrls(rows, new Map([['card-1', 'https://files.example/hill.png']]))
    expect(signed[0]?.visual?.url).toBe('https://files.example/hill.png')
    expect(signed[1]?.visual?.url).toBe('https://files.example/kept.png')
    expect(signed[2]?.visual).toBeNull()
  })
})