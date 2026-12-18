import type { DiscussionSubmode } from './assistantApi'

/** Style the discussion room shows and sends.

The Basic School stays on TBS. Every other workspace starts on Socratic.
Academics can switch one of those threads to Euclidean. A thread still
stored as TBS is shown as Socratic.
*/
export function visibleDiscussionSubmode(input: {
  platoonWorkspace: boolean
  canChooseStyle: boolean
  stored: DiscussionSubmode | null | undefined
}): DiscussionSubmode {
  if (input.platoonWorkspace) return 'tbs'
  if (input.canChooseStyle && input.stored === 'euclidean') return 'euclidean'
  return 'socratic'
}
