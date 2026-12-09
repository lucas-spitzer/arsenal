import { describe, expect, it } from 'vitest'
import { isAdminAccess, isObserverAccess, isPlatoonWorkspace } from './access'

describe('access helpers', () => {
  it('recognizes admin and observer roles', () => {
    expect(isAdminAccess('admin')).toBe(true)
    expect(isAdminAccess('student')).toBe(false)
    expect(isObserverAccess('observer')).toBe(true)
    expect(isObserverAccess('admin')).toBe(false)
  })

  it('matches The Basic School workspace by name', () => {
    expect(isPlatoonWorkspace('The Basic School')).toBe(true)
    expect(isPlatoonWorkspace(' the basic school ')).toBe(true)
    expect(isPlatoonWorkspace('Personal notes')).toBe(false)
    expect(isPlatoonWorkspace(null)).toBe(false)
  })
})
