import { useEffect, useState } from 'react'
import { ChevronDown, Sparkles } from 'lucide-react'
import { createPlan, loadSetup, previewPlan } from '../lib/api'
import { dayLabel, km } from '../lib/format'
import type { DistanceId, NewPlan as Generated, SetupBody, SetupInfo } from '../lib/types'
import { Card, Field, INPUT, Kicker, TagPill } from './ui'

/**
 * A new plan from the app (v3-3a): what your data says, a short form, a preview of the whole
 * plan (src/coach/engine/plan_generator.py), then "Use this plan". Nothing is stored until
 * then; the calendar is only changed later, from the Plan screen's calendar card.
 */
export default function NewPlan({ onDone, onCancel }: { onDone: () => void; onCancel?: () => void }) {
  const [info, setInfo] = useState<SetupInfo | null | 'error'>(null)
  const [form, setForm] = useState<Form>(EMPTY)
  const [preview, setPreview] = useState<{ id: string; plan: Generated } | null>(null)
  const [busy, setBusy] = useState<'preview' | 'create' | null>(null)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    void loadSetup().then((i) => live && setInfo(i ?? 'error'))
    return () => {
      live = false
    }
  }, [])

  if (info === null) return <div className="h-96 rounded-[20px] bg-surface" aria-busy="true" aria-label="Loading" />
  if (info === 'error') {
    return (
      <Card>
        <p className="text-muted">Can't read your data right now. Try again in a moment.</p>
      </Card>
    )
  }

  const make = async () => {
    setBusy('preview')
    setError(null)
    const r = await previewPlan(toBody(form))
    setBusy(null)
    if (r.ok) {
      setPreview(r.value)
      window.scrollTo({ top: 0 })
    } else setError(r.reason)
  }

  const use = async () => {
    if (!preview) return
    setBusy('create')
    setError(null)
    const r = await createPlan(preview.id)
    setBusy(null)
    if (r.ok) onDone()
    else setError(r.reason)
  }

  if (preview) {
    return (
      <PlanPreview
        plan={preview.plan}
        replacing={info.current}
        busy={busy === 'create'}
        error={error}
        onUse={use}
        onBack={() => {
          setPreview(null)
          setError(null)
        }}
      />
    )
  }

  const needVolume = info.running.status === 'insufficient'
  const needFitness = info.fitness.status === 'insufficient'
  const dist = info.distances.find((d) => d.id === form.distance)
  return (
    <div className="space-y-4">
      <YourRunning info={info} />
      <Card>
        <div className="flex items-center gap-2">
          <Sparkles aria-hidden className="size-5 text-sunrise" />
          <Kicker>Your race</Kicker>
        </div>
        <div className="mt-3 space-y-4">
          <Field label="Race name">
            <input
              value={form.race_name}
              maxLength={80}
              onChange={(e) => setForm({ ...form, race_name: e.target.value })}
              className={INPUT}
              placeholder="e.g. City Half Marathon"
            />
          </Field>
          <fieldset>
            <legend className="mb-1 font-semibold">Distance</legend>
            <div className="grid grid-cols-3 gap-2">
              {info.distances.map((d) => (
                <button
                  key={d.id}
                  type="button"
                  aria-pressed={form.distance === d.id}
                  onClick={() => setForm({ ...form, distance: d.id })}
                  className={`h-12 rounded-[14px] font-semibold ${form.distance === d.id ? 'bg-sunrise text-on-sunrise' : 'bg-raised'}`}
                >
                  {d.label}
                </button>
              ))}
            </div>
          </fieldset>
          <Field
            label="Race date"
            hint={dist ? `A ${dist.label} plan takes ${dist.min_weeks} to ${dist.max_weeks} weeks.` : undefined}
          >
            <input
              type="date"
              value={form.race_date}
              min={info.today}
              onChange={(e) => setForm({ ...form, race_date: e.target.value })}
              className={INPUT}
            />
          </Field>
          <Field label="Goal time (optional)" hint="Leave it empty and the coach suggests one from your fitness.">
            <input
              value={form.goal_time}
              inputMode="numeric"
              maxLength={8}
              onChange={(e) => setForm({ ...form, goal_time: e.target.value })}
              className={INPUT}
              placeholder={form.distance === '10k' ? '50:00' : form.distance === 'half' ? '1:50:00' : '3:59:00'}
            />
          </Field>

          <details className="group rounded-[14px] bg-raised px-3 py-2" open={needVolume || needFitness}>
            <summary className="flex min-h-10 cursor-pointer list-none items-center justify-between gap-2 font-semibold">
              {needVolume || needFitness ? 'Your starting point (needed)' : 'Change your starting point'}
              <ChevronDown aria-hidden className="size-5 text-muted transition group-open:rotate-180" />
            </summary>
            <p className="mt-1 text-muted">What you enter here wins over your data.</p>
            <div className="mt-3 grid grid-cols-2 gap-3 pb-2">
              <Field label="Km a week">
                <input
                  type="number"
                  inputMode="decimal"
                  min={1}
                  max={250}
                  value={form.weekly_km}
                  onChange={(e) => setForm({ ...form, weekly_km: e.target.value })}
                  className={INPUT}
                  placeholder={info.running.weekly_km != null ? String(info.running.weekly_km) : ''}
                />
              </Field>
              <Field label="Longest run, km">
                <input
                  type="number"
                  inputMode="decimal"
                  min={1}
                  max={60}
                  value={form.long_km}
                  onChange={(e) => setForm({ ...form, long_km: e.target.value })}
                  className={INPUT}
                  placeholder={info.running.long_km != null ? String(info.running.long_km) : ''}
                />
              </Field>
              <Field label="Recent race or test">
                <select
                  value={form.result_distance}
                  onChange={(e) => setForm({ ...form, result_distance: e.target.value as Form['result_distance'] })}
                  className={INPUT}
                >
                  <option value="">None</option>
                  <option value="5k">5K</option>
                  <option value="10k">10K</option>
                  <option value="half">Half</option>
                  <option value="marathon">Marathon</option>
                </select>
              </Field>
              <Field label="Its time">
                <input
                  value={form.result_time}
                  inputMode="numeric"
                  maxLength={8}
                  disabled={!form.result_distance}
                  onChange={(e) => setForm({ ...form, result_time: e.target.value })}
                  className={`${INPUT} disabled:opacity-50`}
                  placeholder="27:30"
                />
              </Field>
            </div>
          </details>

          {info.can_keep_gym ? (
            <label className="flex min-h-12 items-center gap-3">
              <input
                type="checkbox"
                checked={form.keep_gym}
                onChange={(e) => setForm({ ...form, keep_gym: e.target.checked })}
                className="size-5 accent-[var(--color-sunrise)]"
              />
              <span>Keep my current gym workouts (otherwise the coach makes three)</span>
            </label>
          ) : null}
        </div>

        {error ? (
          <p role="alert" className="mt-4 text-caution">
            {error}
          </p>
        ) : null}
        <button
          type="button"
          onClick={make}
          disabled={busy !== null || !form.race_name.trim() || !form.race_date}
          className="mt-5 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise disabled:opacity-50"
        >
          {busy === 'preview' ? 'Making your plan…' : 'Make my plan'}
        </button>
        {onCancel ? (
          <button type="button" onClick={onCancel} className="mt-2 h-12 w-full rounded-[14px] font-semibold text-muted">
            Cancel
          </button>
        ) : null}
        <p className="mt-2 text-muted">You'll see the whole plan first. Nothing is saved yet.</p>
      </Card>
    </div>
  )
}

type Form = {
  race_name: string
  race_date: string
  distance: DistanceId
  goal_time: string
  weekly_km: string
  long_km: string
  result_distance: '' | '5k' | DistanceId
  result_time: string
  keep_gym: boolean
}

const EMPTY: Form = {
  race_name: '',
  race_date: '',
  distance: 'half',
  goal_time: '',
  weekly_km: '',
  long_km: '',
  result_distance: '',
  result_time: '',
  keep_gym: false,
}

/** The form as the API's body: empty fields are left out (the data is used instead). */
export function toBody(f: Form): SetupBody {
  const n = (v: string) => (v.trim() && Number(v) > 0 ? Number(v) : undefined)
  return {
    race_name: f.race_name.trim(),
    race_date: f.race_date,
    distance: f.distance,
    goal_time: f.goal_time.trim() || undefined,
    weekly_km: n(f.weekly_km),
    long_km: n(f.long_km),
    result_distance: f.result_distance && f.result_time.trim() ? f.result_distance : undefined,
    result_time: f.result_distance && f.result_time.trim() ? f.result_time.trim() : undefined,
    keep_gym: f.keep_gym,
  }
}

function YourRunning({ info }: { info: SetupInfo }) {
  const r = info.running
  const f = info.fitness
  return (
    <Card>
      <Kicker>Your running now</Kicker>
      {r.status === 'ok' ? (
        <p className="mt-2">
          About <span className="font-semibold num">{km(r.weekly_km)}</span> a week over the last {r.weeks} weeks;
          longest run <span className="font-semibold num">{km(r.long_km)}</span>.
        </p>
      ) : (
        <p className="mt-2 text-muted">{r.reasons.join(' ')}</p>
      )}
      {f.vdot != null && f.status !== 'insufficient' ? (
        <p className="mt-2">
          Fitness: VDOT <span className="font-semibold num">{f.vdot}</span>
          {f.best ? (
            <span className="text-muted">
              {' '}
              from {f.best.km} km in {f.best.time} on {dayLabel(f.best.date)}
            </span>
          ) : null}
          {f.status === 'lower_bound' ? (
            <span className="block text-muted">From a training run, so you may be fitter. A race or test result makes it exact.</span>
          ) : null}
        </p>
      ) : (
        <p className="mt-2 text-muted">{f.reasons.join(' ')}</p>
      )}
    </Card>
  )
}

const VERDICT = {
  no_goal: { tone: 'note', label: 'No goal set' },
  within: { tone: 'good', label: 'Within reach' },
  realistic: { tone: 'good', label: 'Realistic' },
  ambitious: { tone: 'warn', label: 'Ambitious' },
  very_ambitious: { tone: 'warn', label: 'Very ambitious' },
} as const

function PlanPreview({
  plan,
  replacing,
  busy,
  error,
  onUse,
  onBack,
}: {
  plan: Generated
  replacing: SetupInfo['current']
  busy: boolean
  error: string | null
  onUse: () => void
  onBack: () => void
}) {
  const v = VERDICT[plan.goal.verdict]
  return (
    <div className="space-y-4">
      <Card>
        <Kicker>Your new plan</Kicker>
        <h2 className="mt-1 font-display text-[1.75rem] leading-tight">{plan.race.name}</h2>
        <p className="text-muted">
          {dayLabel(plan.race.date)} · {plan.race.distance_km} km
          {plan.race.goal_time ? ` · goal ${plan.race.goal_time} (${plan.race.goal_pace})` : ''}
        </p>
        <p className="mt-2 text-muted">
          {plan.weeks.length} weeks from {dayLabel(plan.start.date)}, starting at {km(plan.start.weekly_km)} a week.
        </p>

        <div className="mt-4 rounded-[14px] bg-raised px-3 py-2.5">
          <TagPill tone={v.tone}>{v.label}</TagPill>
          <p className="mt-2">{plan.goal.text}</p>
          <p className="mt-1 text-muted">
            On today's fitness: {plan.goal.predicted}.
            {plan.goal.verdict !== 'within' && plan.goal.verdict !== 'realistic'
              ? ` A goal you can count on: ${plan.goal.suggested_goal}.`
              : ''}
          </p>
        </div>
        {plan.warnings.map((w, i) => (
          <p key={i} className="mt-2 text-muted">
            {w}
          </p>
        ))}

        <p className="label mt-4 text-muted">Paces</p>
        <dl className="mt-1 space-y-0.5">
          {plan.paces.map((z) => (
            <div key={z.type} className="flex gap-2">
              <dt className="w-28 shrink-0 text-muted">{z.type.split(' (')[0]}</dt>
              <dd className="num">{z.pace}</dd>
            </div>
          ))}
        </dl>
      </Card>

      <Card>
        <Kicker>Week by week</Kicker>
        <ul className="mt-2 space-y-1">
          {plan.weeks.map((w) => (
            <li key={w.week}>
              <details className="group rounded-[14px] bg-raised px-3 py-2">
                <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2">
                  <span className="label w-16 shrink-0">Week {w.week}</span>
                  <span className="min-w-0 flex-1">
                    <span className="text-muted">{w.phase} · </span>
                    <span className="num">{km(w.total_km)}</span>
                  </span>
                  <ChevronDown aria-hidden className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
                </summary>
                <p className="mt-1 text-muted">From {dayLabel(w.start)}</p>
                <ul className="mt-1 space-y-1.5 pb-1">
                  {w.sessions.map((s) => (
                    <li key={s.label}>
                      <span className="label mr-2 text-muted">{s.label}</span>
                      {s.text}
                    </li>
                  ))}
                </ul>
              </details>
            </li>
          ))}
        </ul>
        {plan.gym.length ? (
          <details className="group mt-3 rounded-[14px] bg-raised px-3 py-2">
            <summary className="flex min-h-10 cursor-pointer list-none items-center justify-between font-semibold">
              Gym: {plan.gym.length} workouts a week
              <ChevronDown aria-hidden className="size-5 text-muted transition group-open:rotate-180" />
            </summary>
            {plan.gym.map((g) => (
              <div key={g.name} className="mt-2 pb-1">
                <p className="font-semibold">{g.name}</p>
                <p className="text-muted">{g.exercises.join(' · ')}</p>
              </div>
            ))}
          </details>
        ) : null}
      </Card>

      <Card>
        {replacing ? (
          <p className="text-muted">
            This replaces your plan for {replacing.race}. You can undo it from the Plan screen for 7 days.
          </p>
        ) : null}
        <p className="mt-1 text-muted">Your calendar doesn't change until you send the plan to it from the Plan screen.</p>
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
          {busy ? 'Saving…' : 'Use this plan'}
        </button>
        <button type="button" onClick={onBack} className="mt-2 h-12 w-full rounded-[14px] font-semibold text-muted">
          Change the details
        </button>
      </Card>
    </div>
  )
}
