import { describe, expect, it } from 'vitest'
import { isAcademyCitation } from './academyPath'

describe('isAcademyCitation', () => {
  it('allows reader, class, and wiki paths', () => {
    expect(isAcademyCitation('/app/reader/book?seg=3')).toBe(true)
    expect(isAcademyCitation('/app/elo/lesson-1')).toBe(true)
    expect(isAcademyCitation('/app/wiki/friction')).toBe(true)
  })

  it('rejects external, protocol-relative, and backslash paths', () => {
    expect(isAcademyCitation('https://example.com')).toBe(false)
    expect(isAcademyCitation('//example.com')).toBe(false)
    expect(isAcademyCitation('/app/../secret')).toBe(false)
    expect(isAcademyCitation('/\\app/reader')).toBe(false)
    expect(isAcademyCitation('/app//reader')).toBe(false)
  })
})