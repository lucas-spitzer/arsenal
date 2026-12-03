import { createContext, useContext, useMemo, useState, type ReactNode } from 'react'
import { readStoredPhase, storePhase, type Phase } from './phase'

interface PhaseContextValue {
  phase: Phase
  setPhase: (phase: Phase) => void
}

const PhaseContext = createContext<PhaseContextValue | undefined>(undefined)

export function PhaseProvider({ children }: { children: ReactNode }) {
  const [phase, setPhaseState] = useState<Phase>(readStoredPhase)

  const value = useMemo<PhaseContextValue>(
    () => ({
      phase,
      setPhase: (next) => {
        storePhase(next)
        setPhaseState(next)
      },
    }),
    [phase],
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
