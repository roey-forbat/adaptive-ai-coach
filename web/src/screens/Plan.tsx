import { useCallback, useEffect, useState, type ReactNode } from 'react'
import {
  CalendarCheck2,
  CheckCircle2,
  ChevronDown,
  Circle,
  CircleDot,
  Moon,
  XCircle,
  type LucideIcon,
} from 'lucide-react'
import { applyCalendar, goSignIn, loadPlan, previewCalendar, SignInExpired } from '../lib/api'
import { dateRange, dayLabel, km, pct } from '../lib/format'
import type { CalendarPreview, DayStatus, Plan, PlanDay, WriteResult } from '../lib/types'
import { Card, Kicker, Points } from '../components/ui'

type Loaded = Extract<Plan, { available: true }>

const STATUS: Record<DayStatus, { icon: LucideIcon; cls: string; label: string }> = {
  done: { icon: CheckCircle2, cls: 'text-done', label: 'Done' },
  missed: { icon: XCircle, cls: 'text-alert', label: 'Missed' },
  today: { icon: CircleDot, cls: 'text-sunrise', label: 'Today' },
  upcoming: { icon: Circle, cls: 'text-muted', label: 'Upcoming' },
  rest: { icon: Moon, cls: 'text-muted', label: 'Rest' },
}

export default function PlanScreen() {
  const [state, setState] = useState<
    | { kind: 'loading' }
    | { kind: 'ready'; plan: Plan; offline: boolean }
    | { kind: 'error'; message: string; signin: boolean }
  >({ kind: 'loading' })

  const refresh = useCallback(async () => {
    try {
      const { plan, offline } = await loadPlan()
      setState({ kind: 'ready', plan, offline })
    } catch (e) {
      setState({
        kind: 'error',
        signin: e instanceof SignInExpired,
        message: e instanceof SignInExpired ? 'Your Google sign-in expired.' : "Can't load the plan.",
      })
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void refresh()
  }, [refresh])

  if (state.kind === 'loading') {
    return (
      <div className="space-y-4 pt-2" aria-busy="true" aria-label="Loading the plan">
        <div className="h-8 w-32 rounded bg-surface" />
        <div className="h-96 rounded-[20px] bg-surface" />
      </div>
    )
  }
  if (state.kind === 'error') {
    return (
      <div className="pt-8">
        <Card>
          <h1 className="font-display text-[1.75rem]">No plan</h1>
          <p className="mt-2 text-muted">{state.message}</p>
          {state.signin ? (
            <button
              type="button"
              onClick={() => goSignIn()}
              className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise"
            >
              Sign in again
            </button>
          ) : null}
        </Card>
      </div>
    )
  }
  if (!state.plan.available) {
    return (
      <div className="pt-4">
        <h1 className="font-display text-[1.75rem]">Plan</h1>
        <Card className="mt-4">
          <p className="text-muted">No training program is loaded yet.</p>
        </Card>
      </div>
    )
  }
  const p = state.plan
  return (
    <div className="space-y-4 pt-2">
      <header>
        <h1 className="font-display text-[1.75rem] leading-tight">Plan</h1>
        <p className="text-muted">
          {p.race.name} · {dayLabel(p.race.date)}
          {p.race.goal_time ? ` · goal ${p.race.goal_time}` : ''}
          {p.race.goal_pace ? ` (${p.race.goal_pace})` : ''}
        </p>
        {state.offline ? <p className="mt-1 text-caution">Offline: showing the last copy.</p> : null}
      </header>
      {p.week ? <WeekCard week={p.week} /> : null}
      <CalendarCard plan={p} onWritten={refresh} />
      <ProgramSections program={p.program} />
    </div>
  )
}

function WeekCard({ week }: { week: NonNullable<Loaded['week']> }) {
  const share = pct(week.done_km, week.target_km)
  return (
    <Card>
      <Kicker>
        Week {week.number} of {week.of}
        {week.block ? ` · Block ${week.block.number}: ${week.block.name}` : ''}
      </Kicker>
      <h2 className="mt-1 font-display text-[1.75rem] leading-tight">{week.phase} week</h2>
      <p className="text-muted">
        {dateRange(week.start, week.end)}
        {week.from_calendar ? ' · from your Google Calendar' : ''}
      </p>

      <div className="mt-3">
        <p>
          <span className="font-display text-[1.75rem] num">{week.done_km}</span>
          <span className="text-muted"> of {week.target_km != null ? km(week.target_km) : '—'} run</span>
        </p>
        {share != null ? (
          <div
            className="mt-1 h-2 overflow-hidden rounded-full bg-raised"
            role="progressbar"
            aria-label="Running this week"
            aria-valuenow={Math.round(share)}
            aria-valuemin={0}
            aria-valuemax={100}
          >
            <div className="h-full rounded-full bg-run" style={{ width: `${share}%` }} />
          </div>
        ) : null}
      </div>

      <ol className="mt-4 space-y-1">
        {week.days.map((d) => (
          <DayRow key={d.date} d={d} />
        ))}
      </ol>
      {week.suggestions.length ? (
        <>
          <p className="label mt-5 text-muted">Suggestions for this week</p>
          <Points items={week.suggestions} />
        </>
      ) : null}
    </Card>
  )
}

function DayRow({ d }: { d: PlanDay }) {
  const s = STATUS[d.status]
  const Icon = s.icon
  const sub = d.status === 'done' && d.actual ? `Did: ${d.actual}` : d.detail
  return (
    <li className={`flex gap-3 rounded-[14px] px-3 py-2.5 ${d.status === 'today' ? 'bg-raised' : ''}`}>
      <Icon aria-label={s.label} className={`mt-0.5 size-6 shrink-0 ${s.cls}`} strokeWidth={2.2} />
      <div className="min-w-0">
        <p>
          <span className="label mr-2 text-muted">{dayLabel(d.date).split(' ').slice(0, 2).join(' ')}</span>
          <span className="font-semibold">{d.title}</span>
          {d.km ? <span className="text-muted num"> · {km(d.km)}</span> : null}
        </p>
        {sub ? <p className="text-muted">{sub}</p> : null}
        {d.status === 'missed' && d.actual ? <p className="text-muted">Did instead: {d.actual}</p> : null}
        {d.flexible && d.status !== 'done' ? (
          <p className="text-muted">Friday or Saturday; rest on the other day.</p>
        ) : null}
      </div>
    </li>
  )
}

// --- plan -> Google Calendar: preview, then one click ------------------------------------

const LENGTHS = [45, 60, 75, 90]

function CalendarCard({ plan, onWritten }: { plan: Loaded; onWritten: () => void }) {
  const cal = plan.calendar
  const [form, setForm] = useState({ start: cal.default_from, end: cal.default_to, time: '06:00', minutes: 60 })
  const [preview, setPreview] = useState<CalendarPreview | null>(null)
  const [busy, setBusy] = useState<'preview' | 'write' | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<WriteResult | null>(null)

  if (!cal.read) {
    return (
      <Card>
        <Kicker>Google Calendar</Kicker>
        <p className="mt-2 text-muted">
          Calendar isn't connected here, so the plan can't be sent from this copy of the app.
        </p>
      </Card>
    )
  }

  const runPreview = async () => {
    setBusy('preview')
    setError(null)
    setDone(null)
    const r = await previewCalendar(form)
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
    if (r.ok) {
      setDone(r.value)
      onWritten()
    } else setError(r.reason)
  }

  return (
    <Card>
      <div className="flex items-center gap-2">
        <CalendarCheck2 aria-hidden className="size-5 text-muted" />
        <Kicker>Send the plan to Google Calendar</Kicker>
      </div>
      <p className="mt-2 text-muted">
        One event per training day. Your existing event on that day is updated in place; nothing is ever
        deleted. Preview first: nothing is written until you press Write.
      </p>

      <div className="mt-4 grid grid-cols-2 gap-3">
        <Field label="From">
          <input
            type="date"
            value={form.start}
            min={cal.min}
            max={cal.max}
            onChange={(e) => setForm({ ...form, start: e.target.value })}
            className={INPUT}
          />
        </Field>
        <Field label="To">
          <input
            type="date"
            value={form.end}
            min={cal.min}
            max={cal.max}
            onChange={(e) => setForm({ ...form, end: e.target.value })}
            className={INPUT}
          />
        </Field>
        <Field label="Start time">
          <input
            type="time"
            step={900}
            value={form.time}
            onChange={(e) => setForm({ ...form, time: e.target.value })}
            className={INPUT}
          />
        </Field>
        <Field label="Length">
          <select
            value={form.minutes}
            onChange={(e) => setForm({ ...form, minutes: Number(e.target.value) })}
            className={INPUT}
          >
            {LENGTHS.map((m) => (
              <option key={m} value={m}>
                {m} min
              </option>
            ))}
          </select>
        </Field>
      </div>

      <button
        type="button"
        onClick={runPreview}
        disabled={busy !== null}
        className="mt-4 h-12 w-full rounded-[14px] bg-raised font-semibold disabled:text-muted"
      >
        {busy === 'preview' ? 'Reading your calendar…' : 'Preview changes'}
      </button>

      {error ? (
        <p role="alert" className="mt-3 text-caution">
          {error}
        </p>
      ) : null}
      {done ? (
        <p role="status" className="mt-3 flex gap-2">
          <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
          <span>
            Calendar updated: {done.created} created, {done.updated} updated
            {done.stale ? `, ${done.stale} skipped (changed since the preview)` : ''}
            {done.failed ? `, ${done.failed} failed` : ''}.
          </span>
        </p>
      ) : null}

      {preview ? (
        <PreviewList
          preview={preview}
          busy={busy === 'write'}
          onWrite={write}
          onCancel={() => setPreview(null)}
        />
      ) : null}
    </Card>
  )
}

const INPUT =
  'h-12 w-full rounded-[8px] border border-field-edge bg-night px-3 text-ink [color-scheme:dark]'

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{label}</span>
      {children}
    </label>
  )
}

const ACTION = { create: 'New', update: 'Update', unchanged: 'Up to date' } as const

function PreviewList({
  preview,
  busy,
  onWrite,
  onCancel,
}: {
  preview: CalendarPreview
  busy: boolean
  onWrite: () => void
  onCancel: () => void
}) {
  const c = preview.counts
  return (
    <div className="mt-4">
      <p className="font-semibold">
        {dateRange(preview.start, preview.end)}: {c.create} new · {c.update} to update · {c.unchanged} up to date
      </p>
      <ul className="mt-2 max-h-[50dvh] space-y-1 overflow-y-auto">
        {preview.changes.map((ch) => (
          <li key={`${ch.date}-${ch.title}`}>
            <details className="group rounded-[14px] bg-raised px-3 py-2">
              <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2">
                <span className={`label w-20 shrink-0 ${ch.action === 'unchanged' ? 'text-muted' : 'text-ink'}`}>
                  {ACTION[ch.action]}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="text-muted">{dayLabel(ch.date)} · </span>
                  {ch.title}
                </span>
                <ChevronDown aria-hidden className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
              </summary>
              <p className="mt-2 text-muted">
                {ch.time}
                {ch.current && ch.current !== ch.title ? ` · now: ${ch.current}` : ''}
              </p>
              <pre className="mt-2 whitespace-pre-wrap font-sans text-ink">{ch.description}</pre>
            </details>
          </li>
        ))}
      </ul>

      {preview.pending === 0 ? (
        <p role="status" className="mt-3 flex gap-2">
          <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
          Your calendar already matches the plan.
        </p>
      ) : preview.can_write ? (
        <div className="mt-4 grid gap-2">
          <button
            type="button"
            onClick={onWrite}
            disabled={busy}
            className="h-14 w-full rounded-[14px] bg-sunrise text-[1.125rem] font-semibold text-on-sunrise disabled:bg-raised disabled:text-muted"
          >
            {busy ? 'Writing…' : `Write ${preview.pending} change${preview.pending === 1 ? '' : 's'} to my calendar`}
          </button>
          <button type="button" onClick={onCancel} disabled={busy} className="h-12 w-full rounded-[14px] bg-raised font-semibold">
            Cancel
          </button>
        </div>
      ) : (
        <p className="mt-3 text-caution">Calendar write access isn't set up, so these can't be written from here.</p>
      )}
    </div>
  )
}

// --- the full program --------------------------------------------------------------------

function Section({ title, sub, children, open = false }: { title: string; sub?: string; children: ReactNode; open?: boolean }) {
  return (
    <details open={open} className="group rounded-[20px] bg-surface">
      <summary className="flex min-h-14 cursor-pointer list-none items-center justify-between gap-3 px-5 py-3">
        <span>
          <span className="font-semibold">{title}</span>
          {sub ? <span className="block text-muted">{sub}</span> : null}
        </span>
        <ChevronDown aria-hidden className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
      </summary>
      <div className="px-5 pb-5">{children}</div>
    </details>
  )
}

function ProgramSections({ program }: { program: Loaded['program'] }) {
  return (
    <div className="space-y-3">
      <p className="label px-1 pt-2 text-muted">The full program</p>
      {program.notes.length ? (
        <Section title="Notes">
          <ul className="list-disc space-y-1 pl-5">
            {program.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </Section>
      ) : null}
      {program.paces.length ? (
        <Section title="Paces & effort">
          <ul className="space-y-3">
            {program.paces.map((p) => (
              <li key={p.type}>
                <p className="font-semibold">
                  {p.type} <span className="font-normal text-muted num">· {p.pace} · RPE {p.rpe}</span>
                </p>
                <p className="text-muted">{p.purpose}</p>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {program.weekly_structure.length ? (
        <Section title="Weekly structure">
          <ul className="space-y-1">
            {program.weekly_structure.map((d) => (
              <li key={d.day}>
                <span className="font-semibold">{d.day}</span> <span className="text-muted">· {d.session}</span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {program.blocks.map((b) => {
        const current = b.weeks.some((w) => w.state === 'current')
        const first = b.weeks[0]?.week
        const last = b.weeks[b.weeks.length - 1]?.week
        return (
          <Section key={b.number} title={`Block ${b.number}: ${b.name}`} sub={`Weeks ${first}–${last} · ${b.goal}`} open={current}>
            <ol className="space-y-2">
              {b.weeks.map((w) => (
                <li
                  key={w.week}
                  className={`rounded-[14px] px-3 py-2.5 ${w.state === 'current' ? 'bg-raised' : ''} ${w.state === 'past' ? 'text-muted' : ''}`}
                >
                  <p className="font-semibold">
                    Week {w.week} · {dateRange(w.start, w.end)}
                    {w.total_km ? <span className="font-normal num"> · {km(w.total_km)}</span> : null}
                    {w.state === 'current' ? <span className="label ml-2 text-sunrise">This week</span> : null}
                  </p>
                  <p className="text-muted">{w.phase}</p>
                  <ul className="mt-1 space-y-0.5">
                    <li>
                      <span className="label mr-1 text-muted">Quality</span> {w.quality}
                    </li>
                    <li>
                      <span className="label mr-1 text-muted">Easy</span> {w.easy}
                    </li>
                    <li>
                      <span className="label mr-1 text-muted">Long</span> {w.long}
                    </li>
                  </ul>
                </li>
              ))}
            </ol>
          </Section>
        )
      })}
      {program.race_week.length ? (
        <Section title="Race week">
          <ul className="space-y-1">
            {program.race_week.map((r) => (
              <li key={r.date}>
                <span className="font-semibold">{dayLabel(r.date)}</span> <span className="text-muted">· {r.plan}</span>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {program.race_strategy.length ? (
        <Section title="Race strategy" sub={program.race_note ?? undefined}>
          <ul className="space-y-3">
            {program.race_strategy.map((r) => (
              <li key={r.segment}>
                <p className="font-semibold">
                  {r.segment} <span className="font-normal text-muted num">· {r.pace}</span>
                </p>
                <p className="text-muted">{r.guidance}</p>
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
      {program.success_signs.length ? (
        <Section title="Signs you're ready">
          <ul className="space-y-1">
            {program.success_signs.map((s, i) => (
              <li key={i} className="flex gap-2">
                <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
                {s}
              </li>
            ))}
          </ul>
        </Section>
      ) : null}
    </div>
  )
}
