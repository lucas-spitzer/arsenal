export type Phase = 'I' | 'II'

export const PHASE_STORAGE_KEY = 'arsenal.phase'

export function readStoredPhase(): Phase {
  try {
    return localStorage.getItem(PHASE_STORAGE_KEY) === 'I' ? 'I' : 'II'
  } catch {
    return 'II'
  }
}

export function storePhase(phase: Phase): void {
  try {
    localStorage.setItem(PHASE_STORAGE_KEY, phase)
  } catch {
    // A private window can refuse storage. The in-memory choice still applies.
  }
}

/** Observers land on Phase II at login so they see the current training block. */
export function phaseAfterLogin(role: string | null | undefined, stored = readStoredPhase()): Phase {
  if (role === 'observer') return 'II'
  return stored
}

/** Append the selected phase to an API path. Calendar calls omit it. */
export function withPhase(path: string, phase?: Phase | null): string {
  if (phase !== 'I' && phase !== 'II') return path
  const joiner = path.includes('?') ? '&' : '?'
  return `${path}${joiner}phase=${phase}`
}
