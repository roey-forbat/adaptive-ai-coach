import { useEffect, useState } from 'react'
import { HeartPulse } from 'lucide-react'
import { cancelInjury, injuryBack, loadInjury, saveInjury } from '../lib/api'
import { dayLabel } from '../lib/format'
import type { Injury } from '../lib/types'
import { Card, Field, INPUT, Kicker } from './ui'

function iso(d: Date): string {
  const p = (n: number) => String(n).padStart(2, '0')
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}`
}

function plusDays(days: number): string {
  const d = new Date()
  d.setDate(d.getDate() + days)
  return iso(d)
}

/**
 * Injury period (v3-7): "injured from A, back around B". Until B the app shows cross-training
 * or rest instead of runs; then two easier return weeks (about 50% and 70%, all easy).
 * Nothing is written to the calendar; the plan itself stays as it is.
 */
export default function InjuryCard({ onChanged }: { onChanged: () => void }) {
  const [state, setState] = useState<Injury | null>(null)
  const [open, setOpen] = useState(false)
  const [start, setStart] = useState(plusDays(0))
  const [end, setEnd] = useState(plusDays(7))
  const [note, setNote] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    void loadInjury().then((v) => {
      if (live) setState(v)
    })
    return () => {
      live = false
    }
  }, [])

  if (!state) return null
  const p = state.period

  const run = async (action: () => ReturnType<typeof saveInjury>) => {
    setBusy(true)
    setError(null)
    const r = await action()
    setBusy(false)
    if (!r.ok) return setError(r.reason)
    setState(r.value)
    setOpen(false)
    onChanged()
  }

  const edit = () => {
    if (p) {
      setStart(p.start)
      setEnd(p.end)
      setNote(p.note ?? '')
    }
    setOpen(true)
  }

  return (
    <Card>
      <div className="flex items-center gap-2">
        <HeartPulse aria-hidden className="size-5 text-caution" />
        <Kicker>Injury</Kicker>
      </div>
      {open ? (
        <div className="mt-3 space-y-3">
          <Field label="Injured since">
            <input type="date" value={start} onChange={(e) => setStart(e.target.value)} className={INPUT} />
          </Field>
          <Field label="Expected back" hint="The two easier return weeks start the day after.">
            <input type="date" value={end} min={start} onChange={(e) => setEnd(e.target.value)} className={INPUT} />
          </Field>
          <Field label="What hurts (optional)">
            <input
              type="text"
              maxLength={120}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="e.g. left shin"
              className={INPUT}
            />
          </Field>
          {error ? (
            <p role="alert" className="text-caution">
              {error}
            </p>
          ) : null}
          <button
            type="button"
            disabled={busy || !start || !end}
            onClick={() => void run(() => saveInjury(start, end, note))}
            className="h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise disabled:opacity-50"
          >
            {busy ? 'Saving…' : 'Save'}
          </button>
          <button
            type="button"
            onClick={() => {
              setOpen(false)
              setError(null)
            }}
            className="h-12 w-full rounded-[14px] font-semibold text-muted"
          >
            Cancel
          </button>
        </div>
      ) : p ? (
        <>
          <p className="mt-2 font-semibold">
            {dayLabel(p.start)} to {dayLabel(p.end)}
            {p.note ? ` · ${p.note}` : ''}
          </p>
          <p className="mt-1 text-muted">{p.summary}</p>
          <p className="mt-1 text-muted">
            See a physiotherapist for sharp pain, swelling, pain at rest or pain that changes how you walk.
          </p>
          {error ? (
            <p role="alert" className="mt-2 text-caution">
              {error}
            </p>
          ) : null}
          <div className="mt-3 grid grid-cols-2 gap-2">
            {p.can_end_today ? (
              <button
                type="button"
                disabled={busy}
                onClick={() => void run(injuryBack)}
                className="h-12 rounded-[14px] bg-raised font-semibold disabled:opacity-50"
              >
                I'm back today
              </button>
            ) : null}
            <button type="button" onClick={edit} className="h-12 rounded-[14px] bg-raised font-semibold">
              Change dates
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(cancelInjury)}
              className="h-12 rounded-[14px] font-semibold text-muted disabled:opacity-50"
            >
              Remove
            </button>
          </div>
        </>
      ) : (
        <>
          <p className="mt-2 text-muted">
            Injured? Set the dates: runs become cross-training or rest, then two easier weeks bring you back.
          </p>
          <button type="button" onClick={edit} className="mt-3 h-12 w-full rounded-[14px] bg-raised font-semibold">
            I'm injured
          </button>
        </>
      )}
    </Card>
  )
}
