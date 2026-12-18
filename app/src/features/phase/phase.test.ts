import { beforeEach, describe, expect, it, vi } from 'vitest'
import { phaseAfterLogin, readStoredPhase, storePhase, withPhase } from './phase'

const memory = new Map<string, string>()

describe('phase choice', () => {
  beforeEach(() => {
    memory.clear()
    vi.stubGlobal('localStorage', {
      getItem: (key: string) => memory.get(key) ?? null,
      setItem: (key: string, value: string) => {
        memory.set(key, value)
      },
      clear: () => memory.clear(),
    })
  })

  it('defaults to Phase II', () => {
    expect(readStoredPhase()).toBe('II')
  })

  it('keeps a stored Phase I choice', () => {
    storePhase('I')
    expect(readStoredPhase()).toBe('I')
  })

  it('orients observers to Phase II even when Phase I was stored', () => {
    storePhase('I')
    expect(phaseAfterLogin('observer')).toBe('II')
    expect(phaseAfterLogin('student')).toBe('I')
    expect(phaseAfterLogin('admin')).toBe('I')
  })

  it('adds the phase to a catalog path', () => {
    expect(withPhase('/workspaces/ws/library', 'II')).toBe('/workspaces/ws/library?phase=II')
    expect(withPhase('/workspaces/ws/lessons?limit=1', 'I')).toBe('/workspaces/ws/lessons?limit=1&phase=I')
  })

  it('leaves the path alone when the catalog is not split by phase', () => {
    expect(withPhase('/workspaces/ws/library', null)).toBe('/workspaces/ws/library')
  })
})
