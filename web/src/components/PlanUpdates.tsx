import { useEffect, useState } from 'react'
import { CheckCircle2, ChevronDown, Route, Undo2 } from 'lucide-react'
import {
  applyCalendar,
  applyPlanUpdate,
  dismissPlanUpdate,
  loadPlanUpdates,
  previewCalendar,
  undoPlanUpdate,
} from '../lib/api'
import { dayLabel, km } from '../lib/format'
import type {
  CalendarPreview,
  PlanUpdate,
  PlanUpdateApplied,
  PlanUpdates as Loaded,
  PlanWeekChange,
} from '../lib/types'
import { Card } from './ui'
import PreviewList from './PreviewList'

/**
 * "Coach suggests a plan update" (v3-2d): the re-plan rules (src/coach/engine/replan.py)
 * propose a new version of the plan. Nothing changes until the athlete presses Apply;
 * Dismiss hides it for good; Undo (for a few days, `withUndo`) goes back to the plan before.
 * After applying, the changed weeks go to the calendar through the usual preview -> write.
 */
export default function PlanUpdates({
  stamp,
  withUndo = false,
  onChanged,
}: {
  stamp: unknown
  withUndo?: boolean
  onChanged: () => void
}) {
  const [data, setData] = useState<Loaded>({ updates: [], undo: null })
  const [applied, setApplied] = useState<PlanUpdateApplied | null>(null)
  const [note, setNote] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    void loadPlanUpdates().then((d) => live && setData(d))
    return () => {
      live = false
    }
  }, [stamp])

  const drop = (id: number) => setData((d) => ({ ...d, updates: d.updates.filter((u) => u.id !== id) }))

  return (
    <>
      {note ? (
        <p role="status" className="flex gap-2 px-1">
          <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
          {note}
        </p>
      ) : null}
      {applied ? (
        <AppliedCard
          applied={applied}
          onUndone={() => {
            setApplied(null)
            setNote('Back to your previous plan.')
            onChanged()
          }}
          onDone={(text) => {
            setApplied(null)
            setNote(text)
          }}
        />
      ) : withUndo && data.undo && !data.updates.length ? (
        <UndoRow
          version={data.undo.version}
          when={data.undo.created_utc}
          made={data.undo.source === 'generated'}
          onUndone={() => {
            setData((d) => ({ ...d, undo: null }))
            setNote('Back to your previous plan.')
            onChanged()
          }}
        />
      ) : null}
      {data.updates.map((u) => (
        <UpdateCard
          key={u.id}
          u={u}
          onDismissed={() => drop(u.id)}
          onApplied={(result) => {
            drop(u.id)
            setNote(null)
            setApplied(result)
            onChanged()
          }}
        />
      ))}
    </>
  )
}

function headline(u: PlanUpdate): string {
  if (u.advice_only) return 'Ease back in before building again'
  if (u.rules.length > 1) return 'Update the plan: new paces and volume'
  return u.rules[0] === 'new_fitness' ? 'New paces from your latest run' : 'Rebuild the plan from what you ran'
}

function weekKm(c: PlanWeekChange): string {
  const before = km(c.before_km)
  const after = km(c.after_km)
  return before && after && before !== after ? `${before.replace(' km', '')} → ${after}` : (after ?? '')
}

function UpdateCard({
  u,
  onDismissed,
  onApplied,
}: {
  u: PlanUpdate
  onDismissed: () => void
  onApplied: (r: PlanUpdateApplied) => void
}) {
  const [busy, setBusy] = useState<'apply' | 'dismiss' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const apply = async () => {
    setBusy('apply')
    setError(null)
    const r = await applyPlanUpdate(u.id)
    setBusy(null)
    if (r.ok) onApplied(r.value)
    else setError(r.reason)
  }

  const dismiss = async () => {
    setBusy('dismiss')
    setError(null)
    const r = await dismissPlanUpdate(u.id)
    setBusy(null)
    if (r.ok) onDismissed()
    else setError(r.reason)
  }

  return (
    <Card>
      <div className="flex items-center gap-2">
        <Route aria-hidden className="size-5 text-sunrise" />
        <p className="text-soft">Coach suggests a plan update</p>
      </div>
      <h2 className="mt-1 text-[1.375rem] leading-tight font-semibold">{headline(u)}</h2>
      <ul className="mt-1 space-y-1 text-muted">
        {u.reasons.map((r, i) => (
          <li key={i}>{r}</li>
        ))}
      </ul>

      {u.pace_changes.length ? (
        <div className="mt-3 rounded-[14px] bg-raised px-3 py-2.5">
          <p className="label text-muted">New paces</p>
          <dl className="mt-1 space-y-0.5">
            {u.pace_changes.map((z) => (
              <div key={z.zone} className="flex flex-wrap gap-x-2">
                <dt className="w-24 shrink-0 text-muted">{z.zone.split(' (')[0]}</dt>
                <dd className="num">
                  <span className="text-muted line-through decoration-muted/60">{z.before}</span> → {z.after}
                </dd>
              </div>
            ))}
          </dl>
        </div>
      ) : null}

      {u.changes.length ? (
        <details className="group/weeks mt-3">
          <summary className="flex min-h-12 cursor-pointer list-none items-center justify-between font-semibold">
            {u.changes.length} week{u.changes.length === 1 ? '' : 's'} change, from week {u.from_week}
            <ChevronDown aria-hidden className="size-5 shrink-0 text-muted transition group-open/weeks:rotate-180" />
          </summary>
          <ul className="mt-1 space-y-1">
            {u.changes.map((c) => (
              <li key={c.week}>
                <details className="group rounded-[14px] bg-raised px-3 py-2">
                  <summary className="flex min-h-12 cursor-pointer list-none items-center gap-2">
                    <span className="label w-16 shrink-0">Week {c.week}</span>
                    <span className="min-w-0 flex-1">
                      <span className="text-muted">{dayLabel(c.start)}: </span>
                      <span className="num">{weekKm(c)}</span>
                    </span>
                    <ChevronDown aria-hidden className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
                  </summary>
                  <p className="mt-1 text-muted">{c.phase}</p>
                  <ul className="mt-1 space-y-1.5">
                    {c.sessions.map((s) => (
                      <li key={s.label}>
                        <span className="label mr-2 text-muted">{s.label}</span>
                        {s.after}
                        <span className="block text-muted line-through decoration-muted/60">{s.before}</span>
                      </li>
                    ))}
                  </ul>
                </details>
              </li>
            ))}
          </ul>
        </details>
      ) : null}

      {u.goal ? <p className="mt-3 text-muted">Goal check: {u.goal.text}</p> : null}
      {u.warnings.map((w, i) => (
        <p key={i} className="mt-1 text-muted">
          {w}
        </p>
      ))}

      {error ? (
        <p role="alert" className="mt-3 text-caution">
          {error}
        </p>
      ) : null}

      {u.advice_only ? (
        <button
          type="button"
          onClick={dismiss}
          disabled={busy !== null}
          className="mt-4 h-12 w-full rounded-[14px] bg-raised font-semibold disabled:text-muted"
        >
          {busy === 'dismiss' ? 'Hiding…' : 'Got it'}
        </button>
      ) : (
        <div className="mt-4 grid grid-cols-[1fr_auto] gap-2">
          <button
            type="button"
            onClick={apply}
            disabled={busy !== null}
            className="h-12 rounded-[14px] bg-sunrise font-semibold text-on-sunrise disabled:opacity-60"
          >
            {busy === 'apply' ? 'Updating…' : 'Update my plan'}
          </button>
          <button
            type="button"
            onClick={dismiss}
            disabled={busy !== null}
            className="h-12 rounded-[14px] px-4 font-semibold text-muted"
          >
            {busy === 'dismiss' ? 'Hiding…' : 'Dismiss'}
          </button>
        </div>
      )}
      <p className="mt-2 text-muted">Past weeks, this week, the race and your goal stay as they are.</p>
    </Card>
  )
}

export function AppliedCard({
  applied,
  leftovers = false,
  onUndone,
  onDone,
}: {
  applied: PlanUpdateApplied
  leftovers?: boolean // after "Use these days": list the events no session uses any more
  onUndone: () => void
  onDone: (note: string) => void
}) {
  const [preview, setPreview] = useState<CalendarPreview | null>(null)
  const [busy, setBusy] = useState<'preview' | 'write' | 'undo' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const span = applied.calendar

  const runPreview = async () => {
    if (!span) return
    setBusy('preview')
    setError(null)
    const r = await previewCalendar({ start: span.start, end: span.end, time: '06:00', minutes: 60, leftovers })
    setBusy(null)
    if (r.ok) setPreview(r.value)
    else setError(r.reason)
  }

  const write = async () => {
    if (!preview) return
    setBusy('write')
    setError(null)
    const r = await applyCalendar(preview.id)
    setBusy(null)
    setPreview(null)
    if (!r.ok) return setError(r.reason)
    if (r.value.stale || r.value.failed) {
      setError('Some events changed in your calendar since the preview, so they were skipped. Preview again.')
      return
    }
    onDone(`Plan updated and your calendar matches: ${r.value.created} new, ${r.value.updated} updated.`)
  }

  const undo = async () => {
    setBusy('undo')
    setError(null)
    const r = await undoPlanUpdate(applied.version)
    setBusy(null)
    if (r.ok) onUndone()
    else setError(r.reason)
  }

  return (
    <Card className="border border-done/40">
      <p role="status" className="flex gap-2 font-semibold">
        <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
        Your plan is updated.
      </p>
      {span ? (
        <p className="mt-1 text-muted">
          Your calendar still has the old sessions for {dayLabel(span.start)} to {dayLabel(span.end)}.
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="mt-3 text-caution">
          {error}
        </p>
      ) : null}
      {preview ? (
        <PreviewList
          preview={preview}
          busy={busy === 'write'}
          onWrite={write}
          onCancel={() => setPreview(null)}
          writeLabel="Write to my calendar"
        />
      ) : (
        <div className="mt-4 grid grid-cols-[1fr_auto] gap-2">
          {span ? (
            <button
              type="button"
              onClick={runPreview}
              disabled={busy !== null}
              className="h-12 rounded-[14px] bg-raised font-semibold disabled:text-muted"
            >
              {busy === 'preview' ? 'Reading your calendar…' : 'Preview in calendar'}
            </button>
          ) : (
            <span />
          )}
          <button
            type="button"
            onClick={undo}
            disabled={busy !== null}
            className="flex h-12 items-center gap-1.5 rounded-[14px] px-4 font-semibold text-muted"
          >
            <Undo2 aria-hidden className="size-4" />
            {busy === 'undo' ? 'Undoing…' : 'Undo'}
          </button>
        </div>
      )}
    </Card>
  )
}

function UndoRow({
  version,
  when,
  made,
  onUndone,
}: {
  version: number
  when: string
  made: boolean
  onUndone: () => void
}) {
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const undo = async () => {
    setBusy(true)
    setError(null)
    const r = await undoPlanUpdate(version)
    setBusy(false)
    if (r.ok) onUndone()
    else setError(r.reason)
  }
  return (
    <div className="flex flex-wrap items-center gap-x-3 gap-y-1 px-1">
      <p className="min-w-0 flex-1 text-muted">
        You {made ? 'made' : 'updated'} this plan on {dayLabel(when.slice(0, 10))}.
      </p>
      <button
        type="button"
        onClick={undo}
        disabled={busy}
        className="flex h-10 items-center gap-1.5 rounded-[14px] px-3 font-semibold text-muted"
      >
        <Undo2 aria-hidden className="size-4" />
        {busy ? 'Undoing…' : 'Undo'}
      </button>
      {error ? (
        <p role="alert" className="w-full text-caution">
          {error}
        </p>
      ) : null}
    </div>
  )
}
