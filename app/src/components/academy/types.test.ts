import { describe, expect, it } from 'vitest'
import {
  academyPageForRole,
  academyRailForRole,
  academyRailItems,
  defaultAcademyPage,
  isAcademyReaderLink,
  questionTileOpen,
  quizLaunchFromScope,
  showsFlashcardDeck,
} from './types'

describe('quizLaunchFromScope', () => {
  it('opens a Subject Exam on the source', () => {
    expect(quizLaunchFromScope({ sourceId: 'src-1', lessonId: 'les-1' })).toEqual({
      mode: 'subject',
      subjectKind: 'source',
      subjectId: 'src-1',
    })
    expect(quizLaunchFromScope({ sourceId: 'src-1', lessonId: null })).toEqual({
      mode: 'subject',
      subjectKind: 'source',
      subjectId: 'src-1',
    })
    expect(quizLaunchFromScope({ sourceId: null, lessonId: 'les-1' })).toEqual({
      mode: 'subject',
      subjectKind: 'lesson',
      subjectId: 'les-1',
    })
  })

  it('defaults to the Full Exam without a subject', () => {
    expect(quizLaunchFromScope({ sourceId: null })).toEqual({
      mode: 'full_practice',
      subjectKind: 'source',
      subjectId: '',
    })
  })
})

describe('academy rail gating', () => {
  it('defaults admin to leaderboard and students to calendar until access opens', () => {
    expect(defaultAcademyPage(true)).toBe('leaderboard')
    expect(defaultAcademyPage(false, false)).toBe('calendar')
    expect(defaultAcademyPage(false, true)).toBe('leaderboard')
  })

  it('hides challenge pages from students until access opens', () => {
    const closed = academyRailForRole(false, false).map((item) => item.id)
    expect(closed).not.toContain('leaderboard')
    expect(closed).not.toContain('quiz')
    expect(closed).not.toContain('flashcards')
    expect(closed).not.toContain('analytics')
    expect(closed).toContain('calendar')

    const open = academyRailForRole(false, true).map((item) => item.id)
    expect(open).toContain('leaderboard')
    expect(open).toContain('quiz')
    expect(open).toContain('analytics')
    expect(open).not.toContain('scenarios')
  })

  it('keeps challenge pages open to admin while student access is closed', () => {
    const admin = academyRailForRole(true, false).map((item) => item.id)
    expect(admin).toEqual(expect.arrayContaining(['leaderboard', 'quiz', 'flashcards', 'analytics']))
    expect(academyPageForRole('quiz', true, false)).toBe('quiz')
    expect(academyPageForRole('leaderboard', true, false)).toBe('leaderboard')
  })

  it('omits scenarios from the rail for every role', () => {
    expect(academyRailForRole(true).map((item) => item.id)).not.toContain('scenarios')
    expect(academyRailForRole(false, true).map((item) => item.id)).not.toContain('scenarios')
  })

  it('keeps scenarios admin-only even with student access', () => {
    expect(academyPageForRole('scenarios', false, true)).toBe('leaderboard')
    expect(academyPageForRole('quiz', false, false)).toBe('calendar')
    expect(academyPageForRole('quiz', false, true)).toBe('quiz')
  })

  it('opens the leaderboard on Phase II for students and keeps reader and discussions', () => {
    expect(academyRailForRole(true, false, 'II').map((item) => item.id)).toContain('leaderboard')
    expect(academyRailForRole(true, false, 'II').map((item) => item.id)).toContain('reader')
    expect(academyRailForRole(false, true, 'II').map((item) => item.id)).toContain('leaderboard')
    expect(academyRailForRole(false, false, 'II').map((item) => item.id)).toContain('leaderboard')
    expect(academyRailForRole(false, false, 'II').map((item) => item.id)).toContain('reader')
    expect(academyRailForRole(false, true, 'II').map((item) => item.id)).toContain('discussions')
    expect(academyRailForRole(true, false, 'II').map((item) => item.id)).toContain('quiz')
    expect(academyRailForRole(true, false, 'I').map((item) => item.id)).toContain('leaderboard')
    expect(academyRailForRole(true, false, 'I').map((item) => item.id)).toContain('reader')
    expect(academyRailForRole(false, true, 'I').map((item) => item.id)).toContain('leaderboard')
    expect(academyRailForRole(false, false, 'I').map((item) => item.id)).not.toContain('leaderboard')
    expect(academyPageForRole('leaderboard', true, false, 'II')).toBe('leaderboard')
    expect(academyPageForRole('leaderboard', false, false, 'II')).toBe('leaderboard')
    expect(academyPageForRole('leaderboard', false, false, 'I')).toBe('calendar')
    expect(academyPageForRole('reader', true, true, 'II')).toBe('reader')
    expect(academyPageForRole('reader', false, false, 'II')).toBe('reader')
    expect(academyPageForRole('reader', true, false, 'I')).toBe('reader')
    expect(academyPageForRole('discussions', false, true, 'II')).toBe('discussions')
    expect(isAcademyReaderLink('/app/reader/src-1?seg=12')).toBe(true)
    expect(isAcademyReaderLink('/app/elo/lesson-1')).toBe(false)
    expect(isAcademyReaderLink('/app/elo/lesson-1?resource=res-9')).toBe(false)
    expect(defaultAcademyPage(true, false, 'II')).toBe('calendar')
  })

  it('hides flashcards from students on Phase II and keeps them for admin', () => {
    const student = academyRailForRole(false, true, 'II').map((item) => item.id)
    const admin = academyRailForRole(true, false, 'II').map((item) => item.id)
    expect(student).not.toContain('flashcards')
    expect(admin).toContain('discussions')
    expect(admin).toContain('flashcards')
    expect(academyRailForRole(false, true, 'I').map((item) => item.id)).toContain('discussions')
    expect(academyPageForRole('flashcards', false, true, 'II')).toBe('calendar')
    expect(academyPageForRole('discussions', true, false, 'II')).toBe('discussions')
    expect(academyPageForRole('flashcards', true, false, 'II')).toBe('flashcards')
  })

  it('keeps the question table off the rail and open to every role', () => {
    expect(academyRailItems.map((item) => item.id)).not.toContain('questions')
    expect(academyRailForRole(true).map((item) => item.id)).not.toContain('questions')
    expect(academyPageForRole('questions', false)).toBe('questions')
    expect(academyPageForRole('questions', false, true)).toBe('questions')
    expect(academyPageForRole('questions', true)).toBe('questions')
  })

  it('opens question tiles to the table for every role', () => {
    expect(questionTileOpen({ sourceId: 'src-1', lessonId: null })).toEqual({
      page: 'questions',
      sourceId: 'src-1',
      lessonId: null,
    })
    expect(questionTileOpen({ sourceId: null, lessonId: 'les-1' })).toEqual({
      page: 'questions',
      sourceId: null,
      lessonId: 'les-1',
    })
  })

  it('keeps leaderboard and calendar on The Basic School only', () => {
    expect(academyRailForRole(true, false, 'I', false).map((item) => item.id)).not.toContain('leaderboard')
    expect(academyRailForRole(true, false, 'I', false).map((item) => item.id)).not.toContain('calendar')
    expect(academyRailForRole(false, true, 'I', false).map((item) => item.id)).not.toContain('leaderboard')
    expect(academyRailForRole(false, false, 'II', false).map((item) => item.id)).not.toContain('calendar')
    expect(academyRailForRole(true, false, 'I', false).map((item) => item.id)).toContain('library')
    expect(defaultAcademyPage(true, false, 'I', false)).toBe('library')
    expect(defaultAcademyPage(false, false, 'II', false)).toBe('library')
    expect(academyPageForRole('leaderboard', true, false, 'I', false)).toBe('library')
    expect(academyPageForRole('calendar', false, false, 'I', false)).toBe('library')
    expect(academyPageForRole('reader', true, false, 'I', false)).toBe('reader')
    expect(academyPageForRole('quiz', false, false, 'I', false)).toBe('library')
    expect(academyPageForRole('quiz', false, false, 'II')).toBe('quiz')
    expect(academyRailForRole(false, false, 'II').map((item) => item.id)).toContain('quiz')
    expect(academyRailForRole(false, false, 'II').map((item) => item.id)).not.toContain('analytics')
    expect(academyPageForRole('analytics', false, false, 'II')).toBe('calendar')
    expect(academyPageForRole('quiz', false, false, 'II', false)).toBe('library')
    expect(academyPageForRole('flashcards', false, true, 'II', false)).toBe('library')
    expect(academyRailForRole(true, false, 'I', true).map((item) => item.id)).toContain('leaderboard')
    expect(academyRailForRole(false, false, 'I', true).map((item) => item.id)).toContain('calendar')
  })

  it('keeps flashcards admin-only even with student access', () => {
    expect(showsFlashcardDeck(true)).toBe(true)
    expect(showsFlashcardDeck(false)).toBe(false)
    expect(academyRailForRole(false, true).map((item) => item.id)).not.toContain('flashcards')
    expect(academyRailForRole(true, false).map((item) => item.id)).toContain('flashcards')
    expect(academyPageForRole('flashcards', false, true)).toBe('leaderboard')
    expect(academyPageForRole('flashcards', true, false)).toBe('flashcards')
  })
})
