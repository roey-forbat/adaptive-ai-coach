import type { DayKey, DayMark, TrainingDays } from '../lib/types'

const ROWS: { key: DayKey; label: string }[] = [
  { key: 'sun', label: 'Sunday' },
  { key: 'mon', label: 'Monday' },
  { key: 'tue', label: 'Tuesday' },
  { key: 'wed', label: 'Wednesday' },
  { key: 'thu', label: 'Thursday' },
]
const MARKS: { mark: DayMark; label: string }[] = [
  { mark: 'run', label: 'Run' },
  { mark: 'gym', label: 'Gym' },
  { mark: 'off', label: 'Off' },
]

export const runCount = (days: TrainingDays) => Object.values(days).filter((m) => m === 'run').length

/**
 * Sunday to Thursday, each Run / Gym / Off; Friday and Saturday stay the long run and a rest
 * day. The coach places the sessions on these days (src/coach/engine/week_layout.py).
 */
export default function DayPicker({ days, onChange }: { days: TrainingDays; onChange: (d: TrainingDays) => void }) {
  const runs = runCount(days)
  return (
    <fieldset>
      <legend className="sr-only">Your training days</legend>
      <ul className="space-y-2">
        {ROWS.map((r) => (
          <li key={r.key} className="flex items-center gap-2">
            <span className="w-24 shrink-0 font-semibold" id={`day-${r.key}`}>
              {r.label}
            </span>
            <div role="group" aria-labelledby={`day-${r.key}`} className="grid flex-1 grid-cols-3 gap-1.5">
              {MARKS.map((m) => {
                const on = days[r.key] === m.mark
                return (
                  <button
                    key={m.mark}
                    type="button"
                    aria-pressed={on}
                    onClick={() => onChange({ ...days, [r.key]: m.mark })}
                    className={`h-12 rounded-[14px] font-semibold ${on ? 'bg-sunrise text-on-sunrise' : 'bg-raised text-muted'}`}
                  >
                    {m.label}
                  </button>
                )
              })}
            </div>
          </li>
        ))}
        <li className="flex items-center gap-2 text-muted">
          <span className="w-24 shrink-0 font-semibold">Fri / Sat</span>
          <span>Long run on one, rest on the other</span>
        </li>
      </ul>
      <p role="status" className={`mt-3 ${runs === 2 ? 'text-muted' : 'text-caution'}`}>
        Choose 2 run days ({runs} chosen).
      </p>
    </fieldset>
  )
}
