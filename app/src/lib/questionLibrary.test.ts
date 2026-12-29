import { describe, expect, it } from 'vitest'
import type { Quiz } from './workspaceApi'
import { questionSubjectOptions, questionsForHome, questionsForSubject } from './questionLibrary'

function quiz(overrides: Partial<Quiz> = {}): Quiz {
  return {
    id: 'q-1',
    question: 'Stem',
    question_type: 'multiple_choice',
    options: ['A'],
    correct_answer: 'A',
    explanation: null,
    difficulty: 'medium',
    created_at: '2026-01-01T00:00:00Z',
    ...overrides,
  }
}

describe('questionsForHome', () => {
  const rows = [
    quiz({ id: 'book', source_id: 'src-1', question: 'Book question' }),
    quiz({ id: 'class', lesson_id: 'les-1', source_id: 'src-1', question: 'Class question' }),
    quiz({ id: 'term', source_id: 'src-1', origin: { source: 'wiki_term' }, question: 'Term question' }),
    quiz({ id: 'other', source_id: 'src-2', question: 'Other book' }),
  ]

  it('keeps a source tile to that source and drops wiki-term questions', () => {
    expect(questionsForHome(rows, 'src-1', null).map((row) => row.id)).toEqual(['book', 'class'])
  })

  it('keeps a leftover class tile when the question has no source', () => {
    const leftover = quiz({ id: 'old', lesson_id: 'les-1', source_id: null, question: 'Old class' })
    expect(questionsForHome([...rows, leftover], null, 'les-1').map((row) => row.id)).toEqual(['old'])
  })

  it('filters the table by the selected source', () => {
    expect(questionsForSubject(rows, 'source:src-1').map((row) => row.id)).toEqual(['book', 'class'])
    expect(questionsForSubject(rows, 'all').map((row) => row.id)).toEqual(['book', 'class', 'other'])
  })

  it('lists sources that have questions', () => {
    const options = questionSubjectOptions(rows, {
      sourceName: (id) => (id === 'src-1' ? 'Warfighting' : 'Tactics'),
    })
    expect(options).toEqual([
      { value: 'source:src-2', label: 'Tactics' },
      { value: 'source:src-1', label: 'Warfighting' },
    ])
  })
})
