import { isWikiTermQuiz } from './assessmentOrigin'
import type { Quiz } from './workspaceApi'

/** Questions behind one Library tile. Wiki-term questions stay on Flashcards. */
export function questionsForHome(quizzes: Quiz[], sourceId: string | null, lessonId: string | null): Quiz[] {
  return quizzes.filter((quiz) => {
    if (isWikiTermQuiz(quiz)) return false
    if (lessonId) return quiz.lesson_id === lessonId
    if (sourceId) return (quiz.source_id ?? null) === sourceId && !quiz.lesson_id
    return true
  })
}

export type QuestionSubjectKey = 'all' | 'unassigned' | `source:${string}` | `lesson:${string}`

export interface QuestionSubjectOption {
  value: QuestionSubjectKey
  label: string
  group: 'books' | 'classes'
}

export function subjectKeyFromValue(value: string): QuestionSubjectKey {
  if (value === 'unassigned') return 'unassigned'
  if (value.startsWith('lesson:')) {
    const id = value.slice('lesson:'.length)
    if (id) return `lesson:${id}`
  }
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
  if (subject.startsWith('lesson:')) return questionsForHome(quizzes, null, subject.slice('lesson:'.length))
  if (subject.startsWith('source:')) return questionsForHome(quizzes, subject.slice('source:'.length), null)
  return questionsForHome(quizzes, null, null)
}

/** Books and classes that have at least one question on this page. */
export function questionSubjectOptions(
  quizzes: Quiz[],
  names: { sourceName: (id: string) => string; lessonName: (id: string) => string },
): QuestionSubjectOption[] {
  const books = new Set<string>()
  const classes = new Set<string>()
  for (const quiz of questionsForHome(quizzes, null, null)) {
    if (quiz.lesson_id) classes.add(quiz.lesson_id)
    else if (quiz.source_id) books.add(quiz.source_id)
  }
  const byLabel = (left: QuestionSubjectOption, right: QuestionSubjectOption) =>
    left.label.localeCompare(right.label)
  const bookOptions = [...books]
    .map((id) => ({
      value: `source:${id}` as const,
      label: names.sourceName(id),
      group: 'books' as const,
    }))
    .sort(byLabel)
  const classOptions = [...classes]
    .map((id) => ({
      value: `lesson:${id}` as const,
      label: names.lessonName(id),
      group: 'classes' as const,
    }))
    .sort(byLabel)
  return [...bookOptions, ...classOptions]
}
