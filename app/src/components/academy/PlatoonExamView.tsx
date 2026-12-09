import type { LeaderboardEntry } from '../../lib/atlasApi'
import { Loader } from '../shared/Loader'
import {
  NOTE_POINTS,
  PREPAREDNESS,
  PREPARED_FOR,
  RESOURCE_POINTS,
  STRUGGLED,
  STUDY_HOURS,
  examStanding,
  pieWedges,
  platoonShare,
  wedgePath,
  type CountSlice,
} from './phaseIExam'

const PIE_SIZE = 180
const PIE_CENTER = 90
const PIE_RADIUS = 78

function PieChart({ slices, label }: { slices: CountSlice[]; label: string }) {
  const wedges = pieWedges(slices.map((slice) => slice.count))
  const total = slices.reduce((sum, slice) => sum + slice.count, 0)

  return (
    <figure className="pex__pie">
      <svg viewBox={`0 0 ${PIE_SIZE} ${PIE_SIZE}`} role="img" aria-label={label}>
        {slices.map((slice, index) => {
          const wedge = wedges[index]
          if (!wedge || slice.count <= 0) return null
          return (
            <path
              key={slice.label}
              d={wedgePath(PIE_CENTER, PIE_CENTER, PIE_RADIUS, wedge.start, wedge.end)}
              fill={slice.color}
              stroke="rgba(0, 30, 46, 0.28)"
              strokeWidth="1"
            >
              <title>{`${slice.label}: ${slice.count}`}</title>
            </path>
          )
        })}
      </svg>
      <figcaption>
        <ul className="pex__legend">
          {slices.map((slice) => (
            <li key={slice.label}>
              <span className="pex__swatch" style={{ background: slice.color }} />
              <span>{slice.label}</span>
              <strong>
                {slice.count}
                <small> ({total === 0 ? 0 : Math.round((slice.count / total) * 100)}%)</small>
              </strong>
            </li>
          ))}
        </ul>
      </figcaption>
    </figure>
  )
}

function CountBars({
  rows,
  tone,
}: {
  rows: { label: string; count: number }[]
  tone: 'struggle' | 'ready'
}) {
  return (
    <ul className="pex__bars">
      {rows.map((row) => (
        <li key={row.label}>
          <span className="pex__bar-label">{row.label}</span>
          <span className="pex__bar-count">{row.count}</span>
          <span className="pex__bar-track">
            <span
              className={`pex__bar-fill pex__bar-fill--${tone}`}
              style={{ width: `${platoonShare(row.count)}%` }}
            />
          </span>
        </li>
      ))}
    </ul>
  )
}

function Points({ title, points }: { title: string; points: string[] }) {
  return (
    <section className="pex__points">
      <h2 className="anl__label">{title}</h2>
      <ol>
        {points.map((point) => (
          <li key={point}>{point}</li>
        ))}
      </ol>
    </section>
  )
}

export function PlatoonExamView({
  entries,
  standings,
}: {
  entries: LeaderboardEntry[]
  standings: 'loading' | 'ready' | 'error'
}) {
  let board
  if (standings === 'error') {
    board = <p className="anl__note">Atlas Points standings are unavailable.</p>
  } else if (standings !== 'ready') {
    board = <Loader label="Loading standings" size="sm" />
  } else if (entries.length === 0) {
    board = <p className="anl__note">No standings yet.</p>
  } else {
    board = (
      <table className="pex__table">
        <thead>
          <tr>
            <th>Rank</th>
            <th>Name</th>
            <th>AP</th>
            <th>Exam I</th>
          </tr>
        </thead>
        <tbody>
          {entries.map((entry) => {
            const standing = examStanding(entry.name)
            return (
              <tr key={entry.user_id} className={standing.band === 'none' ? undefined : `pex__row pex__row--${standing.band}`}>
                <td>{entry.rank}</td>
                <td>{entry.name}</td>
                <td>{entry.lifetime_ap}</td>
                <td>
                  {standing.score ? (
                    <span className={`pex__exam-chip pex__exam-chip--${standing.band}`}>{standing.score}</span>
                  ) : (
                    '—'
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
    )
  }

  return (
    <div className="pex">
      <div className="pex__pair">
        <section>
          <h2 className="anl__label">Preparedness</h2>
          <p className="anl__note">How prepared people felt walking into Written Exam I.</p>
          <PieChart slices={PREPAREDNESS} label="Preparedness for the Phase I exam" />
        </section>
        <section>
          <h2 className="anl__label">Time spent studying</h2>
          <p className="anl__note">Study hours reported for Exam I.</p>
          <PieChart slices={STUDY_HOURS} label="Hours spent studying for Exam I" />
        </section>
      </div>

      <div className="pex__pair">
        <section>
          <h2 className="anl__label">Struggled with most</h2>
          <p className="anl__note">A full bar is all 50 Marines. One person can mark several sections.</p>
          <CountBars rows={STRUGGLED} tone="struggle" />
        </section>
        <section>
          <h2 className="anl__label">Felt most prepared for</h2>
          <p className="anl__note">Same scale and rules apply. A full bar is all 50 Marines.</p>
          <CountBars rows={PREPARED_FOR} tone="ready" />
        </section>
      </div>

      <div className="pex__pair">
        <Points title="Resources for the next exam" points={RESOURCE_POINTS} />
        <Points title="Notes on Arsenal" points={NOTE_POINTS} />
      </div>

      <section className="pex__board">
        <h2 className="anl__label">Atlas Points</h2>
        <p className="anl__note">
          Plain rows need no extra help. A filled chip scored below 70% on Exam I. An outline chip scored between 70-75% and is still in SSAP.
        </p>
        {board}
      </section>
    </div>
  )
}
