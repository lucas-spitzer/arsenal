import { isWikiTermQuiz } from './assessmentOrigin'
import type { Quiz } from './workspaceApi'

/** Questions behind one Library tile. Wiki-term questions stay on Flashcards. */
export function questionsForHome(quizzes: Quiz[], sourceId: string | null, lessonId: string | null): Quiz[] {
  return quizzes.filter((quiz) => {
    if (isWikiTermQuiz(quiz)) return false
    if (sourceId) return (quiz.source_id ?? null) === sourceId
    if (lessonId) return quiz.lesson_id === lessonId && !quiz.source_id
    return true
  })
}

export type QuestionSubjectKey = 'all' | 'unassigned' | `source:${string}`

export interface QuestionSubjectOption {
  value: QuestionSubjectKey
  label: string
}

export function subjectKeyFromValue(value: string): QuestionSubjectKey {
  if (value === 'unassigned') return 'unassigned'
  if (value.startsWith('source:')) {
    const id = value.slice('source:'.length)
    if (id) return `source:${id}`
  }
  return 'all'
}

export function questionsForSubject(quizzes: Quiz[], subject: string): Quiz[] {
  if (subject === 'unassigned') {
    return questionsForHome(quizzes, null, null).filter((quiz) => !quiz.lesson_id && !quiz.source_id)
  }
  if (subject.startsWith('source:')) return questionsForHome(quizzes, subject.slice('source:'.length), null)
  return questionsForHome(quizzes, null, null)
}

/** Sources that have at least one question on this page. */
export function questionSubjectOptions(
  quizzes: Quiz[],
  names: { sourceName: (id: string) => string },
): QuestionSubjectOption[] {
  const sources = new Set<string>()
  for (const quiz of questionsForHome(quizzes, null, null)) {
    if (quiz.source_id) sources.add(quiz.source_id)
  }
  return [...sources]
    .map((id) => ({
      value: `source:${id}` as const,
      label: names.sourceName(id),
    }))
    .sort((left, right) => left.label.localeCompare(right.label))
}
