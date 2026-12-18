import { describe, expect, it } from 'vitest'
import { draftAsksForFigure } from './discussionFigures'

describe('draftAsksForFigure', () => {
  it('notices a diagram request and leaves an ordinary question', () => {
    expect(draftAsksForFigure('Draw a diagram of a patrol base')).toBe(true)
    expect(draftAsksForFigure('Make a study sheet of a patrol base')).toBe(true)
    expect(draftAsksForFigure('What is a patrol base?')).toBe(false)
  })
})
