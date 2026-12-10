import { useEffect, useState } from 'react'
import { AlertTriangle, CalendarDays } from 'lucide-react'
import { applyDays, getDays, previewDays } from '../lib/api'
import { dayLabel } from '../lib/format'
import type { DaysPreview, DaysView, PlanUpdateApplied, TrainingDays } from '../lib/types'
import DayPicker, { runCount } from './DayPicker'
import { AppliedCard } from './PlanUpdates'
import { Card, Field, INPUT, Kicker } from './ui'

const KIND_TONE = {
  quality: 'text-sunrise',
  easy: 'text-ink',
  long: 'text-ink',
  strength: 'text-ink',
  rest: 'text-muted',
} as const

const SUMMARY: Record<keyof TrainingDays, string> = { sun: 'Sun', mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu' }

/**
 * "Change my days" (v3-3b step 1), for a plan the coach made: choose run / gym / off days
 * and the first week, see where the coach puts each session, then "Use these days" (a new
 * plan version, Undo for 7 days). The calendar card that follows adds the new events and
 * lists the old ones; it deletes nothing.
 */
export default function ChangeDays({ onChanged }: { onChanged: () => void }) {
  const [view, setView] = useState<DaysView | null>(null)
  const [open, setOpen] = useState(false)
  const [days, setDays] = useState<TrainingDays | null>(null)
  const [fromWeek, setFromWeek] = useState<number | null>(null)
  const [preview, setPreview] = useState<DaysPreview | null>(null)
  const [applied, setApplied] = useState<PlanUpdateApplied | null>(null)
  const [busy, setBusy] = useState<'preview' | 'apply' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    void getDays().then((v) => {
      if (!live || !v) return
      setView(v)
      setDays(v.days)
      setFromWeek(v.start_weeks[0]?.week ?? null)
    })
    return () => {
      live = false
    }
  }, [applied])

  if (applied) {
    return (
      <AppliedCard
        applied={applied}
        leftovers
        onUndone={() => {
          setApplied(null)
          setNote('Your previous days are back.')
          onChanged()
        }}
        onDone={(n) => {
          setApplied(null)
          setNote(n)
        }}
      />
    )
  }
  if (!view?.can_change || !days || fromWeek === null) return null

  const runPreview = async () => {
    setBusy('preview')
    setError(null)
    const r = await previewDays(days, fromWeek)
    setBusy(null)
    if (r.ok) setPreview(r.value)
    else setError(r.reason)
  }

  const use = async () => {
    if (!preview) return
    setBusy('apply')
    setError(null)
    const r = await applyDays(preview.id)
    setBusy(null)
    if (!r.ok) return setError(r.reason)
    setPreview(null)
    setOpen(false)
    setApplied(r.value)
    onChanged()
  }

  const current = (Object.keys(SUMMARY) as (keyof TrainingDays)[])
    .map((k) => `${SUMMARY[k]} ${view.days[k]}`)
    .join(' · ')

  return (
    <Card>
      <div className="flex items-center gap-2">
        <CalendarDays aria-hidden className="size-5 text-sunrise" />
        <Kicker>Your training days</Kicker>
      </div>
      {note ? (
        <p role="status" className="mt-2">
          {note}
        </p>
      ) : null}
      {!open ? (
        <>
          <p className="mt-2 text-muted">{current} · Fri/Sat long run</p>
          <button
            type="button"
            onClick={() => {
              setOpen(true)
              setNote(null)
            }}
            className="mt-3 h-12 w-full rounded-[14px] bg-raised font-semibold"
          >
            Change my days
          </button>
        </>
      ) : preview ? (
        <PreviewDays
          preview={preview}
          busy={busy === 'apply'}
          error={error}
          onUse={use}
          onBack={() => {
            setPreview(null)
            setError(null)
          }}
        />
      ) : (
        <div className="mt-3">
          <DayPicker days={days} onChange={setDays} />
          <div className="mt-4">
            <Field label="From">
              <select value={fromWeek} onChange={(e) => setFromWeek(Number(e.target.value))} className={INPUT}>
                {view.start_weeks.map((w) => (
                  <option key={w.week} value={w.week}>
                    Week {w.week} · {dayLabel(w.start)}
                  </option>
                ))}
              </select>
            </Field>
          </div>
          {error ? (
            <p role="alert" className="mt-3 text-caution">
              {error}
            </p>
          ) : null}
          <button
            type="button"
            onClick={runPreview}
            disabled={busy !== null || runCount(days) !== 2}
            className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise disabled:opacity-50"
          >
            {busy === 'preview' ? 'Placing your sessions…' : 'Preview'}
          </button>
          <button
            type="button"
            onClick={() => {
              setOpen(false)
              setError(null)
              setDays(view.days)
            }}
            className="mt-2 h-12 w-full rounded-[14px] font-semibold text-muted"
          >
            Cancel
          </button>
        </div>
      )}
    </Card>
  )
}

function PreviewDays({
  preview,
  busy,
  error,
  onUse,
  onBack,
}: {
  preview: DaysPreview
  busy: boolean
  error: string | null
  onUse: () => void
  onBack: () => void
}) {
  const n = preview.weeks.length
  return (
    <div className="mt-3">
      <p className="font-semibold">From {dayLabel(preview.from.start)}</p>
      <ul className="mt-2 space-y-1">
        {preview.strip.map((d) => (
          <li key={d.day} className="rounded-[14px] bg-raised px-3 py-2">
            <p>
              <span className="label mr-2 inline-block w-9 text-muted">{d.day}</span>
              <span className={`font-semibold ${KIND_TONE[d.kind]}`}>{d.title}</span>
            </p>
            <p className="ml-11 text-muted">{d.reason}</p>
          </li>
        ))}
      </ul>
      {preview.warnings.map((w, i) => (
        <p key={i} className="mt-3 flex gap-2 text-caution">
          <AlertTriangle aria-hidden className="mt-0.5 size-5 shrink-0" />
          {w}
        </p>
      ))}
      {preview.notes.map((w, i) => (
        <p key={i} className="mt-2 text-muted">
          {w}
        </p>
      ))}
      <p className="mt-3 text-muted">
        {n} week{n === 1 ? '' : 's'} change, from week {preview.from.week}. Earlier weeks stay as they are. You can undo
        this for 7 days.
      </p>
      {error ? (
        <p role="alert" className="mt-3 text-caution">
          {error}
        </p>
      ) : null}
      <button
        type="button"
        onClick={onUse}
        disabled={busy}
        className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise disabled:opacity-60"
      >
        {busy ? 'Saving…' : 'Use these days'}
      </button>
      <button type="button" onClick={onBack} className="mt-2 h-12 w-full rounded-[14px] font-semibold text-muted">
        Change the days
      </button>
    </div>
  )
}
