import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { describe, expect, it } from 'vitest'
import { buildBlocks, buildNarration, type Block } from '../../lib/readerContent'
import type { NdrSegment } from '../../lib/sourcesApi'
import { ReaderBlock, ReaderFigure } from './ReaderView'

const caption =
  'FIGURE 1.1 The three key objectives of cybersecurity programs are confidentiality, integrity, and availability.'

describe('reader figure', () => {
  it('renders an image whose accessible name is the caption', () => {
    const html = renderToStaticMarkup(
      createElement(ReaderFigure, {
        alt: caption,
        src: 'https://signed.example/figure.png',
        caption,
      }),
    )
    expect(html).toContain(`alt="${caption}"`)
    expect(html).toContain('src="https://signed.example/figure.png"')
    expect(html).toContain('reader__figure-open')
    expect(html).toContain('View larger')
    expect(html).toContain(`<figcaption class="reader__figure-caption">${caption}</figcaption>`)
  })

  it('places the signed image on the figure block', () => {
    const segment = {
      id: 'seg-1',
      source_id: 'source',
      workspace_id: 'workspace',
      sequence_index: 1,
      kind: 'figure',
      text: caption,
      locator: { page: 4, url: 'https://signed.example/figure.png' },
      created_at: '2026-01-01T00:00:00Z',
    } satisfies NdrSegment
    const [block] = buildBlocks([segment], [])
    expect(block.kind).toBe('figure')
    expect(block.text).toBe(caption)
    expect(block.imageUrl).toBe('https://signed.example/figure.png')
  })
})

describe('reader list', () => {
  it('renders a multiline paragraph as a bulleted list', () => {
    const block: Block = {
      seq: 0,
      id: 'list',
      kind: 'paragraph',
      level: 0,
      text: 'Encryption of files\nHands-on-keyboard attacker activity',
      md: null,
      chapterTitle: 'Chapter',
      isChapterStart: false,
    }
    const { wordBlocks } = buildNarration([block])
    const html = renderToStaticMarkup(
      createElement(ReaderBlock, {
        block,
        words: wordBlocks[0].words,
        progress: -1,
        narrated: false,
        chapterStart: false,
        isTarget: false,
        termByWord: new Map(),
        onTermClick: () => {},
        registerRef: () => {},
      }),
    )
    expect(html).toContain('<ul')
    expect(html).toContain('reader__list')
    expect(html).toContain('<li')
    expect(html).toContain('Encryption')
    expect(html).toContain('Hands-on-keyboard')
    expect(html).not.toContain('*')
  })
})
