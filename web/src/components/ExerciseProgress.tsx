import { useState } from 'react'
import { dayLabel } from '../lib/format'
import type { ExerciseTrend } from '../lib/types'
import { LineChart } from './charts'
import { Card, Field, INPUT, Kicker, Points, Stat } from './ui'

const kg = (v: number) => `${Number(v.toFixed(1))} kg`

/** v3-8b: one gym exercise over time, from what Garmin has for each session. */
export default function ExerciseProgress({ items }: { items: ExerciseTrend[] }) {
  const [picked, setPicked] = useState('')
  const e = items.find((x) => x.name === picked) ?? items[0]
  if (!e) return null
  const last = e.points[e.points.length - 1]!
  const reps = last.reps != null ? `${last.sets} sets · ${last.reps} reps` : `${last.sets} timed sets`
  return (
    <>
      <Card>
        <Kicker>Strength by exercise</Kicker>
        <div className="mt-3">
          <Field label="Exercise">
            <select className={INPUT} value={e.name} onChange={(ev) => setPicked(ev.target.value)}>
              {items.map((x) => (
                <option key={x.name} value={x.name}>
                  {x.name} ({x.points.length})
                </option>
              ))}
            </select>
          </Field>
        </div>
        <p className="mt-4 text-muted">
          Last time: {dayLabel(last.date)} · {reps}
        </p>
        {e.weighted ? (
          <div className="mt-2 grid grid-cols-2 gap-2">
            <Stat value={last.weight_kg != null ? kg(last.weight_kg) : null} label="Top weight" />
            <Stat
              value={last.one_rm_kg != null ? `~${Math.round(last.one_rm_kg)} kg` : null}
              label="1RM estimate"
              sub={last.one_rm_kg != null ? 'on the low side' : 'needs one weight, up to 10 reps a set'}
            />
          </div>
        ) : null}
        {e.same_weight_sessions ? (
          <Points
            items={[
              {
                tone: 'note',
                text: `The same weight in the last ${e.same_weight_sessions} sessions. If you lifted something else, correct it in Garmin Connect within a week and the app will pick it up.`,
              },
            ]}
          />
        ) : null}
        {e.points.length < 2 ? <p className="mt-3 text-muted">One session in this range so far: no trend yet.</p> : null}
      </Card>
      {e.points.length > 1 ? (
        e.weighted ? (
          <LineChart
            title={e.name}
            subtitle="kg per session"
            dates={e.points.map((x) => x.date)}
            series={[
              { key: 'rm', label: '1RM estimate', color: 'var(--color-muted)', values: e.points.map((x) => x.one_rm_kg), kind: 'dots' },
              { key: 'top', label: 'Top weight', color: 'var(--color-strength)', values: e.points.map((x) => x.weight_kg) },
            ]}
            format={kg}
            axisFormat={(v) => `${v}`}
            minSpan={10}
            minStep={1}
            endLabel="top"
          />
        ) : e.points.some((x) => x.reps != null) ? (
          <LineChart
            title={e.name}
            subtitle="reps per session, all sets together"
            dates={e.points.map((x) => x.date)}
            series={[{ key: 'reps', label: 'Reps', color: 'var(--color-strength)', values: e.points.map((x) => x.reps) }]}
            format={(v) => `${Math.round(v)}`}
            minSpan={10}
            minStep={5}
            endLabel="reps"
          />
        ) : null
      ) : null}
      <p className="px-1 text-muted">
        From Garmin's summary of each session. An exercise with no reps counts as skipped, so add missing reps in Garmin.
      </p>
    </>
  )
}
