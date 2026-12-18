import { Check, Search } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'
import { isAdminAccess } from '../../features/auth/access'
import { useAuth } from '../../features/auth/authContext'
import { useWorkspace } from '../../features/workspace/workspaceContext'
import { useWorkspaceData } from '../../features/workspace/workspaceDataContext'
import { emptyPool, hasPool, type AnswerPool } from '../../lib/answerPool'
import { listQuestionProgress } from '../../lib/atlasApi'
import { useLessons } from '../../lib/useLessons'
import {
  questionSubjectOptions,
  questionsForSubject,
  subjectKeyFromValue,
  type QuestionSubjectKey,
} from '../../lib/questionLibrary'
import { sourceDisplayName } from '../../lib/sourceDisplay'
import { deleteQuiz, updateQuiz } from '../../lib/questionsApi'
import type { Quiz } from '../../lib/workspaceApi'
import { StudyHead } from './StudySessionChrome'
import { WeakQuestionPractice } from './WeakQuestionPractice'

const FORMATS = [
  { value: 'multiple_choice', label: 'Multiple choice' },
  { value: 'true_false_correction', label: 'True or false, with a correction' },
  { value: 'multiple_select', label: 'Multiple selection' },
  { value: 'short_answer', label: 'Short answer' },
] as const

const BLOOM_LEVELS = [
  { value: '', label: 'Any level' },
  { value: 'remember', label: 'Remember' },
  { value: 'understand', label: 'Understand' },
  { value: 'apply', label: 'Apply' },
  { value: 'analyze', label: 'Analyze' },
] as const

const DIFFICULTIES = ['easy', 'medium', 'hard'] as const
const SHORT_ANSWER = 'short_answer'
const TRUE_FALSE = 'true_false_correction'
/** Atlas marks a question mastered on the fifth correct answer. */
const MASTERY_CORRECT = 5

type QuestionFormat = (typeof FORMATS)[number]['value']
type Difficulty = (typeof DIFFICULTIES)[number]

interface QuestionDraft {
  question: string
  format: QuestionFormat
  bloom: string
  difficulty: Difficulty
  explanation: string
  criteria: string
  pool: AnswerPool
}

const FORMAT_LABEL: Record<string, string> = {
  multiple_choice: 'Multiple choice',
  true_false: 'True or false',
  true_false_correction: 'True or false',
  multiple_select: 'Multiple selection',
  short_answer: 'Short answer',
}

function asFormat(value: string | null | undefined): QuestionFormat {
  if (value === 'true_false' || value === TRUE_FALSE) return TRUE_FALSE
  if (value === 'multiple_select' || value === SHORT_ANSWER || value === 'multiple_choice') return value
  return 'multiple_choice'
}

function editorFormat(quiz: Quiz): QuestionFormat {
  return asFormat(quiz.subtype || quiz.question_type)
}

function asDifficulty(value: string): Difficulty {
  if (value === 'easy' || value === 'hard') return value
  return 'medium'
}

function seedPool(quiz: Quiz, format: QuestionFormat): AnswerPool {
  if (hasPool(quiz.answer_pool)) return quiz.answer_pool
  if (format === SHORT_ANSWER) return emptyPool()
  if (format === TRUE_FALSE) {
    const statement = quiz.question
    const isTrue = quiz.correct_answer.trim().toLowerCase() === 'true'
    return {
      correct: isTrue && statement ? [statement] : [],
      distractors: !isTrue && statement ? [{ text: statement, misconception: quiz.explanation ?? '' }] : [],
      show_count: 2,
    }
  }
  const correct =
    format === 'multiple_select'
      ? quiz.correct_answer
          .split(';')
          .map((part) => part.trim())
          .filter(Boolean)
      : quiz.correct_answer
        ? [quiz.correct_answer]
        : []
  const correctSet = new Set(correct)
  const options = quiz.options ?? []
  return {
    correct,
    distractors: options.filter((option) => !correctSet.has(option)).map((text) => ({ text, misconception: '' })),
    show_count: Math.max(2, options.length || 4),
  }
}

function draftFromQuiz(quiz: Quiz): QuestionDraft {
  const format = editorFormat(quiz)
  return {
    question: quiz.question,
    format,
    bloom: BLOOM_LEVELS.some((level) => level.value === (quiz.bloom_level ?? '')) ? (quiz.bloom_level ?? '') : '',
    difficulty: asDifficulty(quiz.difficulty),
    explanation: quiz.explanation ?? '',
    criteria: (quiz.evaluation_criteria ?? []).map((item) => String(item)).join('\n'),
    pool: seedPool(quiz, format),
  }
}

function formatLabel(quiz: Quiz): string {
  return FORMAT_LABEL[quiz.subtype || quiz.question_type] ?? quiz.question_type
}

function answerText(quiz: Quiz): string {
  if ((quiz.subtype || quiz.question_type) === SHORT_ANSWER) {
    const lines = (quiz.evaluation_criteria ?? []).map((item) => String(item)).filter(Boolean)
    return lines.length > 0 ? lines.join('; ') : 'Short answer'
  }
  return quiz.correct_answer || 'No answer'
}

function PoolEditor({
  pool,
  format,
  onChange,
}: {
  pool: AnswerPool
  format: QuestionFormat
  onChange: (pool: AnswerPool) => void
}) {
  const trueFalse = format === TRUE_FALSE
  const setCorrect = (correct: string[]) => onChange({ ...pool, correct })
  const setDistractors = (distractors: AnswerPool['distractors']) => onChange({ ...pool, distractors })

  return (
    <div className="academy-wiki__items-edit">
      <div className="academy-wiki__items-edit">
        <span className="academy-wiki__category">{trueFalse ? 'True statements' : 'Correct answers'}</span>
        {pool.correct.map((text, index) => (
          <div className="academy-wiki__item-edit" key={`correct-${index}`}>
            <input
              className="academy-wiki__input"
              value={text}
              aria-label={trueFalse ? `True statement ${index + 1}` : `Correct answer ${index + 1}`}
              onChange={(event) => {
                const next = event.target.value
                setCorrect(pool.correct.map((row, rowIndex) => (rowIndex === index ? next : row)))
              }}
            />
            <button
              type="button"
              className="academy-wiki__action academy-wiki__action--cancel"
              onClick={() => setCorrect(pool.correct.filter((_, rowIndex) => rowIndex !== index))}
            >
              Remove
            </button>
          </div>
        ))}
        <button
          type="button"
          className="academy-wiki__action"
          onClick={() => setCorrect([...pool.correct, ''])}
        >
          {trueFalse ? 'Add true statement' : 'Add correct answer'}
        </button>
      </div>
      <div className="academy-wiki__items-edit">
        <span className="academy-wiki__category">{trueFalse ? 'False statements' : 'Distractors'}</span>
        {pool.distractors.map((row, index) => (
          <div className="academy-wiki__item-edit" key={`distractor-${index}`}>
            <input
              className="academy-wiki__input"
              value={row.text}
              aria-label={trueFalse ? `False statement ${index + 1}` : `Distractor ${index + 1}`}
              placeholder={trueFalse ? 'False statement' : 'Wrong option'}
              onChange={(event) => {
                const text = event.target.value
                setDistractors(pool.distractors.map((item, rowIndex) => (rowIndex === index ? { ...item, text } : item)))
              }}
            />
            <input
              className="academy-wiki__input"
              value={row.misconception ?? ''}
              aria-label={trueFalse ? `Correction ${index + 1}` : `Misconception ${index + 1}`}
              placeholder={trueFalse ? 'Correction' : 'Misconception'}
              onChange={(event) => {
                const misconception = event.target.value
                setDistractors(
                  pool.distractors.map((item, rowIndex) => (rowIndex === index ? { ...item, misconception } : item)),
                )
              }}
            />
            <button
              type="button"
              className="academy-wiki__action academy-wiki__action--cancel"
              onClick={() => setDistractors(pool.distractors.filter((_, rowIndex) => rowIndex !== index))}
            >
              Remove
            </button>
          </div>
        ))}
        <button
          type="button"
          className="academy-wiki__action"
          onClick={() => setDistractors([...pool.distractors, { text: '', misconception: '' }])}
        >
          {trueFalse ? 'Add false statement' : 'Add distractor'}
        </button>
      </div>
      {trueFalse ? null : (
        <label className="academy-wiki__select">
          <span>Shown</span>
          <input
            type="number"
            min={2}
            value={pool.show_count}
            aria-label="Options shown"
            onChange={(event) => {
              const next = Number.parseInt(event.target.value, 10)
              if (!Number.isFinite(next)) return
              onChange({ ...pool, show_count: Math.max(2, next) })
            }}
          />
        </label>
      )}
    </div>
  )
}

function QuestionProgress({ correct }: { correct: number }) {
  const mastered = correct >= MASTERY_CORRECT
  return (
    <span className="academy-wiki__progress-value">
      {correct} correct
      {mastered ? (
        <span className="academy-wiki__mastery" title="Mastered">
          <Check size={12} strokeWidth={3} aria-hidden="true" />
          <span className="sr-only">Mastered</span>
        </span>
      ) : null}
    </span>
  )
}

function QuestionRow({
  quiz,
  correctCount,
  canEdit,
  onPractice,
  onChanged,
  onEditingChange,
}: {
  quiz: Quiz
  correctCount: number
  canEdit: boolean
  onPractice: (quiz: Quiz) => void
  onChanged: () => Promise<void>
  onEditingChange: (editing: boolean) => void
}) {
  const [isEditing, setIsEditing] = useState(false)
  const [draft, setDraft] = useState<QuestionDraft>(() => draftFromQuiz(quiz))
  const [isBusy, setIsBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const isShortAnswer = draft.format === SHORT_ANSWER

  const update = (patch: Partial<QuestionDraft>) => {
    setDraft((current) => ({ ...current, ...patch }))
  }

  const openEdit = () => {
    setDraft(draftFromQuiz(quiz))
    setError(null)
    setIsEditing(true)
    onEditingChange(true)
  }

  const closeEdit = () => {
    setIsEditing(false)
    onEditingChange(false)
  }

  const save = async () => {
    setIsBusy(true)
    setError(null)
    try {
      await updateQuiz(quiz.id, {
        question: draft.question,
        format: draft.format,
        explanation: draft.explanation.trim() || null,
        difficulty: draft.difficulty,
        bloom_level: draft.bloom || null,
        ...(isShortAnswer
          ? {
              evaluation_criteria: draft.criteria
                .split('\n')
                .map((line) => line.trim())
                .filter(Boolean),
            }
          : { answer_pool: draft.pool }),
      })
      await onChanged()
      closeEdit()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not save the question.')
    } finally {
      setIsBusy(false)
    }
  }

  const remove = async () => {
    if (!window.confirm('Delete this question? Practice progress and exam answers for it are removed.')) return
    setIsBusy(true)
    setError(null)
    try {
      await deleteQuiz(quiz.id)
      await onChanged()
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not delete the question.')
    } finally {
      setIsBusy(false)
    }
  }

  if (isEditing) {
    return (
      <tr className="academy-wiki__row academy-wiki__row--edit">
        <td colSpan={5}>
          <div className="academy-wiki__edit">
            <textarea
              className="academy-wiki__textarea academy-wiki__textarea--definition"
              rows={3}
              value={draft.question}
              onChange={(event) => update({ question: event.target.value })}
              aria-label={draft.format === TRUE_FALSE ? 'Statement shown by default' : 'Question'}
            />
            <div className="academy-wiki__edit-row">
              <label className="academy-wiki__select">
                <span>Format</span>
                <select
                  value={draft.format}
                  aria-label="Format"
                  onChange={(event) => update({ format: asFormat(event.target.value) })}
                >
                  {FORMATS.map((format) => (
                    <option key={format.value} value={format.value}>
                      {format.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="academy-wiki__select">
                <span>Level</span>
                <select
                  value={draft.bloom}
                  aria-label="Cognitive level"
                  onChange={(event) => update({ bloom: event.target.value })}
                >
                  {BLOOM_LEVELS.map((level) => (
                    <option key={level.value || 'any'} value={level.value}>
                      {level.label}
                    </option>
                  ))}
                </select>
              </label>
              <label className="academy-wiki__select">
                <span>Difficulty</span>
                <select
                  value={draft.difficulty}
                  aria-label="Difficulty"
                  onChange={(event) => update({ difficulty: asDifficulty(event.target.value) })}
                >
                  {DIFFICULTIES.map((value) => (
                    <option key={value} value={value}>
                      {value}
                    </option>
                  ))}
                </select>
              </label>
            </div>
            {isShortAnswer ? (
              <textarea
                className="academy-wiki__textarea"
                rows={4}
                value={draft.criteria}
                onChange={(event) => update({ criteria: event.target.value })}
                aria-label="Evaluation criteria, one per line"
                placeholder="One criterion per line"
              />
            ) : (
              <PoolEditor pool={draft.pool} format={draft.format} onChange={(pool) => update({ pool })} />
            )}
            <textarea
              className="academy-wiki__textarea"
              rows={2}
              value={draft.explanation}
              onChange={(event) => update({ explanation: event.target.value })}
              aria-label="Explanation"
              placeholder="Explanation"
            />
            {error ? <p className="academy-wiki__error">{error}</p> : null}
            <div className="academy-wiki__actions">
              <button
                type="button"
                className="academy-wiki__action academy-wiki__action--save"
                disabled={isBusy}
                onClick={() => void save()}
              >
                Save
              </button>
              <button
                type="button"
                className="academy-wiki__action academy-wiki__action--cancel"
                disabled={isBusy}
                onClick={closeEdit}
              >
                Cancel
              </button>
            </div>
          </div>
        </td>
      </tr>
    )
  }

  return (
    <tr className="academy-wiki__row">
      <td className="academy-wiki__label">{quiz.question}</td>
      {canEdit ? <td className="academy-wiki__definition">{answerText(quiz)}</td> : null}
      <td className="academy-wiki__kind">
        <span className="academy-wiki__pill">{formatLabel(quiz)}</span>
      </td>
      <td className="academy-wiki__progress">
        <QuestionProgress correct={correctCount} />
      </td>
      <td className="academy-wiki__row-actions">
        <div className="academy-wiki__actions">
          <button type="button" className="anl__practice" onClick={() => onPractice(quiz)}>
            Practice
          </button>
          {canEdit ? (
            <>
              <button type="button" className="academy-wiki__action academy-wiki__action--edit" disabled={isBusy} onClick={openEdit}>
                Edit
              </button>
              <button
                type="button"
                className="academy-wiki__action academy-wiki__action--deprecate"
                disabled={isBusy}
                onClick={() => void remove()}
              >
                Delete
              </button>
            </>
          ) : null}
        </div>
        {error ? <p className="academy-wiki__error">{error}</p> : null}
      </td>
    </tr>
  )
}

export function AcademyQuestions() {
  const { quizzes, sources, isLoading, error, refresh } = useWorkspaceData()
  const { activeWorkspace } = useWorkspace()
  const { lessons } = useLessons(activeWorkspace?.id ?? null)
  const { approvedUser } = useAuth()
  const canEdit = isAdminAccess(approvedUser?.role)
  const [query, setQuery] = useState('')
  const [isEditing, setIsEditing] = useState(false)
  const [practicing, setPracticing] = useState<Quiz | null>(null)
  const [subject, setSubject] = useState<QuestionSubjectKey>('all')
  const [correctByQuiz, setCorrectByQuiz] = useState<Record<string, number>>({})
  const [progressNonce, setProgressNonce] = useState(0)
  const workspaceId = activeWorkspace?.id ?? null

  useEffect(() => {
    if (!workspaceId) return
    let cancelled = false
    listQuestionProgress(workspaceId)
      .then((rows) => {
        if (cancelled) return
        const counts: Record<string, number> = {}
        for (const row of rows) counts[row.quiz_id] = row.correct_count
        setCorrectByQuiz(counts)
      })
      .catch(() => {
        // Keep the last counts. A failed refresh should not blank the column.
      })
    return () => {
      cancelled = true
    }
  }, [workspaceId, progressNonce])

  const subjects = useMemo(
    () =>
      questionSubjectOptions(quizzes, {
        sourceName: (id) => {
          const source = sources.find((item) => item.id === id)
          return source ? sourceDisplayName(source) : 'Book'
        },
        lessonName: (id) => lessons.find((lesson) => lesson.id === id)?.title ?? 'Class',
      }),
    [quizzes, sources, lessons],
  )
  const selected = subjects.some((option) => option.value === subject) ? subject : 'all'
  const bookSubjects = subjects.filter((option) => option.group === 'books')
  const classSubjects = subjects.filter((option) => option.group === 'classes')

  const visible = useMemo(() => {
    const needle = query.trim().toLowerCase()
    return questionsForSubject(quizzes, selected).filter((quiz) => {
      if (!needle) return true
      const haystack = `${quiz.question} ${quiz.correct_answer} ${quiz.explanation ?? ''}`.toLowerCase()
      return haystack.includes(needle)
    })
  }, [quizzes, selected, query])

  return (
    <section className="study-session academy-wiki">
      <StudyHead
        eyebrow="Academy"
        title="Questions"
        description={
          canEdit
            ? 'Practice, edit, or delete questions. Filter by book or class.'
            : 'Practice one question at a time.'
        }
        stats={[{ value: visible.length, label: 'questions' }]}
      />

      {error ? <p className="academy-wiki__error">{error}</p> : null}

      {practicing ? (
        <WeakQuestionPractice
          key={practicing.id}
          quiz={practicing}
          stem={practicing.question}
          subjectName="Questions"
          onBack={() => {
            setPracticing(null)
            setProgressNonce((value) => value + 1)
          }}
        />
      ) : (
        <>
          {isEditing ? null : (
            <div className="lib__search academy-wiki__search">
              <Search size={16} aria-hidden="true" />
              <input
                placeholder="Search questions…"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
                aria-label="Search questions"
              />
            </div>
          )}

          {isLoading && quizzes.length === 0 ? (
            <div className="lib__empty">
              <p className="lib__empty-title">Loading questions</p>
              <p className="lib__empty-copy">Fetching questions for this workspace.</p>
            </div>
          ) : questionsForSubject(quizzes, 'all').length === 0 ? (
            <div className="lib__empty">
              <p className="lib__empty-title">No questions yet</p>
              <p className="lib__empty-copy">
                Questions for a book or class show up here after they are produced in Foundry.
              </p>
            </div>
          ) : (
            <section className="academy-wiki__panel">
              <div className="academy-wiki__panel-head">
                <h2>Questions</h2>
                <span className="academy-wiki__count">{visible.length}</span>
                <label className="academy-wiki__select academy-wiki__subject">
                  <span className="sr-only">Subject</span>
                  <select
                    aria-label="Subject"
                    value={selected}
                    onChange={(event) => setSubject(subjectKeyFromValue(event.target.value))}
                  >
                    <option value="all">All subjects</option>
                    {bookSubjects.length > 0 ? (
                      <optgroup label="Books">
                        {bookSubjects.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </optgroup>
                    ) : null}
                    {classSubjects.length > 0 ? (
                      <optgroup label="Classes">
                        {classSubjects.map((option) => (
                          <option key={option.value} value={option.value}>
                            {option.label}
                          </option>
                        ))}
                      </optgroup>
                    ) : null}
                  </select>
                </label>
              </div>
              {visible.length === 0 ? (
                <div className="lib__empty">
                  <p className="lib__empty-title">No matching questions</p>
                  <p className="lib__empty-copy">Adjust the search or choose another subject.</p>
                </div>
              ) : (
              <div className="academy-wiki__table-wrap">
                <table className="academy-wiki__table academy-wiki__table--questions">
                  <thead>
                    <tr>
                      <th>Question</th>
                      {canEdit ? <th>Answer</th> : null}
                      <th>Type</th>
                      <th>Progress</th>
                      <th>Actions</th>
                    </tr>
                  </thead>
                  <tbody>
                    {visible.map((quiz) => (
                      <QuestionRow
                        key={quiz.id}
                        quiz={quiz}
                        correctCount={correctByQuiz[quiz.id] ?? 0}
                        canEdit={canEdit}
                        onPractice={setPracticing}
                        onChanged={refresh}
                        onEditingChange={setIsEditing}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
              )}
            </section>
          )}
        </>
      )}
    </section>
  )
}
