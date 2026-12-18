import { useEffect, useId, useRef, useState } from 'react'
import { signOut } from '../../features/auth/authService'
import { useAuth } from '../../features/auth/authContext'
import { useAtlas } from '../../features/atlas/atlasContext'
import { isPlatoonWorkspace } from '../../features/auth/access'
import { useWorkspace } from '../../features/workspace/workspaceContext'
import { AWARD_LABELS, awardsForRank } from '../../lib/leaderboardRewards'
import { AwardMarks } from './AwardMarks'
import { RankMark } from './RankMark'

export function StudentIdentity() {
  const { approvedUser, user } = useAuth()
  const { activeWorkspace } = useWorkspace()
  const { me } = useAtlas()
  const [open, setOpen] = useState(false)
  const panelId = useId()
  const rootRef = useRef<HTMLDivElement>(null)

  const name = approvedUser?.name ?? approvedUser?.email ?? user?.email ?? 'Student'
  const rank = approvedUser?.rank ?? null
  const ap = me?.lifetime_ap ?? 0
  const awards = isPlatoonWorkspace(activeWorkspace?.name) ? awardsForRank(me?.phase_i_rank) : []

  useEffect(() => {
    if (!open) return
    const onPointer = (event: MouseEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false)
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape') setOpen(false)
    }
    window.addEventListener('mousedown', onPointer)
    window.addEventListener('keydown', onKey)
    return () => {
      window.removeEventListener('mousedown', onPointer)
      window.removeEventListener('keydown', onKey)
    }
  }, [open])

  return (
    <div className="id-plate" ref={rootRef}>
      <button
        type="button"
        className="id-plate__btn"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        <AwardMarks awards={awards} size={36} />
        <RankMark rank={rank} />
        <span className="id-plate__who">
          <strong>{name}</strong>
        </span>
        <span className="id-plate__ap" aria-label={`${ap} Atlas Points`}>
          <em>{ap}</em>
          AP
        </span>
      </button>
      {open ? (
        <div className="id-plate__sheet" id={panelId} role="dialog" aria-label="Account">
          <div className="id-plate__sheet-head">
            <AwardMarks awards={awards} size={40} />
            <RankMark rank={rank} size={40} />
            <div>
              <strong>{name}</strong>
              <p>Atlas Points</p>
            </div>
          </div>
          <dl className="id-plate__stats">
            <div>
              <dt>Lifetime AP</dt>
              <dd>{ap}</dd>
            </div>
            <div>
              <dt>Mastered</dt>
              <dd>{me?.concepts_mastered ?? 0}</dd>
            </div>
          </dl>
          {awards.length > 0 ? (
            <ul className="id-plate__marks">
              {awards.map((award) => (
                <li key={award}>{AWARD_LABELS[award]}</li>
              ))}
            </ul>
          ) : null}
          <button type="button" className="id-plate__signout" onClick={() => void signOut()}>
            Sign out
          </button>
        </div>
      ) : null}
    </div>
  )
}
