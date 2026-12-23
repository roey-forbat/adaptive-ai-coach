import { useCallback, useEffect, useState } from 'react'
import {
  CalendarCheck2,
  CheckCircle2,
  Circle,
  CircleDot,
  Moon,
  Plus,
  XCircle,
  type LucideIcon,
} from 'lucide-react'
import { applyCalendar, goSignIn, loadPlan, previewCalendar, SignInExpired } from '../lib/api'
import { dateRange, dayLabel, km, pct } from '../lib/format'
import type { CalendarPreview, DayStatus, Plan, PlanDay, WriteResult } from '../lib/types'
import { Card, Field, Fold, INPUT, Points, Section } from '../components/ui'
import { SceneSkeleton } from '../components/Horizon'
import { PlanScene } from '../components/Scenes'
import ChangeDays from '../components/ChangeDays'
import InjuryCard from '../components/InjuryCard'
import NewPlan from '../components/NewPlan'
import PlanUpdates from '../components/PlanUpdates'
import PreviewList from '../components/PreviewList'

type Loaded = Extract<Plan, { available: true }>

const STATUS: Record<DayStatus, { icon: LucideIcon; cls: string; label: string }> = {
  done: { icon: CheckCircle2, cls: 'text-done', label: 'Done' },
  missed: { icon: XCircle, cls: 'text-alert', label: 'Missed' },
  today: { icon: CircleDot, cls: 'text-ink', label: 'Today' },
  upcoming: { icon: Circle, cls: 'text-soft', label: 'Upcoming' },
  rest: { icon: Moon, cls: 'text-soft', label: 'Rest' },
}

export default function PlanScreen() {
  const [state, setState] = useState<
    | { kind: 'loading' }
    | { kind: 'ready'; plan: Plan; offline: boolean }
    | { kind: 'error'; message: string; signin: boolean }
  >({ kind: 'loading' })
  const [making, setMaking] = useState(false)
  const [made, setMade] = useState(false)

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
      <SceneSkeleton label="Loading the plan" />
    )
  }
  if (state.kind === 'error') {
    return (
      <div className="pt-8">
        <Card>
          <h1 className="font-display text-[1.75rem]">No plan</h1>
          <p className="mt-2 text-soft">{state.message}</p>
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
  const done = () => {
    setMaking(false)
    setMade(true)
    window.scrollTo({ top: 0 })
    void refresh()
  }
  if (!state.plan.available || making) {
    return (
      <div className="space-y-4 pt-2">
        <header>
          <h1 className="font-display text-[1.75rem] leading-tight">New plan</h1>
          <p className="text-soft">
            {state.plan.available
              ? 'Pick your next race; the coach builds the weeks from your running.'
              : 'No plan yet. Pick a race and the coach builds the weeks from your running.'}
          </p>
        </header>
        <NewPlan onDone={done} onCancel={state.plan.available ? () => setMaking(false) : undefined} />
      </div>
    )
  }
  const p = state.plan
  const again = () => {
    setMade(false)
    setMaking(true)
    window.scrollTo({ top: 0 })
  }
  return (
    <div className="space-y-8">
      <PlanScene
        p={p}
        action={
          state.offline ? null : (
            <button type="button" onClick={again} className="-my-0.5 -mr-2 flex h-12 shrink-0 items-center gap-1.5 rounded-full px-2 text-haze">
              <Plus aria-hidden className="size-5" />
              New plan
            </button>
          )
        }
      />
      <div className="space-y-4 empty:hidden">
        {state.offline ? <p className="text-caution">Offline: showing the last copy.</p> : null}
        {made ? (
          <p role="status" className="flex gap-2">
            <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
            Your new plan is active. To put its sessions in your calendar, open "Send to Google Calendar" below.
          </p>
        ) : null}
        <PlanUpdates stamp={null} withUndo onChanged={() => void refresh()} />
      </div>
      {p.week ? <Week week={p.week} /> : null}
      <Section title="Change something">
        {!state.offline ? <InjuryCard onChanged={() => void refresh()} /> : null}
        {p.can_change_days && !state.offline ? <ChangeDays onChanged={() => void refresh()} /> : null}
        <CalendarCard plan={p} onWritten={refresh} />
      </Section>
      <ProgramSections program={p.program} />
    </div>
  )
}

function Week({ week }: { week: NonNullable<Loaded['week']> }) {
  const share = pct(week.done_km, week.target_km)
  return (
    <Section title="This week">
      <p className="num">
        <span className="font-display text-[1.75rem]">{week.done_km}</span>
        <span className="text-soft">
          {' '}
          of {week.target_km != null ? km(week.target_km) : '–'} run, {dateRange(week.start, week.end)}
          {week.from_calendar ? ', from your Google Calendar' : ''}
        </span>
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
      <ol className="mt-4 divide-y divide-hairline">
        {week.days.map((d) => (
          <DayRow key={d.date} d={d} />
        ))}
      </ol>
      {week.suggestions.length ? <Points items={week.suggestions} /> : null}
    </Section>
  )
}

function DayRow({ d }: { d: PlanDay }) {
  const s = STATUS[d.status]
  const Icon = s.icon
  const sub = d.status === 'done' && d.actual ? `Did: ${d.actual}` : d.detail
  const today = d.status === 'today'
  return (
    <li className="grid grid-cols-[2.75rem_minmax(0,1fr)_1.5rem] gap-x-3 py-3">
      <span className={`justify-self-start ${today ? 'h-6 rounded-full bg-ink px-2 font-semibold text-night' : 'text-soft'}`}>
        {dayLabel(d.date).slice(0, 3)}
      </span>
      <div>
        <p>
          <span className="font-semibold">{d.title}</span>
          {d.km ? <span className="text-soft num">, {km(d.km)}</span> : null}
        </p>
        {sub ? <p className="text-soft">{sub}</p> : null}
        {d.status === 'missed' && d.actual ? <p className="text-soft">Did instead: {d.actual}</p> : null}
        {d.flexible && d.status !== 'done' ? <p className="text-soft">Friday or Saturday; rest on the other day.</p> : null}
      </div>
      <Icon aria-label={s.label} className={`mt-0.5 size-6 ${s.cls}`} strokeWidth={2.2} />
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
      <Fold icon={CalendarCheck2} title="Send to Google Calendar" sub="Not connected in this copy of the app">
        <p className="text-soft">Calendar isn't connected here, so the plan can't be sent from this copy of the app.</p>
      </Fold>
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
    <Fold icon={CalendarCheck2} title="Send to Google Calendar" sub="Put the plan's sessions in your calendar">
      <p className="text-soft">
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
        className="mt-4 h-12 w-full rounded-[14px] bg-raised font-semibold disabled:text-soft"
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
    </Fold>
  )
}

// --- the full program --------------------------------------------------------------------

function ProgramSections({ program }: { program: Loaded['program'] }) {
  return (
    <Section title="The full program">
      {program.notes.length ? (
        <Fold title="Notes">
          <ul className="list-disc space-y-1 pl-5">
            {program.notes.map((n, i) => (
              <li key={i}>{n}</li>
            ))}
          </ul>
        </Fold>
      ) : null}
      {program.paces.length ? (
        <Fold title="Paces & effort">
          <ul className="space-y-3">
            {program.paces.map((p) => (
              <li key={p.type}>
                <p className="font-semibold">
                  {p.type} <span className="font-normal text-soft num">{p.pace}, effort {p.rpe}</span>
                </p>
                <p className="text-soft">{p.purpose}</p>
              </li>
            ))}
          </ul>
        </Fold>
      ) : null}
      {program.weekly_structure.length ? (
        <Fold title="Weekly structure">
          <ul className="space-y-1">
            {program.weekly_structure.map((d, i) =>
              d.kind === 'header' ? (
                <li key={i} className={`font-semibold ${i ? 'pt-3' : ''}`}>
                  {d.day}
                </li>
              ) : (
                <li key={i}>
                  <span className="font-semibold">{d.day}</span> <span className="text-soft">{d.session}</span>
                </li>
              ),
            )}
          </ul>
        </Fold>
      ) : null}
      {program.blocks.map((b) => {
        const current = b.weeks.some((w) => w.state === 'current')
        const first = b.weeks[0]?.week
        const last = b.weeks[b.weeks.length - 1]?.week
        return (
          <Fold key={b.number} title={`Block ${b.number}: ${b.name}`} sub={`Weeks ${first} to ${last}. ${b.goal}`} open={current}>
            <ol className="space-y-2">
              {b.weeks.map((w) => (
                <li
                  key={w.week}
                  className={`rounded-[14px] px-3 py-2.5 ${w.state === 'current' ? 'bg-raised' : ''} ${w.state === 'past' ? 'text-soft' : ''}`}
                >
                  <p className="font-semibold">
                    Week {w.week}
                    <span className="font-normal text-soft num">
                      , {dateRange(w.start, w.end)}
                      {w.total_km ? `, ${km(w.total_km)}` : ''}
                    </span>
                    {w.state === 'current' ? <span className="ml-2 rounded-full bg-ink px-2 text-[0.8125rem] text-night">This week</span> : null}
                  </p>
                  <p className="text-soft">{w.phase}</p>
                  <ul className="mt-1 space-y-0.5">
                    {[w.quality, w.easy, w.long].map((text, i) => (
                      <li key={i}>
                        <span className="label mr-1 text-soft">{w.labels[i]}</span> {text}
                      </li>
                    ))}
                  </ul>
                </li>
              ))}
            </ol>
          </Fold>
        )
      })}
      {program.race_week.length ? (
        <Fold title="Race week">
          <ul className="space-y-1">
            {program.race_week.map((r) => (
              <li key={r.date}>
                <span className="font-semibold">{dayLabel(r.date)}</span> <span className="text-soft">{r.plan}</span>
              </li>
            ))}
          </ul>
        </Fold>
      ) : null}
      {program.race_strategy.length ? (
        <Fold title="Race strategy" sub={program.race_note ?? undefined}>
          <ul className="space-y-3">
            {program.race_strategy.map((r) => (
              <li key={r.segment}>
                <p className="font-semibold">
                  {r.segment} <span className="font-normal text-soft num">{r.pace}</span>
                </p>
                <p className="text-soft">{r.guidance}</p>
              </li>
            ))}
          </ul>
        </Fold>
      ) : null}
      {program.success_signs.length ? (
        <Fold title="Signs you're ready">
          <ul className="space-y-1">
            {program.success_signs.map((s, i) => (
              <li key={i} className="flex gap-2">
                <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
                {s}
              </li>
            ))}
          </ul>
        </Fold>
      ) : null}
    </Section>
  )
}
