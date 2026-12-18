import { usePhase } from '../../features/phase/phaseContext'
import type { Phase } from '../../features/phase/phase'

const OPTIONS: { value: Phase; label: string }[] = [
  { value: 'I', label: 'Phase I' },
  { value: 'II', label: 'Phase II' },
]

export function PhaseSelect() {
  const { phase, setPhase } = usePhase()

  return (
    <label className="lib__select phase-select">
      <span className="lib__select-label">Phase</span>
      <select
        aria-label="Phase"
        value={phase ?? 'II'}
        onChange={(event) => {
          const next = event.target.value
          if (next === 'I' || next === 'II') setPhase(next)
        }}
      >
        {OPTIONS.map((option) => (
          <option key={option.value} value={option.value}>
            {option.label}
          </option>
        ))}
      </select>
    </label>
  )
}
