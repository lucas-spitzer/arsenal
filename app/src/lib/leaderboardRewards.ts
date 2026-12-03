export type RewardBandId = 'champion' | 'podium' | 'top-ten' | 'field'

export interface RewardBand {
  id: RewardBandId
  label: string
  maxRank: number
  reward: string | null
}

export const REWARD_BANDS: readonly RewardBand[] = [
  { id: 'champion', label: '1st', maxRank: 1, reward: 'Academic Champion Badge' },
  { id: 'podium', label: 'Top 3', maxRank: 3, reward: 'Official Alpha Co Decals' },
  { id: 'top-ten', label: 'Top 10', maxRank: 10, reward: 'Academic Weapon Badge' },
  { id: 'field', label: 'Standings', maxRank: Number.POSITIVE_INFINITY, reward: null },
]

export function rewardBandFor(rank: number): RewardBand {
  return REWARD_BANDS.find((band) => rank <= band.maxRank) ?? REWARD_BANDS[REWARD_BANDS.length - 1]
}

export type AwardId = 'academic_champion' | 'academic_weapon'

export const AWARD_LABELS: Record<AwardId, string> = {
  academic_champion: 'Academic Champion',
  academic_weapon: 'Academic Weapon',
}

export function awardsForRank(rank: number | null | undefined): AwardId[] {
  if (rank == null || rank < 1 || rank > 10) return []
  if (rank === 1) return ['academic_champion', 'academic_weapon']
  return ['academic_weapon']
}

export function groupByRewardBand<T extends { rank: number }>(
  entries: readonly T[],
): { band: RewardBand; entries: T[] }[] {
  return REWARD_BANDS.map((band) => ({
    band,
    entries: entries.filter((entry) => rewardBandFor(entry.rank).id === band.id),
  })).filter((group) => group.entries.length > 0)
}
