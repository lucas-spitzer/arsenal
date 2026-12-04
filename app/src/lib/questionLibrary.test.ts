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

  it('keeps a book tile to that book and drops class and wiki-term questions', () => {
    expect(questionsForHome(rows, 'src-1', null).map((row) => row.id)).toEqual(['book'])
  })

  it('keeps a class tile to that class', () => {
    expect(questionsForHome(rows, null, 'les-1').map((row) => row.id)).toEqual(['class'])
  })

  it('filters the table by the selected book or class', () => {
    expect(questionsForSubject(rows, 'source:src-1').map((row) => row.id)).toEqual(['book'])
    expect(questionsForSubject(rows, 'lesson:les-1').map((row) => row.id)).toEqual(['class'])
    expect(questionsForSubject(rows, 'all').map((row) => row.id)).toEqual(['book', 'class', 'other'])
  })

  it('lists books and classes that have questions', () => {
    const options = questionSubjectOptions(rows, {
      sourceName: (id) => (id === 'src-1' ? 'Warfighting' : 'Tactics'),
      lessonName: () => 'Offense',
    })
    expect(options).toEqual([
      { value: 'source:src-2', label: 'Tactics', group: 'books' },
      { value: 'source:src-1', label: 'Warfighting', group: 'books' },
      { value: 'lesson:les-1', label: 'Offense', group: 'classes' },
    ])
  })
})
