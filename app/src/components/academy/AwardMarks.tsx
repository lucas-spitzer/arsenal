import championShield from '../../assets/awards/academic-champion.png'
import weaponShield from '../../assets/awards/academic-weapon.png'
import { AWARD_LABELS, type AwardId } from '../../lib/leaderboardRewards'

const AWARD_SRC: Record<AwardId, string> = {
  academic_champion: championShield,
  academic_weapon: weaponShield,
}

export function AwardMarks({ awards, size }: { awards: readonly AwardId[]; size: number }) {
  if (awards.length === 0) return null
  return (
    <span className="id-plate__awards">
      {awards.map((award) => (
        <img
          key={award}
          className="id-plate__award"
          src={AWARD_SRC[award]}
          alt={AWARD_LABELS[award]}
          width={size}
          height={size}
          style={{ height: size }}
        />
      ))}
    </span>
  )
}
