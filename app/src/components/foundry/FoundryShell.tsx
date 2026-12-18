import { LogOut } from 'lucide-react'
import { lazy, Suspense, useEffect, useState } from 'react'
import { matchPath, useLocation, useNavigate, useSearchParams } from 'react-router-dom'
import { AcademyContent } from '../academy/AcademyContent'
import { AcademyDock } from '../academy/AcademyDock'
import {
  emptyAcademyScope,
  academyPageForRole,
  academyRailForRole,
  academyRailItems,
  type AcademyPage,
  type AcademyScope,
} from '../academy/types'
import { useAtlas } from '../../features/atlas/atlasContext'
import { usePhase } from '../../features/phase/phaseContext'
import { PhaseSelect } from '../academy/PhaseSelect'
import { isAdminAccess, isPlatoonWorkspace } from '../../features/auth/access'
import { useWorkspace } from '../../features/workspace/workspaceContext'
import { signOut } from '../../features/auth/authService'
import { useAuth } from '../../features/auth/authContext'
import { useAcademyMobile } from '../../hooks/useAcademyMobile'
import { Loader } from '../shared/Loader'
import { railIconSize, railItems, type FoundryPage } from './types'

const FoundryDesign = lazy(() =>
  import('./design/FoundryDesign').then((module) => ({ default: module.FoundryDesign })),
)
const FoundryOps = lazy(() =>
  import('./FoundryOps').then((module) => ({ default: module.FoundryOps })),
)
const FoundryStages = lazy(() =>
  import('./FoundryStages').then((module) => ({ default: module.FoundryStages })),
)
const FoundrySources = lazy(() =>
  import('./FoundrySources').then((module) => ({ default: module.FoundrySources })),
)
const FoundryStageSettings = lazy(() =>
  import('./FoundryStageSettings').then((module) => ({ default: module.FoundryStageSettings })),
)
const FoundryWorkspaces = lazy(() =>
  import('./FoundryWorkspaces').then((module) => ({ default: module.FoundryWorkspaces })),
)

type AppMode = 'foundry' | 'academy'

const SHELL_STORAGE_KEY = 'arsenal.foundryShell'

const foundryPageIds = new Set(railItems.map((item) => item.id))
const academyRailPageIds = new Set(academyRailItems.map((item) => item.id))
const academyPageIds = new Set<AcademyPage>([...academyRailPageIds, 'wiki', 'questions', 'objectives'])

type ShellState = {
  mode: AppMode
  foundryPage: FoundryPage
  academyPage: AcademyPage
  academyScope: AcademyScope
}

const defaultShellState: ShellState = {
  mode: 'foundry',
  foundryPage: 'ops',
  academyPage: 'leaderboard',
  academyScope: emptyAcademyScope,
}

function readShellState(): ShellState {
  try {
    const raw = sessionStorage.getItem(SHELL_STORAGE_KEY)
    if (!raw) return defaultShellState
    const parsed = JSON.parse(raw) as Partial<ShellState>
    const mode = parsed.mode === 'academy' || parsed.mode === 'foundry' ? parsed.mode : 'foundry'
    const foundryPage =
      typeof parsed.foundryPage === 'string' && foundryPageIds.has(parsed.foundryPage as FoundryPage)
        ? (parsed.foundryPage as FoundryPage)
        : 'ops'
    const academyPage =
      typeof parsed.academyPage === 'string' && academyPageIds.has(parsed.academyPage as AcademyPage)
        ? (parsed.academyPage as AcademyPage)
        : 'leaderboard'
    const scope = parsed.academyScope
    const academyScope: AcademyScope =
      scope && typeof scope === 'object'
        ? {
            sourceId: typeof scope.sourceId === 'string' ? scope.sourceId : null,
            lessonId: typeof scope.lessonId === 'string' ? scope.lessonId : null,
            targetId: typeof scope.targetId === 'string' ? scope.targetId : null,
            projectId: typeof scope.projectId === 'string' ? scope.projectId : null,
            threadId: typeof scope.threadId === 'string' ? scope.threadId : null,
            wikiKind: scope.wikiKind === 'elo' ? 'elo' : null,
          }
        : emptyAcademyScope
    return { mode, foundryPage, academyPage, academyScope }
  } catch {
    return defaultShellState
  }
}

export function FoundryShell() {
  const [shell, setShell] = useState<ShellState>(readShellState)
  const { mode, foundryPage, academyPage, academyScope } = shell
  const { approvedUser, user } = useAuth()
  const { activeWorkspace } = useWorkspace()
  const { studentAccess } = useAtlas()
  const { phase } = usePhase()
  const isAdmin = isAdminAccess(approvedUser?.role)
  const platoonWorkspace = isPlatoonWorkspace(activeWorkspace?.name)
  const academyPhase = phase ?? 'I'
  const displayEmail =
    approvedUser?.name ?? approvedUser?.email ?? user?.email ?? 'Signed in'

  useEffect(() => {
    sessionStorage.setItem(SHELL_STORAGE_KEY, JSON.stringify(shell))
  }, [shell])

  const setMode = (next: AppMode | ((prev: AppMode) => AppMode)) => {
    setShell((shellState) => ({
      ...shellState,
      mode: typeof next === 'function' ? next(shellState.mode) : next,
    }))
  }
  const setFoundryPage = (nextPage: FoundryPage) => {
    setShell((shellState) => ({ ...shellState, foundryPage: nextPage }))
  }
  const setAcademyPage = (nextPage: AcademyPage) => {
    setShell((shellState) => ({ ...shellState, academyPage: nextPage }))
  }
  const setAcademyScope = (nextScope: AcademyScope) => {
    setShell((shellState) => ({ ...shellState, academyScope: nextScope }))
  }

  // URL-addressable screens: /app/reader/:sourceId?seg=N and
  // /app/elo/:lessonId?resource=ID (ELO citations from Discussions).
  // When either route is active it overrides the state-driven tabs.
  const location = useLocation()
  const navigate = useNavigate()
  const [searchParams] = useSearchParams()
  const readerMatch = matchPath('/app/reader/:sourceId', location.pathname)
  const routedSourceId = readerMatch?.params.sourceId ?? null
  const eloMatch = matchPath('/app/elo/:lessonId', location.pathname)
  const routedLessonId = eloMatch?.params.lessonId ?? null
  const routedResourceId = routedLessonId ? searchParams.get('resource') : null
  const readerRouted = Boolean(routedSourceId)
  const isRouted = readerRouted || Boolean(routedLessonId)
  const segParam = searchParams.get('seg')
  const parsedSeg = segParam != null && segParam !== '' ? Number.parseInt(segParam, 10) : NaN
  const seg = Number.isFinite(parsedSeg) ? parsedSeg : null

  const isAcademy = !isAdmin || isRouted || mode === 'academy'
  const academyMobile = useAcademyMobile()
  const academyCompact = isAcademy && academyMobile
  const activeAcademyPage: AcademyPage = readerRouted
    ? 'reader'
    : routedLessonId
      ? 'objectives'
      : academyPageForRole(academyPage, isAdmin, studentAccess, academyPhase, platoonWorkspace)
  const academyNavItems = academyRailForRole(isAdmin, studentAccess, academyPhase, platoonWorkspace)
  const navItems = isAcademy ? academyNavItems : railItems
  const activePage = isAcademy ? activeAcademyPage : foundryPage

  const toggleMode = () => {
    if (isRouted) {
      navigate('/app', { replace: true })
      setMode('foundry')
      return
    }
    setMode((m) => (m === 'foundry' ? 'academy' : 'foundry'))
  }

  const setPage = (id: string) => {
    if (isRouted) {
      navigate('/app', { replace: true })
      setMode('academy')
    }
    if (isAcademy) {
      setAcademyScope(emptyAcademyScope) // rail navigation clears any open-from-Library scope
      setAcademyPage(academyPageForRole(id as AcademyPage, isAdmin, studentAccess, academyPhase, platoonWorkspace))
    } else {
      setFoundryPage(id as FoundryPage)
    }
  }

  // Open a runner from the Library, carrying a source filter + focus target.
  const openAcademy = (page: AcademyPage, scope: AcademyScope) => {
    if (isRouted) navigate('/app', { replace: true })
    setMode('academy')
    const nextPage = academyPageForRole(page, isAdmin, studentAccess, academyPhase, platoonWorkspace)
    setAcademyScope(nextPage === page ? scope : emptyAcademyScope)
    setAcademyPage(nextPage)
  }

  const shellClass = [
    'as-console',
    isAcademy ? 'as-console--academy' : '',
    academyCompact ? 'as-console--academy-mobile' : '',
  ]
    .filter(Boolean)
    .join(' ')

  return (
    <div className={shellClass}>
      {!academyCompact && (
        <nav
          className="as-console__rail"
          aria-label={isAcademy ? 'Academy navigation' : 'Foundry navigation'}
        >
          {isAdmin ? (
            <button
              type="button"
              className={`as-console__rail-mark${isAcademy ? ' is-academy' : ''}`}
              onClick={toggleMode}
              title={isAcademy ? 'Switch to Foundry' : 'Switch to Academy'}
              aria-label={isAcademy ? 'Academy, switch to Foundry' : 'Foundry, switch to Academy'}
            >
              {isAcademy ? 'A' : 'F'}
            </button>
          ) : (
            <div className="as-console__rail-mark is-academy" aria-label="Academy">
              A
            </div>
          )}
          {navItems.map((item) => {
            const Icon = item.icon
            const railName = 'name' in item ? item.name : undefined
            return (
              <button
                key={item.id}
                className={`as-console__rail-btn${activePage === item.id ? ' is-active' : ''}`}
                onClick={() => setPage(item.id)}
                aria-current={activePage === item.id ? 'page' : undefined}
                aria-label={railName}
                title={railName}
              >
                <Icon className="as-console__rail-icon" size={railIconSize} strokeWidth={1.75} aria-hidden />
                {item.label}
              </button>
            )
          })}

          <div className="as-console__rail-foot">
            <button
              type="button"
              className="as-console__rail-btn as-console__rail-btn--account"
              onClick={() => void signOut()}
              title={`Sign out (${displayEmail})`}
            >
              <LogOut className="as-console__rail-icon" size={railIconSize} strokeWidth={1.75} aria-hidden />
              OUT
            </button>
          </div>
        </nav>
      )}

      <div className="as-console__main">
        {platoonWorkspace ? (
          <div className={`as-console__phasebar${isAcademy ? ' as-console__phasebar--light' : ''}`}>
            <PhaseSelect />
          </div>
        ) : null}
        {isAcademy ? (
          <AcademyContent
            page={activeAcademyPage}
            sourceId={routedSourceId}
            seg={seg}
            lessonId={routedLessonId}
            resourceId={routedResourceId}
            scope={academyScope}
            onOpen={openAcademy}
            compact={academyCompact}
          />
        ) : (
          <Suspense fallback={<Loader label="Loading" size="sm" />}>
            {foundryPage === 'ops' ? <FoundryOps onGoToSources={() => setFoundryPage('sources')} /> : null}
            {foundryPage === 'sources' ? <FoundrySources /> : null}
            {foundryPage === 'stages' ? <FoundryStages /> : null}
            {foundryPage === 'design' ? <FoundryDesign /> : null}
            {foundryPage === 'workspace' ? <FoundryWorkspaces /> : null}
            {foundryPage === 'settings' ? <FoundryStageSettings /> : null}
          </Suspense>
        )}
      </div>

      {academyCompact && (
        <AcademyDock
          items={academyNavItems}
          activePage={activeAcademyPage}
          onSelect={setPage}
          isAdmin={isAdmin}
          isAcademy={isAcademy}
          onToggleMode={toggleMode}
          onSignOut={() => void signOut()}
          displayEmail={displayEmail}
        />
      )}
    </div>
  )
}
