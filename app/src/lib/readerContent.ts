import type { DocumentChapter, NdrSegment } from './sourcesApi'

// The Reader's display model: one block per ndr_segment, with the H1/H2
// hierarchy recovered from document_chapters.

const CHAPTER_NUMBER =
  'twenty[- ](?:one|two|three|four|five|six|seven|eight|nine)|twenty|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen|nineteen|eleven|twelve|one|two|three|four|five|six|seven|eight|nine|ten|[0-9]+|xxix|xxviii|xxvii|xxvi|xxv|xxiv|xxiii|xxii|xxi|xx|xix|xviii|xvii|xvi|xv|xiv|xiii|xii|xi|x|ix|viii|vii|vi|v|iv|iii|ii|i'

const CHAPTER_TITLE_RE = new RegExp(
  `^(chapter)\\s+(${CHAPTER_NUMBER})(?:\\s*[:.\\u2013\\u2014-]\\s+|\\s+)?(.*)$`,
  'i',
)

const WORD_NUMBERS: Record<string, number> = {
  one: 1,
  two: 2,
  three: 3,
  four: 4,
  five: 5,
  six: 6,
  seven: 7,
  eight: 8,
  nine: 9,
  ten: 10,
  eleven: 11,
  twelve: 12,
  thirteen: 13,
  fourteen: 14,
  fifteen: 15,
  sixteen: 16,
  seventeen: 17,
  eighteen: 18,
  nineteen: 19,
  twenty: 20,
}

const ROMAN_NUMERALS: Record<string, number> = {
  i: 1,
  ii: 2,
  iii: 3,
  iv: 4,
  v: 5,
  vi: 6,
  vii: 7,
  viii: 8,
  ix: 9,
  x: 10,
  xi: 11,
  xii: 12,
  xiii: 13,
  xiv: 14,
  xv: 15,
  xvi: 16,
  xvii: 17,
  xviii: 18,
  xix: 19,
  xx: 20,
  xxi: 21,
  xxii: 22,
  xxiii: 23,
  xxiv: 24,
  xxv: 25,
  xxvi: 26,
  xxvii: 27,
  xxviii: 28,
  xxix: 29,
}

function arabicChapterNumber(token: string): number | null {
  const normalized = token.toLowerCase().replace(' ', '-')
  if (/^[0-9]+$/.test(normalized)) return Number(normalized)
  const word = WORD_NUMBERS[normalized]
  if (word !== undefined) return word
  if (normalized.startsWith('twenty-')) {
    const rest = WORD_NUMBERS[normalized.slice('twenty-'.length)]
    if (rest !== undefined && rest < 10) return 20 + rest
  }
  return ROMAN_NUMERALS[normalized] ?? null
}

/** Assembled headings such as "CHAPTER ONE The Commission and the Oath". */
export function displayChapterTitle(title: string): string {
  const match = title.trim().match(CHAPTER_TITLE_RE)
  if (!match) return title
  const number = arabicChapterNumber(match[2] ?? '')
  if (number === null) return title
  const rest = (match[3] ?? '').trim()
  if (rest && rest[0] !== rest[0]?.toUpperCase()) return title
  if (!rest) return `Chapter ${number}`
  return `Chapter ${number}: ${rest}`
}

export type Block = {
  seq: number // ndr_segments.sequence_index — the stable deep-link anchor
  id: string // ndr_segments.id (segment UUID)
  kind: 'heading' | 'paragraph' | 'figure'
  level: 0 | 1 | 2 // 0 = body, 1 = chapter title, 2 = section heading
  variant?: 'list_item' | 'table' | 'caption'
  text: string
  md: string | null // markdown-faithful copy when the API provides it
  imageUrl?: string
  chapterTitle: string
  isChapterStart: boolean
}

function isSpokenBlock(kind: Block['kind']): boolean {
  return kind === 'paragraph' || kind === 'figure'
}

// --- Live content ----------------------------------------------------------
// Join ndr_segments with document_chapters to recover the H1/H2 hierarchy the
// pipeline persisted: a chapter's first segment is its title heading, each
// sections[].heading_segment_id is a level-2 heading, everything else is body.
export function buildBlocks(segments: NdrSegment[], chapters: DocumentChapter[]): Block[] {
  const chapterTitleBySegment = new Map<string, string>()
  const chapterStartIds = new Set<string>()
  const sectionHeadingIds = new Set<string>()

  for (const chapter of [...chapters].sort((a, b) => a.sequence_index - b.sequence_index)) {
    for (const segmentId of chapter.segment_ids) {
      chapterTitleBySegment.set(segmentId, displayChapterTitle(chapter.title))
    }
    if (chapter.segment_ids.length > 0) chapterStartIds.add(chapter.segment_ids[0])
    for (const section of chapter.sections ?? []) {
      sectionHeadingIds.add(section.heading_segment_id)
    }
  }

  const ordered = [...segments].sort((a, b) => a.sequence_index - b.sequence_index)
  const blocks: Block[] = []
  let runningChapter = ''

  for (const segment of ordered) {
    const mappedTitle = chapterTitleBySegment.get(segment.id)
    if (mappedTitle) runningChapter = mappedTitle

    const isHeading = segment.kind === 'heading'
    const isFigure = segment.kind === 'figure'
    const figureUrl = segment.locator?.url
    let level: 0 | 1 | 2 = 0
    let isChapterStart = false

    if (isHeading) {
      if (chapterStartIds.has(segment.id)) {
        level = 1
        isChapterStart = true
      } else if (sectionHeadingIds.has(segment.id)) {
        level = 2
      } else if (chapters.length === 0) {
        // Legacy source with no chapter rows: treat every heading as a chapter.
        level = 1
        isChapterStart = true
      } else {
        // Heading not registered in any chapter map — render as a section.
        level = 2
      }
      if (level === 1) runningChapter = displayChapterTitle(segment.text)
    }

    blocks.push({
      seq: segment.sequence_index,
      id: segment.id,
      kind: isHeading ? 'heading' : isFigure ? 'figure' : 'paragraph',
      level,
      variant:
        segment.kind === 'list_item' || segment.kind === 'table' || segment.kind === 'caption'
          ? segment.kind
          : undefined,
      text: level === 1 ? displayChapterTitle(segment.text) : segment.text,
      md: segment.md ?? null,
      imageUrl: isFigure && typeof figureUrl === 'string' ? figureUrl : undefined,
      chapterTitle: runningChapter || segment.text,
      isChapterStart,
    })
  }

  return blocks
}

// --- Narration model ------------------------------------------------------
// Flatten every body paragraph into a single word stream so playback can walk
// it linearly. Each word knows its block (for page-follow) and its sentence
// (for the reading band) and its global index (for read/speaking state).
export type SpokenWord = {
  text: string
  global: number
  seq: number
  sentence: number
  /** Which line of the paragraph this word belongs to. List items are one line each. */
  line: number
  em: boolean
  strong: boolean
}
export type WordBlock = { block: Block; words: SpokenWord[] }

/** Where a sentence starts on its clip's timeline. */
export type SentenceCue = { s: number; sentence: number; firstGlobal: number }

export type NarrationClip = {
  fetchNarrationId: string
  audioKey: string
  globals: number[]
  /** Sentence index for each entry in `globals`. */
  sentences: number[]
  timings: { s: number; e: number }[]
  alignmentSource: 'provider' | 'forced' | 'estimated'
  cues: SentenceCue[]
}

type NarrationSetRow = {
  segment_id: string
  model_id: string
  voice_id: string
  created_at: string
}

/**
 * Keep one model and voice per source so the Reader never mixes narrations.
 * The set covering the most paragraphs wins; the newest breaks a tie.
 */
export function pickNarrationSet<T extends NarrationSetRow>(rows: T[]): T[] {
  const sets = new Map<string, { rows: T[]; newest: string }>()
  for (const row of rows) {
    const key = `${row.model_id}|${row.voice_id}`
    const set = sets.get(key)
    if (set) {
      set.rows.push(row)
      if (row.created_at > set.newest) set.newest = row.created_at
    } else {
      sets.set(key, { rows: [row], newest: row.created_at })
    }
  }
  let best: { rows: T[]; newest: string } | null = null
  for (const set of sets.values()) {
    if (
      !best
      || set.rows.length > best.rows.length
      || (set.rows.length === best.rows.length && set.newest > best.newest)
    ) {
      best = set
    }
  }
  return best ? best.rows : []
}

/** One cue per sentence, at the start time of its first word. */
export function buildSentenceCues(
  clip: Pick<NarrationClip, 'globals' | 'sentences' | 'timings'>,
): SentenceCue[] {
  const cues: SentenceCue[] = []
  for (let i = 0; i < clip.globals.length; i += 1) {
    if (i > 0 && clip.sentences[i] === clip.sentences[i - 1]) continue
    cues.push({ s: clip.timings[i].s, sentence: clip.sentences[i], firstGlobal: clip.globals[i] })
  }
  return cues
}

/**
 * The sentence being read at `mediaTime`. Holds through pauses between words
 * and returns the first sentence before its first word starts, so the
 * highlight never drops out while the clip plays.
 */
export function sentenceCueAt(cues: SentenceCue[], mediaTime: number): SentenceCue | undefined {
  let low = 0
  let high = cues.length - 1
  let found = 0
  while (low <= high) {
    const middle = Math.floor((low + high) / 2)
    if (cues[middle].s <= mediaTime) {
      found = middle
      low = middle + 1
    } else {
      high = middle - 1
    }
  }
  return cues[found]
}

type StyledWord = { text: string; em: boolean; strong: boolean }

// Tokenize a markdown paragraph into words, tracking *em* / **strong** state.
// Marker characters are stripped; each word carries the style of its first
// content character. Word order and count match the plain-text tokenization
// (markers attach to words), which keeps narration indexes aligned.
function styleWords(md: string): StyledWord[] {
  const out: StyledWord[] = []
  let em = false
  let strong = false
  for (const raw of md.split(/\s+/).filter(Boolean)) {
    let cleaned = ''
    let wordEm = em
    let wordStrong = strong
    let sawContent = false
    let i = 0
    while (i < raw.length) {
      if (raw.startsWith('**', i)) {
        strong = !strong
        i += 2
        continue
      }
      if (raw[i] === '*') {
        em = !em
        i += 1
        continue
      }
      if (!sawContent) {
        wordEm = em
        wordStrong = strong
        sawContent = true
      }
      cleaned += raw[i]
      i += 1
    }
    if (cleaned) out.push({ text: cleaned, em: wordEm, strong: wordStrong })
  }
  return out
}

// --- Wiki term linking ------------------------------------------------------
// Match workspace wiki entry labels/aliases against the word stream so the
// Reader can render tappable term links. Positions are expressed as global
// word indexes over segment UUID-anchored blocks — stable across pagination.

export type WikiTermEntry = {
  id: string
  preferred_label: string
  aliases: string[]
  status?: string
  entry_kind?: string
}

function normalizeToken(raw: string): string {
  return raw.toLowerCase().replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu, '')
}

// Map of global word index -> wiki entry id for every matched label/alias
// occurrence. Longest label wins at any position; matches never overlap.
export function matchWikiTerms(
  wordBlocks: WordBlock[],
  entries: WikiTermEntry[],
): Map<number, string> {
  type Pattern = { entryId: string; tokens: string[] }
  const byFirstToken = new Map<string, Pattern[]>()

  for (const entry of entries) {
    if (entry.entry_kind === 'elo') continue
    if (entry.status && entry.status !== 'canonical') continue
    for (const label of [entry.preferred_label, ...entry.aliases]) {
      const tokens = label.split(/\s+/).map(normalizeToken).filter(Boolean)
      if (tokens.length === 0) continue
      const existing = byFirstToken.get(tokens[0]) ?? []
      existing.push({ entryId: entry.id, tokens })
      byFirstToken.set(tokens[0], existing)
    }
  }
  if (byFirstToken.size === 0) return new Map()
  for (const patterns of byFirstToken.values()) {
    patterns.sort((a, b) => b.tokens.length - a.tokens.length)
  }

  const result = new Map<number, string>()
  for (const wb of wordBlocks) {
    const words = wb.words
    const normalized = words.map((w) => normalizeToken(w.text))
    for (let i = 0; i < words.length; i += 1) {
      const candidates = byFirstToken.get(normalized[i])
      if (!candidates) continue
      for (const pattern of candidates) {
        if (i + pattern.tokens.length > words.length) continue
        let matched = true
        for (let t = 1; t < pattern.tokens.length; t += 1) {
          if (normalized[i + t] !== pattern.tokens[t]) {
            matched = false
            break
          }
        }
        if (!matched) continue
        for (let t = 0; t < pattern.tokens.length; t += 1) {
          result.set(words[i + t].global, pattern.entryId)
        }
        i += pattern.tokens.length - 1
        break
      }
    }
  }
  return result
}

/** Max words for free-text define selection in the reader. */
export const READER_DEFINE_MAX_WORDS = 8

const TITLE_SMALL_WORDS = new Set([
  'a',
  'an',
  'the',
  'and',
  'but',
  'or',
  'nor',
  'for',
  'of',
  'on',
  'in',
  'to',
  'as',
  'at',
  'by',
])

/** Title-case a highlighted term. Small words stay lower in the middle. All-caps tokens stay. */
export function titleCaseTerm(term: string): string {
  const words = term.trim().split(/\s+/).filter(Boolean)
  if (words.length === 0) return ''
  const last = words.length - 1
  return words
    .map((word, index) => {
      const letters = word.replace(/[^A-Za-z]/g, '')
      if (letters.length >= 2 && letters === letters.toUpperCase()) return word
      const lower = word.toLowerCase()
      if (index !== 0 && index !== last && TITLE_SMALL_WORDS.has(lower)) return lower
      return lower.charAt(0).toUpperCase() + lower.slice(1)
    })
    .join(' ')
}

export type ParagraphNeighbors = {
  prev: string
  current: string
  next: string
}

export type ReaderSelectionContext = {
  term: string
  globals: number[]
  blockId: string
  sentence: string
  /** ndr_segments.sequence_index for the selected paragraph. */
  sequenceIndex: number
  neighbors: ParagraphNeighbors
  /** Wiki entry id when every selected word maps to the same canonical term. */
  entryId: string | null
}

function paragraphNeighborsAt(wordBlocks: WordBlock[], index: number): ParagraphNeighbors {
  const current = isSpokenBlock(wordBlocks[index]?.block.kind) ? wordBlocks[index].block.text : ''
  let prev = ''
  for (let i = index - 1; i >= 0; i -= 1) {
    if (isSpokenBlock(wordBlocks[i].block.kind)) {
      prev = wordBlocks[i].block.text
      break
    }
  }
  let next = ''
  for (let i = index + 1; i < wordBlocks.length; i += 1) {
    if (isSpokenBlock(wordBlocks[i].block.kind)) {
      next = wordBlocks[i].block.text
      break
    }
  }
  return { prev, current, next }
}

function sentenceForGlobals(words: SpokenWord[], globals: number[]): string {
  if (globals.length === 0) return ''
  const byGlobal = new Map(words.map((w) => [w.global, w]))
  const first = byGlobal.get(globals[0])
  if (!first) return ''
  return words
    .filter((w) => w.sentence === first.sentence && w.seq === first.seq)
    .map((w) => w.text)
    .join(' ')
}

/**
 * Resolve a contiguous same-block word selection into define context.
 * Returns null when empty, multi-block, or over the word cap.
 */
export function resolveReaderSelection(
  wordBlocks: WordBlock[],
  globals: number[],
  termByWord: Map<number, string>,
): ReaderSelectionContext | null {
  if (globals.length === 0 || globals.length > READER_DEFINE_MAX_WORDS) return null
  const sorted = [...new Set(globals)].sort((a, b) => a - b)
  for (let i = 1; i < sorted.length; i += 1) {
    if (sorted[i] !== sorted[i - 1] + 1) return null
  }

  const blockIndex = wordBlocks.findIndex((wb) =>
    wb.words.some((w) => w.global === sorted[0]),
  )
  if (blockIndex < 0) return null
  const wb = wordBlocks[blockIndex]
  if (!isSpokenBlock(wb.block.kind)) return null

  const inBlock = new Map(wb.words.map((w) => [w.global, w]))
  const selected = sorted.map((g) => inBlock.get(g))
  if (selected.some((w) => w == null)) return null
  const words = selected as SpokenWord[]

  const flat = wordBlocks.flatMap((block) => block.words)
  const entryIds = sorted.map((g) => termByWord.get(g) ?? null)
  const entryId =
    entryIds.every((id) => id != null && id === entryIds[0]) ? entryIds[0] : null

  return {
    term: words
      .map((w) => w.text)
      .join(' ')
      .replace(/^[\s"'“”‘’]+|[\s"'“”‘’]+$/gu, ''),
    globals: sorted,
    blockId: wb.block.id,
    sentence: sentenceForGlobals(flat, sorted),
    sequenceIndex: wb.block.seq,
    neighbors: paragraphNeighborsAt(wordBlocks, blockIndex),
    entryId,
  }
}

/**
 * Collect data-global indexes covered by the current DOM selection inside root.
 * Returns [] when the selection is empty or outside root.
 */
export function globalsFromDomSelection(root: HTMLElement | null): number[] {
  if (!root || typeof window === 'undefined') return []
  const sel = window.getSelection()
  if (!sel || sel.isCollapsed || sel.rangeCount === 0) return []
  const range = sel.getRangeAt(0)
  if (!root.contains(range.commonAncestorContainer)) return []

  const globals: number[] = []
  for (const node of root.querySelectorAll<HTMLElement>('.reader__word[data-global]')) {
    if (!range.intersectsNode(node)) continue
    const g = Number(node.dataset.global)
    if (Number.isFinite(g)) globals.push(g)
  }
  return globals
}

/** True when a token ends a sentence, allowing closing quotes/brackets after .!? */
export function endsSentence(token: string): boolean {
  return /[.!?]["'”’)\]]*$/.test(token)
}

export function buildNarration(blocks: Block[]): { wordBlocks: WordBlock[]; total: number } {
  const wordBlocks: WordBlock[] = []
  let global = 0
  let sentence = 0
  for (const block of blocks) {
    if (!isSpokenBlock(block.kind)) {
      wordBlocks.push({ block, words: [] })
      continue
    }
    // The plain text column is the canonical word stream (it is what narration
    // audio is aligned against). The markdown copy only adds styling — if its
    // tokenization ever disagrees, drop the styling rather than desync.
    const plain = block.text.split(/\s+/).filter(Boolean)
    let styled: StyledWord[] | null = block.md ? styleWords(block.md) : null
    if (styled && styled.length !== plain.length) styled = null

    const words: SpokenWord[] = []
    let styledIndex = 0
    const lines = block.text.split('\n')
    for (let line = 0; line < lines.length; line += 1) {
      const tokens = lines[line].split(/\s+/).filter(Boolean)
      for (const text of tokens) {
        const styledWord = styled ? styled[styledIndex] : null
        words.push({
          text: styledWord ? styledWord.text : text,
          em: styledWord ? styledWord.em : false,
          strong: styledWord ? styledWord.strong : false,
          global,
          seq: block.seq,
          sentence,
          line,
        })
        styledIndex += 1
        global += 1
        if (endsSentence(text)) sentence += 1
      }
      // Lines and paragraphs are hard sentence boundaries so the reading band
      // never leaks across list items or blocks when punctuation is missing.
      if (tokens.length > 0) sentence += 1
    }
    wordBlocks.push({ block, words })
  }
  return { wordBlocks, total: global }
}

/** Group paragraph timings that share an audio file into one playable clip. */
export function buildNarrationClips(
  wordBlocks: WordBlock[],
  narration: Map<
    string,
    {
      id: string
      audio_path?: string | null
      alignment_source: 'provider' | 'forced' | 'estimated'
      words: { s: number; e: number }[]
    }
  >,
): NarrationClip[] {
  const clips: NarrationClip[] = []
  for (const wb of wordBlocks) {
    if (wb.words.length === 0) continue
    const row = narration.get(wb.block.id)
    if (!row || row.words.length === 0) continue
    if (row.words.length !== wb.words.length) continue
    const audioKey = row.audio_path || wb.block.id
    const last = clips[clips.length - 1]
    const timings = row.words.map((w) => ({ s: w.s, e: w.e }))
    const globals = wb.words.map((word) => word.global)
    const sentences = wb.words.map((word) => word.sentence)
    if (
      last
      && last.audioKey === audioKey
      && last.alignmentSource === row.alignment_source
    ) {
      last.globals.push(...globals)
      last.sentences.push(...sentences)
      last.timings.push(...timings)
      continue
    }
    clips.push({
      fetchNarrationId: row.id,
      audioKey,
      globals,
      sentences,
      timings,
      alignmentSource: row.alignment_source,
      cues: [],
    })
  }
  for (const clip of clips) clip.cues = buildSentenceCues(clip)
  return clips
}
