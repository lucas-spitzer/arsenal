import { createContext, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { isPlatoonWorkspace } from '../auth/access'
import { useAuth } from '../auth/authContext'
import { useWorkspace } from '../workspace/workspaceContext'
import { phaseAfterLogin, storePhase, type Phase } from './phase'

interface PhaseContextValue {
  /** Null outside The Basic School. Those workspaces use the whole catalog. */
  phase: Phase | null
  setPhase: (phase: Phase) => void
}

const PhaseContext = createContext<PhaseContextValue | undefined>(undefined)

export function PhaseProvider({ children }: { children: ReactNode }) {
  const { approvedUser } = useAuth()
  const { activeWorkspace } = useWorkspace()
  const platoonWorkspace = isPlatoonWorkspace(activeWorkspace?.name)
  const [phase, setPhaseState] = useState<Phase>(() => {
    const next = phaseAfterLogin(approvedUser?.role)
    if (next === 'II' && approvedUser?.role === 'observer') storePhase('II')
    return next
  })
  const orientedRoleRef = useRef<string | null>(null)

  useEffect(() => {
    const role = approvedUser?.role ?? null
    if (role !== 'observer') {
      orientedRoleRef.current = role
      return
    }
    if (orientedRoleRef.current === 'observer') return
    orientedRoleRef.current = 'observer'
    storePhase('II')
    setPhaseState('II')
  }, [approvedUser?.role])

  const value = useMemo<PhaseContextValue>(
    () => ({
      phase: platoonWorkspace ? phase : null,
      setPhase: (next) => {
        storePhase(next)
        setPhaseState(next)
      },
    }),
    [phase, platoonWorkspace],
  )

  return <PhaseContext.Provider value={value}>{children}</PhaseContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function usePhase(): PhaseContextValue {
  const context = useContext(PhaseContext)
  if (!context) {
    throw new Error('usePhase must be used within PhaseProvider.')
  }
  return context
}
