import { beforeEach, describe, expect, it, vi } from 'vitest'
import { readStoredPhase, storePhase, withPhase } from './phase'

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

  it('adds the phase to a catalog path', () => {
    expect(withPhase('/workspaces/ws/library', 'II')).toBe('/workspaces/ws/library?phase=II')
    expect(withPhase('/workspaces/ws/lessons?limit=1', 'I')).toBe('/workspaces/ws/lessons?limit=1&phase=I')
  })
})
