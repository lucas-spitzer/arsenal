/** Closed Phase I written exam. Counts are from the feedback form and the SSAP tracker. */

export interface CountSlice {
  label: string
  count: number
  color: string
}

export type ExamBand = 'below' | 'above' | 'none'

export interface ExamStanding {
  band: ExamBand
  score: string | null
}

export const FEEDBACK_RESPONSES = 50

/** Scale order. The prepared end and the longest study block are the darkest. */
export const PREPAREDNESS: CountSlice[] = [
  { label: 'Not at all prepared', count: 4, color: '#F7F1F1' },
  { label: 'Slightly unprepared', count: 11, color: '#C29090' },
  { label: 'Mostly prepared', count: 30, color: '#944848' },
  { label: 'Completely prepared', count: 5, color: '#660000' },
]

export const STUDY_HOURS: CountSlice[] = [
  { label: '0–2 hours', count: 9, color: '#EEF3F6' },
  { label: '3–5 hours', count: 21, color: '#7D97A6' },
  { label: '6–8 hours', count: 14, color: '#3A5C72' },
  { label: '9+ hours', count: 6, color: '#001E2E' },
]

export const STRUGGLED: { label: string; count: number }[] = [
  { label: 'Law of War', count: 32 },
  { label: 'MCDP 1 Warfighting', count: 19 },
  { label: 'Standards of Conduct', count: 16 },
  { label: 'Operational Terms & Graphics', count: 10 },
  { label: 'Tactical Planning', count: 7 },
  { label: 'Land Navigation', count: 6 },
  { label: 'Interior Guard', count: 3 },
  { label: 'Decision-Making', count: 2 },
  { label: 'Risk Management', count: 1 },
  { label: 'Uniforms, Customs & Courtesies', count: 1 },
]

export const PREPARED_FOR: { label: string; count: number }[] = [
  { label: 'Land Navigation', count: 39 },
  { label: 'MCDP 1 Warfighting', count: 29 },
  { label: 'Tactical Combat Casualty Care (TCCC)', count: 22 },
  { label: 'Uniforms, Customs & Courtesies', count: 14 },
  { label: 'Human Performance & Tactical Breathing', count: 12 },
  { label: 'Operational Terms & Graphics', count: 11 },
  { label: 'Tactical Planning', count: 11 },
  { label: 'Decision-Making', count: 11 },
  { label: 'Interior Guard', count: 10 },
  { label: 'Risk Management', count: 9 },
  { label: 'Standards of Conduct', count: 6 },
  { label: 'Law of War', count: 4 },
]

export const RESOURCE_POINTS: string[] = [
  'Practice questions that match the exam. People asked for more than ten items in a topic, wrong answers that differ by a word, and the same idea asked another way so the pattern is not memorizable.',
  'A staff study guide that says what will be on the exam, including the short classes, and points at the publication or the ELO.',
  'Flashcards for terms, and more time with the Arsenal notes and quizzes that are already up.',
]

export const NOTE_POINTS: string[] = [
  'Arsenal itself got praise. The friction is the same question coming back after it should be mastered, and no way to open one question on purpose.',
  'The guide and the bank need to follow the H5Ps, the lecture, and the ELOs. Several people studied the wrong weight, especially Law of War against MCDP 1.',
  'Land navigation needs prac-app style questions. One person also asked for a class on how to use Arsenal before the next exam.',
]

const RANK_TOKENS = new Set(['2ndlt', '2nd', 'lt', '1st', '1', 'capt', '2lt', 'cpl', 'sgt'])

const BELOW_70 = new Set(['black', 'butt', 'joel', 'santos', 'wakefield'])
const ABOVE_70 = new Set(['ford', 'freemon', 'jimenez', 'knepp', 'moyer', 'murillo', 'velasquez'])

const EXAM_SCORE: Record<string, string> = {
  black: '65%',
  butt: '57%',
  joel: '39.4%',
  santos: '68%',
  wakefield: '68.5%',
  ford: 'Above 70%',
  freemon: 'Above 70%',
  jimenez: 'Above 70%',
  knepp: 'Above 70%',
  moyer: 'Above 70%',
  murillo: 'Above 70%',
  velasquez: 'Above 70%',
}

export function rosterKey(name: string): string {
  const cleaned = name.toLowerCase().replace(/[^a-z\s-]/g, ' ')
  if (cleaned.includes('wakefield')) return 'wakefield'
  if (cleaned.includes('velasquez')) return 'velasquez'
  if (cleaned.includes('joel') || cleaned.includes('fagha')) return 'joel'
  const parts = cleaned.split(/[\s-]+/).filter((part) => part.length > 0 && !RANK_TOKENS.has(part))
  return parts.length > 0 ? parts[parts.length - 1] : ''
}

export function examStanding(name: string): ExamStanding {
  const key = rosterKey(name)
  if (BELOW_70.has(key)) return { band: 'below', score: EXAM_SCORE[key] ?? null }
  if (ABOVE_70.has(key)) return { band: 'above', score: EXAM_SCORE[key] ?? null }
  return { band: 'none', score: null }
}

export function wedgePath(cx: number, cy: number, radius: number, start: number, end: number): string {
  const x1 = cx + radius * Math.cos(start)
  const y1 = cy + radius * Math.sin(start)
  const x2 = cx + radius * Math.cos(end)
  const y2 = cy + radius * Math.sin(end)
  const large = end - start > Math.PI ? 1 : 0
  const place = (value: number) => value.toFixed(2)
  return `M ${place(cx)} ${place(cy)} L ${place(x1)} ${place(y1)} A ${radius} ${radius} 0 ${large} 1 ${place(x2)} ${place(y2)} Z`
}

/** Bar length as a percent of the platoon. A full bar is every Marine, not the busiest section. */
export function platoonShare(count: number): number {
  if (FEEDBACK_RESPONSES <= 0) return 0
  return Math.min(100, (count / FEEDBACK_RESPONSES) * 100)
}

export function pieWedges(counts: number[]): { start: number; end: number }[] {
  const total = counts.reduce((sum, count) => sum + count, 0)
  if (total <= 0) return counts.map(() => ({ start: 0, end: 0 }))
  let cursor = -Math.PI / 2
  return counts.map((count) => {
    const sweep = (count / total) * Math.PI * 2
    const start = cursor
    const end = cursor + sweep
    cursor = end
    return { start, end }
  })
}
