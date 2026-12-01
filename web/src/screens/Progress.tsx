import { useCallback, useEffect, useState } from 'react'
import { goSignIn, loadCached, SignInExpired } from '../lib/api'
import { paceLabel, paceTicks } from '../lib/chart'
import { dateRange, num, pct } from '../lib/format'
import type { Progress } from '../lib/types'
import { Card, Kicker, Points } from '../components/ui'
import { ColumnChart, LineChart } from '../components/charts'

const RUN = 'var(--color-run)'
const STRENGTH = 'var(--color-strength)'
const INK = 'var(--color-ink)'
const MUTED = 'var(--color-muted)'

export default function ProgressScreen() {
  const [weeks, setWeeks] = useState(8)
  const [data, setData] = useState<{ p: Progress; offline: boolean } | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<{ message: string; signin: boolean } | null>(null)

  const load = useCallback(async (w: number) => {
    setLoading(true)
    try {
      const { value, offline } = await loadCached<Progress>(`/api/progress?weeks=${w}`, `coach.progress.v1.${w}`)
      setData({ p: value, offline })
      setError(null)
    } catch (e) {
      setError({
        signin: e instanceof SignInExpired,
        message: e instanceof SignInExpired ? 'Your Google sign-in expired.' : "Can't load your progress.",
      })
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load(weeks)
  }, [load, weeks])

  if (!data) {
    if (error) {
      return (
        <div className="pt-8">
          <Card>
            <h1 className="font-display text-[1.75rem]">No data</h1>
            <p className="mt-2 text-muted">{error.message}</p>
            {error.signin ? (
              <button type="button" onClick={() => goSignIn()} className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise">
                Sign in again
              </button>
            ) : null}
          </Card>
        </div>
      )
    }
    return (
      <div className="space-y-4 pt-2" aria-busy="true" aria-label="Loading progress">
        <div className="h-8 w-40 rounded bg-surface" />
        <div className="h-64 rounded-[20px] bg-surface" />
      </div>
    )
  }

  const { p, offline } = data
  const o = p.overview
  return (
    <div className="space-y-4 pt-2">
      <header>
        <h1 className="font-display text-[1.75rem] leading-tight">Progress</h1>
        <p className="text-muted">
          {dateRange(p.start, p.end)}
          {p.demo ? ' · demo data' : ''}
          {offline ? ' · offline copy' : ''}
        </p>
      </header>

      {/* One filter row above everything it scopes (dataviz: filters & time ranges). */}
      <div role="radiogroup" aria-label="Range" className="flex gap-2">
        {p.ranges.map((r) => (
          <button
            key={r}
            type="button"
            role="radio"
            aria-checked={weeks === r}
            onClick={() => setWeeks(r)}
            className={`h-12 flex-1 rounded-full border font-semibold ${weeks === r ? 'border-ink bg-ink text-night' : 'border-field-edge text-ink'}`}
          >
            {r} wk
          </button>
        ))}
      </div>

      <div className={`space-y-4 transition-opacity ${loading ? 'opacity-60' : ''}`}>
        {p.goal ? <GoalCard goal={p.goal} /> : null}

        <section aria-label="Last 7 days" className="grid grid-cols-2 gap-3">
          <Tile label="Running · 7 days" value={o.run_km.last_7d != null ? `${o.run_km.last_7d} km` : null} sub={avg(o.run_km.prior_avg, ' km')} />
          <Tile label="Runs · 7 days" value={num(o.runs.last_7d)} sub={avg(o.runs.prior_avg, '')} />
          <Tile label="Gym · 7 days" value={num(o.strength_sessions.last_7d)} sub={avg(o.strength_sessions.prior_avg, '')} />
          <Tile label="Training · 7 days" value={o.training_hours.last_7d != null ? `${o.training_hours.last_7d} h` : null} sub={avg(o.training_hours.prior_avg, ' h')} />
        </section>

        {p.load ? <LoadSection load={p.load} /> : null}

        <ColumnChart
          title="Weekly running distance"
          subtitle="km per week"
          labels={p.weekly_km.map((w) => w.week)}
          series={[{ key: 'km', label: 'Running', color: RUN, values: p.weekly_km.map((w) => w.km) }]}
          format={(v) => `${Number(v.toFixed(1))} km`}
          axisFormat={(v) => `${v}`}
        />

        {p.pace.length ? (
          <LineChart
            title="Pace trend"
            subtitle="min/km · faster is higher"
            dates={p.pace.map((x) => x.date)}
            series={[
              { key: 'run', label: 'Each run', color: MUTED, values: p.pace.map((x) => x.pace_s), kind: 'dots' },
              { key: 'median', label: '28-day median', color: RUN, values: p.pace.map((x) => x.median_s) },
            ]}
            invert
            ticksFor={paceTicks}
            format={paceLabel}
            endLabel="median"
          />
        ) : null}

        <ColumnChart
          title="Weekly training time"
          subtitle="hours per week"
          labels={p.training.map((w) => w.week)}
          series={[
            { key: 'run', label: 'Running', color: RUN, values: p.training.map((w) => w.run_h) },
            { key: 'strength', label: 'Gym', color: STRENGTH, values: p.training.map((w) => w.strength_h) },
          ]}
          format={(v) => `${Number(v.toFixed(1))} h`}
          axisFormat={(v) => `${v}`}
        />

        <ColumnChart
          title="Gym working sets"
          subtitle="sets per week"
          labels={p.strength.map((w) => w.week)}
          series={[{ key: 'sets', label: 'Working sets', color: STRENGTH, values: p.strength.map((w) => w.sets) }]}
          format={(v) => `${Math.round(v)} sets`}
          axisFormat={(v) => `${v}`}
        />

        <p className="label px-1 pt-2 text-muted">Recovery · against your own baseline</p>
        <LineChart
          title="HRV"
          subtitle={`7-day average, ms · ${o.hrv_status}`}
          dates={p.recovery.map((r) => r.date)}
          series={[{ key: 'hrv', label: 'HRV 7-day', color: INK, values: p.recovery.map((r) => r.hrv_7d) }]}
          band={{ low: p.recovery.map((r) => r.hrv_low), high: p.recovery.map((r) => r.hrv_high), label: 'Your normal range' }}
          format={(v) => `${Math.round(v)}`}
          minSpan={10}
          minStep={1}
          endLabel="hrv"
        />
        <LineChart
          title="Resting heart rate"
          subtitle="7-day average, bpm · lower is usually fresher"
          dates={p.recovery.map((r) => r.date)}
          series={[
            { key: 'rhr', label: 'Resting HR 7-day', color: INK, values: p.recovery.map((r) => r.rhr_7d) },
            { key: 'base', label: 'Your baseline', color: MUTED, values: p.recovery.map((r) => r.rhr_base) },
          ]}
          format={(v) => `${Math.round(v)}`}
          minSpan={8}
          minStep={1}
          endLabel="rhr"
        />
        <LineChart
          title="Sleep"
          subtitle="hours a night"
          dates={p.recovery.map((r) => r.date)}
          series={[
            { key: 'night', label: 'Each night', color: MUTED, values: p.recovery.map((r) => r.sleep_h), kind: 'dots' },
            { key: 'avg', label: '7-day average', color: INK, values: p.recovery.map((r) => r.sleep_7d) },
          ]}
          format={(v) => v.toFixed(1)}
          minSpan={3}
          minStep={0.5}
          endLabel="avg"
        />
        <p className="px-1 text-muted">
          These are descriptive trends, not injury predictions. Missing days stay blank rather than being guessed.
        </p>
      </div>
    </div>
  )
}

/** Training load: descriptive trends (docs/coaching-methodology.md), never targets or warnings. */
function LoadSection({ load }: { load: NonNullable<Progress['load']> }) {
  const s = load.summary
  const form =
    s.tsb == null ? null : s.tsb > 2 ? 'fresher than your usual' : s.tsb < -2 ? 'carrying more fatigue than usual' : 'about your usual'
  const change = s.ctl_change_7d
  return (
    <>
      <p className="label px-1 pt-2 text-muted">Training load · from Garmin's load per session</p>
      {s.status !== 'ok' ? (
        <Card>
          <Kicker>{s.status === 'insufficient_baseline' ? 'Building your baseline' : 'Some days have no data'}</Kicker>
          <Points items={s.reasons.map((text) => ({ tone: 'note' as const, text }))} />
        </Card>
      ) : null}
      <section aria-label="Training load now" className="grid grid-cols-2 gap-3">
        <Tile
          label="Form"
          value={s.tsb != null ? `${s.tsb > 0 ? '+' : ''}${s.tsb}` : null}
          sub={form ? `fitness − fatigue: ${form}` : null}
        />
        <Tile
          label="Load change"
          value={s.acwr != null ? `${s.acwr}×` : null}
          sub={s.acwr != null ? 'this week vs. the last 4' : 'shown after 12 weeks of data'}
        />
      </section>
      {load.series.length ? (
        <LineChart
          title="Fitness and fatigue"
          subtitle={`6-week and 1-week load averages${change != null ? ` · fitness ${change >= 0 ? '+' : ''}${change} this week` : ''}`}
          dates={load.series.map((d) => d.date)}
          series={[
            { key: 'ctl', label: 'Fitness (6-week)', color: INK, values: load.series.map((d) => d.ctl) },
            { key: 'atl', label: 'Fatigue (1-week)', color: MUTED, values: load.series.map((d) => d.atl) },
          ]}
          format={(v) => `${Math.round(v)}`}
          minSpan={20}
          minStep={1}
          endLabel="ctl"
        />
      ) : null}
      <p className="px-1 text-muted">
        These describe how your training has changed. They are not injury predictions or targets, and they don't
        know a hard gym day from an easy run of the same load.
      </p>
    </>
  )
}

function avg(value: number | null, unit: string): string | null {
  return value != null ? `avg ${value}${unit} / week before` : null
}

function Tile({ label, value, sub }: { label: string; value: string | null; sub: string | null }) {
  return (
    <div className="rounded-[20px] bg-surface p-4">
      <p className="label text-muted">{label}</p>
      <p className="mt-1 font-display text-[1.75rem] leading-none">{value ?? '–'}</p>
      {sub ? <p className="mt-1 text-muted">{sub}</p> : null}
    </div>
  )
}

function GoalCard({ goal }: { goal: NonNullable<Progress['goal']> }) {
  const share = goal.longest_km != null ? pct(goal.longest_km, goal.peak_km) : null
  return (
    <Card>
      <Kicker>Goal</Kicker>
      <p className="mt-1 font-semibold">{goal.name}</p>
      {goal.days_to_go != null ? (
        <p>
          <span className="font-display text-[3.5rem] leading-none">{goal.days_to_go}</span>
          <span className="text-muted"> days to go</span>
        </p>
      ) : null}
      {goal.peak_km ? (
        <div className="mt-3">
          <p>
            Longest run lately <span className="font-semibold num">{goal.longest_km ?? '–'} km</span>
            <span className="text-muted"> of the ~{goal.peak_km} km peak</span>
          </p>
          {share != null ? (
            <div
              className="mt-1 h-2 overflow-hidden rounded-full bg-raised"
              role="progressbar"
              aria-label="Long run toward the peak"
              aria-valuenow={Math.round(share)}
              aria-valuemin={0}
              aria-valuemax={100}
            >
              <div className="h-full rounded-full bg-run" style={{ width: `${share}%` }} />
            </div>
          ) : null}
        </div>
      ) : null}
      <Points items={goal.insights} />
    </Card>
  )
}
