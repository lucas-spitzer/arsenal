import { describe, expect, it } from 'vitest'
import {
  FEEDBACK_RESPONSES,
  PREPAREDNESS,
  STUDY_HOURS,
  examStanding,
  pieWedges,
  platoonShare,
  rosterKey,
} from './phaseIExam'

describe('phase I exam review', () => {
  it('keeps the closed feedback totals', () => {
    const preparedness = PREPAREDNESS.reduce((sum, slice) => sum + slice.count, 0)
    const hours = STUDY_HOURS.reduce((sum, slice) => sum + slice.count, 0)
    expect(preparedness).toBe(FEEDBACK_RESPONSES)
    expect(hours).toBe(FEEDBACK_RESPONSES)
  })

  it('marks SSAP names and leaves the rest alone', () => {
    expect(examStanding('2ndLt Black')).toEqual({ band: 'below', score: 'Below 70%' })
    expect(examStanding('2ndLt Wakefield-Carl')).toEqual({ band: 'below', score: 'Below 70%' })
    expect(examStanding('1 Lt FAGHA JOEL')).toEqual({ band: 'below', score: 'Below 70%' })
    expect(examStanding('2ndLt Velasquez-Perez')).toEqual({ band: 'above', score: 'Between 70-75%' })
    expect(examStanding('2ndLT Moyer')).toEqual({ band: 'above', score: 'Between 70-75%' })
    expect(examStanding('2ndLt Spitzer')).toEqual({ band: 'none', score: null })
    expect(rosterKey('2ndLt Santos')).toBe('santos')
  })

  it('scales a section bar to the platoon of 50', () => {
    expect(platoonShare(50)).toBe(100)
    expect(platoonShare(32)).toBe(64)
    expect(platoonShare(39)).toBe(78)
  })

  it('closes the pie', () => {
    const wedges = pieWedges(PREPAREDNESS.map((slice) => slice.count))
    expect(wedges[0]?.start).toBeCloseTo(-Math.PI / 2)
    expect(wedges[wedges.length - 1]?.end).toBeCloseTo(-Math.PI / 2 + Math.PI * 2)
  })
})
