import { apiRequest, apiRequestVoid } from './apiClient'
import type { AnswerPool } from './answerPool'
import type { Quiz } from './workspaceApi'

export interface QuizUpdate {
  question: string
  format: string
  answer_pool?: AnswerPool
  evaluation_criteria?: string[]
  explanation: string | null
  difficulty: string
  bloom_level: string | null
}

export function updateQuiz(quizId: string, payload: QuizUpdate): Promise<Quiz> {
  return apiRequest<Quiz>(`/quizzes/${quizId}`, {
    method: 'PATCH',
    body: JSON.stringify(payload),
  })
}

export function deleteQuiz(quizId: string): Promise<void> {
  return apiRequestVoid(`/quizzes/${quizId}`, { method: 'DELETE' })
}
