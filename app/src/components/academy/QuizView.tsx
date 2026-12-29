import { Check, Info, RotateCcw, Send, X } from 'lucide-react'
import { useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import { useAtlas } from '../../features/atlas/atlasContext'
import { usePhase } from '../../features/phase/phaseContext'
import { useWorkspace } from '../../features/workspace/workspaceContext'
import { useWorkspaceData } from '../../features/workspace/workspaceDataContext'
import {
  completeExam,
  startExam,
  submitExamAnswer,
  type AnswerSubmitResult,
  type ExamAttempt,
  type ExamQuestion,
  type SubjectKind,
} from '../../lib/atlasApi'
import { markAcademy } from '../../lib/academyPerf'
import { stemPicture } from '../../lib/assessmentVisual'
import { sourceDisplayName } from '../../lib/sourceDisplay'
import type { Quiz, Source } from '../../lib/workspaceApi'
import { AssessmentPicture } from './AssessmentPicture'
import { ChoiceOptions } from './ChoiceOptions.tsx'
import { answerLabels, isMultipleSelect, listPhrase } from './choiceOptions'
import { CORRECT_BURST_MS, CorrectBurst } from './CorrectBurst'
import { quizLaunchFromScope } from './types'
import { StudyHead, StudyPanel, StudySourceReference } from './StudySessionChrome'
import { useStudyFullscreen } from './useStudyFullscreen'

type Mode = 'full_practice' | 'subject'
type Miss = {
  quizId: string
  question: string
  selected: string
  answer: string
  shortAnswer: boolean
  feedback: string | null
}
type Answered = { picked: number[]; response: string; feedback: AnswerSubmitResult }

function isShortAnswerQuestion(question: ExamQuestion): boolean {
  return question.subtype === 'short_answer'
}

function isExamEligibleQuiz(quiz: Quiz): boolean {
  if (!quiz.question.trim()) return false
  const kind = quiz.subtype ?? quiz.question_type
  if (kind === 'short_answer') return true
  return quiz.options.length >= 2
}

export function QuizView({
  sourceId = null,
  lessonId = null,
}: {
  sourceId?: string | null
  lessonId?: string | null
}) {
  const { activeWorkspace } = useWorkspace()
  const { phase } = usePhase()
  const { quizzes, sources } = useWorkspaceData()
  useEffect(() => {
    markAcademy('quiz-open')
  }, [])
  const { setLifetimeAp } = useAtlas()
  const { fullscreen, toggle } = useStudyFullscreen()

  const [launch] = useState(() => quizLaunchFromScope({ sourceId, lessonId }))
  const [mode, setMode] = useState<Mode>(launch.mode)
  const [subjectKind, setSubjectKind] = useState<SubjectKind>(launch.subjectKind)
  const [subjectId, setSubjectId] = useState(launch.subjectId)
  const [attempt, setAttempt] = useState<ExamAttempt | null>(null)
  const [index, setIndex] = useState(0)
  const [picked, setPicked] = useState<number[]>([])
  const [responseDraft, setResponseDraft] = useState('')
  const [feedback, setFeedback] = useState<AnswerSubmitResult | null>(null)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [finished, setFinished] = useState(false)
  const [misses, setMisses] = useState<Miss[]>([])
  const [apGained, setApGained] = useState(0)
  const [masteredCount, setMasteredCount] = useState(0)
  const [floatLabel, setFloatLabel] = useState<string | null>(null)
  const [answered, setAnswered] = useState<Record<number, Answered>>({})
  const burstTimer = useRef<number | undefined>(undefined)
  const finishing = useRef(false)

  useEffect(() => () => window.clearTimeout(burstTimer.current), [])

  const subjectOptions = useMemo(() => {
    const sourceOpts = sources.map((source) => ({
      kind: 'source' as const,
      id: source.id,
      name: sourceDisplayName(source),
      count: quizzes.filter((quiz) => quiz.source_id === source.id && isExamEligibleQuiz(quiz)).length,
    }))
    return sourceOpts.filter((row) => row.count >= 10)
  }, [sources, quizzes])
  const subjectReady = subjectOptions.some((row) => row.kind === subjectKind && row.id === subjectId)
  const tacticsSource = useMemo(
    () => (phase === 'II' ? sources.find(isTacticsSource) ?? null : null),
    [phase, sources],
  )
  const tacticsReady = Boolean(tacticsSource)

  useEffect(() => {
    if (!tacticsSource) return
    setMode('subject')
    setSubjectKind('source')
    setSubjectId(tacticsSource.id)
  }, [tacticsSource])

  const questions = attempt?.questions ?? []
  const current: ExamQuestion | null = questions[index] ?? null
  const picture = current ? stemPicture(current.visual) : null
  const multiple = isMultipleSelect(current?.subtype)
  const shortAnswer = current ? isShortAnswerQuestion(current) : false
  const revealed = feedback !== null
  const isLast = index >= questions.length - 1

  const begin = async () => {
    if (!activeWorkspace) return
    const examType: Mode = phase === 'II' ? 'subject' : mode
    const examSubjectKind: SubjectKind = phase === 'II' ? 'source' : subjectKind
    const examSubjectId = phase === 'II' ? tacticsSource?.id ?? '' : subjectId
    if (phase === 'II' && !examSubjectId) {
      setError('MCDP 1-3 Tactics is not available yet.')
      return
    }
    setError(null)
    setFinished(false)
    setMisses([])
    setApGained(0)
    setMasteredCount(0)
    setFeedback(null)
    setPicked([])
    setResponseDraft('')
    setIndex(0)
    setAnswered({})
    try {
      const next = await startExam(activeWorkspace.id, {
        exam_type: examType,
        subject_kind: examType === 'subject' ? examSubjectKind : null,
        subject_id: examType === 'subject' ? examSubjectId || null : null,
      }, phase)
      setAttempt(next)
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not start the exam.')
    }
  }

  const submitChoice = async (indices: number[]) => {
    if (!activeWorkspace || !attempt || !current || feedback !== null || submitting) return
    const choosingSeveral = isMultipleSelect(current.subtype)
    setSubmitting(true)
    setPicked(indices)
    setError(null)
    try {
      const result = await submitExamAnswer(activeWorkspace.id, attempt.id, {
        quiz_id: current.quiz_id,
        question: current.question,
        options: current.options,
        ...(choosingSeveral ? { selected_indices: indices } : { selected_index: indices[0] ?? 0 }),
      })
      applyExamResult(result, {
        picked: indices,
        response: '',
        selected: listPhrase(indices.map((optionIndex) => current.options[optionIndex] ?? '').filter(Boolean)),
        answer: listPhrase(answerLabels(result.correct_options, result.right_answer)),
        shortAnswer: false,
      })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not submit that answer.')
      if (!choosingSeveral) setPicked([])
    } finally {
      setSubmitting(false)
    }
  }

  const applyExamResult = (
    result: AnswerSubmitResult,
    saved: { picked: number[]; response: string; selected: string; answer: string; shortAnswer: boolean },
  ) => {
    if (!current) return
    setFeedback(result)
    setAnswered((rows) => ({
      ...rows,
      [index]: { picked: saved.picked, response: saved.response, feedback: result },
    }))
    setLifetimeAp(result.lifetime_ap)
    setApGained((value) => value + result.points_total)
    if (result.newly_mastered) setMasteredCount((value) => value + 1)
    if (result.correct) {
      setFloatLabel(result.points_total > 0 ? `+${result.points_total} AP` : '')
      window.clearTimeout(burstTimer.current)
      burstTimer.current = window.setTimeout(() => setFloatLabel(null), CORRECT_BURST_MS)
    }
    if (!result.correct) {
      setMisses((rows) => [
        ...rows,
        {
          quizId: current.quiz_id,
          question: current.question,
          selected: saved.selected,
          answer: saved.answer,
          shortAnswer: saved.shortAnswer,
          feedback: result.feedback ?? null,
        },
      ])
    }
  }

  const submitShortAnswer = async (event: FormEvent) => {
    event.preventDefault()
    const text = responseDraft.trim()
    if (!activeWorkspace || !attempt || !current || !text || feedback !== null || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      const result = await submitExamAnswer(activeWorkspace.id, attempt.id, {
        quiz_id: current.quiz_id,
        question: current.question,
        options: [],
        response: text,
      })
      applyExamResult(result, {
        picked: [],
        response: text,
        selected: text,
        answer: '',
        shortAnswer: true,
      })
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : 'Could not submit that answer.')
    } finally {
      setSubmitting(false)
    }
  }

  const choose = (optionIndex: number) => {
    if (!current || feedback !== null || submitting) return
    if (isMultipleSelect(current.subtype)) {
      setPicked((currentPicked) =>
        currentPicked.includes(optionIndex)
          ? currentPicked.filter((index) => index !== optionIndex)
          : [...currentPicked, optionIndex],
      )
      return
    }
    void submitChoice([optionIndex])
  }

  const showQuestion = (target: number) => {
    const saved = answered[target]
    window.clearTimeout(burstTimer.current)
    setFloatLabel(null)
    setIndex(target)
    setPicked(saved?.picked ?? [])
    setResponseDraft(saved?.response ?? '')
    setFeedback(saved?.feedback ?? null)
  }

  const next = async () => {
    if (!revealed || !activeWorkspace || !attempt || submitting) return
    if (isLast) {
      if (finishing.current) return
      finishing.current = true
      try {
        const done = await completeExam(activeWorkspace.id, attempt.id)
        setAttempt(done)
        setFinished(true)
      } catch (caught) {
        setError(caught instanceof Error ? caught.message : 'Could not finish the exam.')
      } finally {
        finishing.current = false
      }
      return
    }
    showQuestion(index + 1)
  }

  const prev = () => {
    if (index <= 0 || submitting) return
    showQuestion(index - 1)
  }

  // Arrow keys page through the exam like the pager. Ignored while typing in a form control.
  useEffect(() => {
    if (!attempt || finished) return
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== 'ArrowLeft' && event.key !== 'ArrowRight') return
      if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
      const target = event.target as HTMLElement | null
      if (target && (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))) return
      event.preventDefault()
      if (event.key === 'ArrowLeft') prev()
      else void next()
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  })

  const reset = () => {
    setAttempt(null)
    setFinished(false)
    setIndex(0)
    setAnswered({})
    setPicked([])
    setResponseDraft('')
    setFeedback(null)
    setMisses([])
    setApGained(0)
    setMasteredCount(0)
    setError(null)
  }

  return (
    <section className="study-session study-session--practice">
      <StudyHead
        eyebrow="Knowledge check"
        title="Quiz"
        description={
          phase === 'II'
            ? 'Ten questions from MCDP 1-3 Tactics.'
            : 'A full exam draws thirty questions. Subject exams draw ten from one source or class.'
        }
      />

      <div className="study-stage study-stage--wide">
        {!attempt ? (
          <div className="quiz__launch">
            <div className="quiz__launch-copy">
              <h2>{phase === 'II' ? 'MCDP 1-3 Tactics' : 'Choose a graded practice exam'}</h2>
            </div>
            <div className="quiz__picks quiz__picks--launch">
              {phase === 'II' ? null : (
              <div className="disc__seg quiz__launch-seg" role="group" aria-label="Exam mode">
                <button
                  type="button"
                  className={`disc__seg-btn${mode === 'full_practice' ? ' is-active' : ''}`}
                  onClick={() => setMode('full_practice')}
                >
                  Full Exam (30)
                </button>
                <button
                  type="button"
                  className={`disc__seg-btn${mode === 'subject' ? ' is-active' : ''}`}
                  onClick={() => setMode('subject')}
                >
                  Subject Exam (10)
                </button>
              </div>
              )}
              {phase !== 'II' && mode === 'subject' ? (
                <label className="lib__select lib__select--wide">
                  <span className="lib__select-label">Subject</span>
                  <select
                    value={subjectReady ? `${subjectKind}:${subjectId}` : ''}
                    onChange={(event) => {
                      const [kind, id] = event.target.value.split(':')
                      if (kind === 'source' || kind === 'lesson') {
                        setSubjectKind(kind)
                        setSubjectId(id ?? '')
                      }
                    }}
                  >
                    <option value="">Select a source</option>
                    {subjectOptions.map((row) => (
                      <option key={`${row.kind}:${row.id}`} value={`${row.kind}:${row.id}`}>
                        {row.name} ({row.count})
                      </option>
                    ))}
                  </select>
                </label>
              ) : null}
              <button
                type="button"
                className="study__btn study__btn--primary quiz__launch-cta"
                onClick={() => void begin()}
                disabled={phase === 'II' ? !tacticsReady : mode === 'subject' && !subjectReady}
              >
                Start exam
              </button>
              {error ? <p className="quiz__score-note">{error}</p> : null}
            </div>
          </div>
        ) : null}

        {attempt && finished ? (
          <div className="quiz quiz--result quiz--result-center">
            <p className="quiz__score">
              {attempt.correct_count} of {attempt.question_count} correct
            </p>
            <p className="quiz__score-note">
              +{apGained} AP
              {masteredCount > 0 ? ` · ${masteredCount} newly mastered` : ''}
            </p>
            {misses.length > 0 ? (
              <ul className="quiz__misses">
                {misses.map((miss) => (
                  <li key={miss.quizId}>
                    <p className="quiz__miss-question">{miss.question}</p>
                    {miss.shortAnswer ? (
                      <>
                        <p>You wrote {miss.selected}.</p>
                        {miss.feedback ? <p>{miss.feedback}</p> : null}
                      </>
                    ) : (
                      <p>
                        You picked {miss.selected}. The answer is {miss.answer}.
                      </p>
                    )}
                  </li>
                ))}
              </ul>
            ) : (
              <p className="quiz__score-note">Every question was correct.</p>
            )}
            <button type="button" className="study__btn" onClick={reset}>
              <RotateCcw size={16} /> New exam
            </button>
          </div>
        ) : null}

        {attempt && !finished && current ? (
          <>
            <StudyPanel
              fullscreen={fullscreen}
              onToggleFullscreen={toggle}
              meta={
                <span className="pill">
                  {attempt.exam_type === 'full_practice' ? 'Full Exam' : attempt.subject_name || 'Subject'}
                </span>
              }
              progress={{ current: index + 1, total: questions.length }}
              pager={{
                onPrev: prev,
                onNext: () => void next(),
                prevDisabled: index <= 0 || submitting,
                nextDisabled: !revealed,
                label: isLast && revealed ? 'Finish' : current.subject_name || 'Next',
              }}
            >
              <div className="quiz quiz--prompt" style={{ position: 'relative' }}>
                {floatLabel !== null ? (
                  <CorrectBurst key={current.quiz_id} label={floatLabel} mastery={Boolean(feedback?.newly_mastered)} />
                ) : null}
                {feedback?.newly_mastered ? (
                  <p className="ap-mastery-banner">Concept mastered · +3 bonus</p>
                ) : null}
                {picture ? <AssessmentPicture visual={picture} text={current.question} /> : null}
                <p className="quiz__question">{current.question}</p>
                {shortAnswer ? (
                  <form className="quiz__short-answer" onSubmit={(event) => void submitShortAnswer(event)}>
                    <label className="lib__select">
                      <span className="lib__select-label">Your answer</span>
                      <textarea
                        className="as-wiki__input"
                        rows={4}
                        value={responseDraft}
                        disabled={revealed || submitting}
                        onChange={(event) => setResponseDraft(event.target.value)}
                        placeholder="Write a short answer"
                      />
                    </label>
                    {feedback ? (
                      <p className={`quiz__short-verdict${feedback.correct ? ' is-correct' : ' is-wrong'}`}>
                        {feedback.correct ? (
                          <>
                            <Check size={16} /> Pass
                          </>
                        ) : (
                          <>
                            <X size={16} /> Needs work
                          </>
                        )}
                      </p>
                    ) : null}
                    {feedback?.feedback ? <p className="quiz__explain">{feedback.feedback}</p> : null}
                    {!revealed ? (
                      <button type="submit" className="study__btn" disabled={submitting || !responseDraft.trim()}>
                        <Send size={16} /> {submitting ? 'Grading…' : 'Submit answer'}
                      </button>
                    ) : null}
                  </form>
                ) : (
                  <ChoiceOptions
                    options={current.options}
                    multiple={multiple}
                    picked={picked}
                    revealed={revealed}
                    submitting={submitting}
                    correctOptions={answerLabels(feedback?.correct_options, feedback?.right_answer)}
                    onPick={choose}
                    onCheck={() => void submitChoice(picked)}
                  />
                )}
                {revealed && feedback?.explanation ? (
                  <p className="quiz__explain">
                    <Info size={15} /> {feedback.explanation}
                  </p>
                ) : null}
                {error ? <p className="quiz__score-note">{error}</p> : null}
              </div>
            </StudyPanel>
            <StudySourceReference
              sourceId={current.subject_kind === 'source' ? (current.subject_id ?? null) : null}
              sourceName={current.subject_name ?? 'Subject'}
            />
          </>
        ) : null}
      </div>
    </section>
  )
}

/** MCDP 1-3 Tactics. Other 1-series publications stay off the Phase II exam. */
function isTacticsSource(source: Source): boolean {
  const slug = source.slug.toLowerCase()
  if (slug.includes('1-3') && slug.includes('tactic')) return true
  const name = sourceDisplayName(source).toLowerCase()
  return name.includes('1-3') && name.includes('tactic')
}
