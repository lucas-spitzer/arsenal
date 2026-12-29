import type { Phase } from '../../features/phase/phase'
import type { LucideIcon } from 'lucide-react'
import {
  BookOpen,
  CalendarDays,
  ChartColumn,
  HelpCircle,
  Layers,
  Library,
  MessageSquare,
  Trophy,
} from 'lucide-react'

export type AcademyPage =
  | 'leaderboard'
  | 'library'
  | 'reader'
  | 'wiki'
  | 'questions'
  | 'flashcards'
  | 'quiz'
  | 'scenarios'
  | 'discussions'
  | 'calendar'
  | 'objectives'
  | 'analytics'

// Scope passed when opening a runner from the Library (filter + focus target).
export type AcademyScope = {
  sourceId: string | null
  targetId: string | null
  /** Class to scope to. Quiz opens a Subject Exam on it. */
  lessonId?: string | null
  /** Knowledge run to study. Null opens the whole source, or every record from the rail. */
  projectId: string | null
  /** Discussions thread to open, e.g. one started from "Discuss this class". */
  threadId?: string | null
  /** Quiz batch to open. An `unassigned:` key selects questions with no knowledge batch. */
  batchKey?: string | null
  /** Wiki page limited to knowledge ELOs for the source. Null shows every other entry. */
  wikiKind?: 'elo' | null
}

export const emptyAcademyScope: AcademyScope = { sourceId: null, targetId: null, projectId: null, threadId: null }

/** Library question tile. Every role opens the question table for that source. */
export function questionTileOpen(item: {
  sourceId: string | null
  lessonId?: string | null
}): { page: 'questions'; sourceId: string | null; lessonId: string | null } {
  return { page: 'questions', sourceId: item.sourceId, lessonId: item.sourceId ? null : (item.lessonId ?? null) }
}

/** Quiz launch state from a scope: a source opens Subject Exam on it. */
export function quizLaunchFromScope(scope: Pick<AcademyScope, 'sourceId' | 'lessonId'>): {
  mode: 'full_practice' | 'subject'
  subjectKind: 'source' | 'lesson'
  subjectId: string
} {
  if (scope.sourceId) return { mode: 'subject', subjectKind: 'source', subjectId: scope.sourceId }
  if (scope.lessonId) return { mode: 'subject', subjectKind: 'lesson', subjectId: scope.lessonId }
  return { mode: 'full_practice', subjectKind: 'source', subjectId: '' }
}

export const academyRailItems: { id: AcademyPage; label: string; icon: LucideIcon; name?: string }[] = [
  { id: 'leaderboard', label: 'LDR', name: 'Leaderboard', icon: Trophy },
  { id: 'calendar', label: 'CAL', icon: CalendarDays },
  { id: 'library', label: 'LIB', icon: Library },
  { id: 'reader', label: 'RDR', icon: BookOpen },
  { id: 'discussions', label: 'CHT', name: 'Tutor', icon: MessageSquare },
  { id: 'flashcards', label: 'FLC', icon: Layers },
  { id: 'quiz', label: 'QIZ', icon: HelpCircle },
  { id: 'analytics', label: 'ANL', name: 'Analytics', icon: ChartColumn },
]

// Challenge surfaces stay hidden from students until Academics opens student_access.
// Phase II on The Basic School opens the quiz and the leaderboard for students.
// Flashcards are admin-only for now, for students and observers alike.
// Scenarios stay reachable from the Library for admins, but the rail no longer lists them.
const challengeAcademyPages = new Set<AcademyPage>(['leaderboard', 'quiz', 'analytics'])

/** Phase II quiz and leaderboard are open on The Basic School before the rest of the challenge. */
function studentSeesChallengePage(
  page: AcademyPage,
  studentAccess: boolean,
  phase: Phase,
  platoonWorkspace: boolean,
): boolean {
  if (phase === 'II' && platoonWorkspace && (page === 'quiz' || page === 'leaderboard')) return true
  return studentAccess
}
const alwaysAdminAcademyPages = new Set<AcademyPage>(['scenarios', 'flashcards'])

/** Flip cards stay hidden from students and observers after challenge pages open. */
export function showsFlashcardDeck(isAdmin: boolean): boolean {
  return isAdmin
}

export function defaultAcademyPage(
  isAdmin: boolean,
  studentAccess = false,
  phase: Phase = 'I',
  platoonWorkspace = true,
): AcademyPage {
  // Leaderboard and calendar belong to The Basic School. Other workspaces open the library.
  if (!platoonWorkspace) return 'library'
  if (phase === 'II') return 'calendar'
  if (isAdmin || studentAccess) return 'leaderboard'
  return 'calendar'
}

export function academyRailForRole(
  isAdmin: boolean,
  studentAccess = false,
  phase: Phase = 'I',
  platoonWorkspace = true,
) {
  const items = isAdmin
    ? academyRailItems
    : academyRailItems.filter((item) => {
        if (alwaysAdminAcademyPages.has(item.id)) return false
        if (challengeAcademyPages.has(item.id)) {
          return studentSeesChallengePage(item.id, studentAccess, phase, platoonWorkspace)
        }
        return true
      })
  const phased =
    phase === 'II'
      ? items.filter((item) => {
          // Flip cards stay with Academics on Phase II for students and observers.
          if (!isAdmin && item.id === 'flashcards') return false
          return true
        })
      : items
  if (!platoonWorkspace) {
    return phased.filter((item) => item.id !== 'leaderboard' && item.id !== 'calendar')
  }
  return phased
}

/** Reader deep links are `/app/reader/:sourceId`. Lesson links stay on `/app/elo`. */
export function isAcademyReaderLink(link: string): boolean {
  const path = link.split(/[?#]/, 1)[0] ?? ''
  return path === '/app/reader' || path.startsWith('/app/reader/')
}

export function academyPageForRole(
  page: AcademyPage,
  isAdmin: boolean,
  studentAccess = false,
  phase: Phase = 'I',
  platoonWorkspace = true,
): AcademyPage {
  if (!platoonWorkspace && (page === 'leaderboard' || page === 'calendar')) return 'library'
  if (phase === 'II' && !isAdmin && page === 'flashcards') {
    return platoonWorkspace ? 'calendar' : 'library'
  }
  if (isAdmin) return page
  if (alwaysAdminAcademyPages.has(page)) return defaultAcademyPage(false, studentAccess, phase, platoonWorkspace)
  if (challengeAcademyPages.has(page) && !studentSeesChallengePage(page, studentAccess, phase, platoonWorkspace)) {
    return defaultAcademyPage(false, false, phase, platoonWorkspace)
  }
  return page
}
