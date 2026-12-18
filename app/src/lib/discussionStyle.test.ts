import { describe, expect, it } from 'vitest'
import { visibleDiscussionSubmode } from './discussionStyle'

describe('visibleDiscussionSubmode', () => {
  it('keeps The Basic School on TBS', () => {
    expect(
      visibleDiscussionSubmode({
        platoonWorkspace: true,
        canChooseStyle: false,
        stored: 'socratic',
      }),
    ).toBe('tbs')
  })

  it('defaults every other workspace to Socratic', () => {
    expect(
      visibleDiscussionSubmode({
        platoonWorkspace: false,
        canChooseStyle: true,
        stored: undefined,
      }),
    ).toBe('socratic')
    expect(
      visibleDiscussionSubmode({
        platoonWorkspace: false,
        canChooseStyle: true,
        stored: 'tbs',
      }),
    ).toBe('socratic')
    expect(
      visibleDiscussionSubmode({
        platoonWorkspace: false,
        canChooseStyle: false,
        stored: 'euclidean',
      }),
    ).toBe('socratic')
  })

  it('keeps Euclidean when Academics already selected it', () => {
    expect(
      visibleDiscussionSubmode({
        platoonWorkspace: false,
        canChooseStyle: true,
        stored: 'euclidean',
      }),
    ).toBe('euclidean')
  })
})
