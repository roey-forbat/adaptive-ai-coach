import { useCallback, useEffect, useState } from 'react'
import { goSignIn, loadCached, SignInExpired } from '../lib/api'
import { paceLabel, paceTicks } from '../lib/chart'
import { dateRange, dayLabel, num, pct } from '../lib/format'
import type { Progress, RaceForecast } from '../lib/types'
import { Card, Fold, Kicker, Points, Section, Stat } from '../components/ui'
import { SceneSkeleton } from '../components/Horizon'
import { ProgressScene } from '../components/Scenes'
import ExerciseProgress from '../components/ExerciseProgress'
import YearMap from '../components/YearMap'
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
            <p className="mt-2 text-soft">{error.message}</p>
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
      <SceneSkeleton label="Loading progress" />
    )
  }

  const { p, offline } = data
  const o = p.overview
  return (
    <div className="space-y-8">
      <ProgressScene p={p} line={`${dateRange(p.start, p.end)}${p.demo ? ', demo data' : ''}${offline ? ', offline copy' : ''}`} />
      {p.goal ? <GoalSection goal={p.goal} /> : null}
      <RaceSection f={p.fitness} />

      <Section title="Last 7 days">
        <div className="grid grid-cols-2 gap-x-3 gap-y-5">
          <Stat value={o.run_km.last_7d != null ? `${o.run_km.last_7d} km` : null} label="Running" sub={avg(o.run_km.prior_avg, ' km')} />
          <Stat value={num(o.runs.last_7d)} label="Runs" sub={avg(o.runs.prior_avg, '')} />
          <Stat value={num(o.strength_sessions.last_7d)} label="Gym sessions" sub={avg(o.strength_sessions.prior_avg, '')} />
          <Stat value={o.training_hours.last_7d != null ? `${o.training_hours.last_7d} h` : null} label="Training" sub={avg(o.training_hours.prior_avg, ' h')} />
        </div>
      </Section>

      <div>
        <h2 className="mb-3 text-[1.375rem] leading-tight font-semibold">Trends</h2>
        {/* One filter row above everything it scopes (dataviz: filters & time ranges). */}
        <div role="radiogroup" aria-label="Range" className="flex gap-2">
          {p.ranges.map((r) => (
            <button
              key={r}
              type="button"
              role="radio"
              aria-checked={weeks === r}
              onClick={() => setWeeks(r)}
              className={`h-12 flex-1 rounded-full font-semibold ${weeks === r ? 'bg-ink text-night' : 'bg-raised text-ink'}`}
            >
              {r} weeks
            </button>
          ))}
        </div>
      </div>

      <div className={`space-y-10 transition-opacity ${loading ? 'opacity-60' : ''}`}>
        {p.fitness.trend.some((t) => t.predicted_s != null) ? (
          <LineChart
            title={`Predicted ${p.fitness.race.distance_km} km time`}
            subtitle="Week by week, from your best recent run. Higher is faster."
            dates={p.fitness.trend.map((t) => t.date)}
            series={[
              { key: 'pred', label: 'Prediction', color: RUN, values: p.fitness.trend.map((t) => t.predicted_s) },
              ...(p.fitness.race.goal_s != null
                ? [{ key: 'goal', label: 'Goal', color: MUTED, values: p.fitness.trend.map(() => p.fitness.race.goal_s) }]
                : []),
            ]}
            invert
            format={clockLabel}
            axisFormat={(v) => clockLabel(v).replace(/:00$/, '').replace(/^(\d+:\d\d):\d\d$/, '$1')}
            ticksFor={minuteTicks}
            minSpan={240}
            endLabel="pred"
          />
        ) : null}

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
            subtitle="Minutes per km. Higher is faster."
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
        {p.exercises?.length ? <ExerciseProgress items={p.exercises} /> : null}

        {p.year ? <YearMap y={p.year} /> : null}

        <h2 className="text-[1.375rem] leading-tight font-semibold">Recovery, against your own baseline</h2>
        <LineChart
          title="HRV"
          subtitle={`7-day average in ms: ${o.hrv_status}`}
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
          subtitle="7-day average, bpm. Lower is usually fresher."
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
        <p className="text-soft">
          These are descriptive trends, not injury predictions. Missing days stay blank rather than being guessed.
        </p>
      </div>
    </div>
  )
}

/** Race-time ticks on whole minutes (1, 2 or 5 minute steps), e.g. 1:46, 1:48, 1:50. */
function minuteTicks(lo: number, hi: number): number[] {
  const span = hi - lo
  const step = span > 1200 ? 300 : span > 480 ? 120 : 60
  const out: number[] = []
  for (let v = Math.floor(lo / step) * step; v <= Math.ceil(hi / step) * step; v += step) out.push(v)
  return out
}

function clockLabel(seconds: number): string {
  const s = Math.round(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const sec = s % 60
  return h ? `${h}:${String(m).padStart(2, '0')}:${String(sec).padStart(2, '0')}` : `${m}:${String(sec).padStart(2, '0')}`
}

/** Race prediction from your own runs (Daniels' VDOT): an estimate, labelled as such. */
function RaceSection({ f }: { f: Progress['fitness'] }) {
  const r = f.race
  const lower = f.status === 'lower_bound'
  return (
    <Section title="Race prediction">
      {r.predicted ? (
        <p>
          {r.predicted}
          {lower ? ' or faster: it comes from training runs, not a race.' : ', estimated from your test run.'}
          {f.basis ? (
            <span className="text-soft">
              {' '}
              Based on your {f.basis.km} km in {f.basis.time} ({f.basis.pace} per km) on {dayLabel(f.basis.date)}. Fitness (VDOT){' '}
              {f.vdot}
              {r.goal_vdot ? `; the goal needs ${r.goal_vdot}` : ''}.
            </span>
          ) : null}
        </p>
      ) : (
        <p className="text-soft">No prediction yet.</p>
      )}
      <Points items={f.reasons.map((text) => ({ tone: 'note' as const, text }))} />
      <p className="mt-3 text-soft">
        An estimate on a good day, not a promise: heat, hills, pacing and your long-run base all change the real result.
      </p>
      {f.zones.length ? (
        <Fold title="Your paces from this fitness">
          <table className="w-full">
            <tbody>
              {f.zones.map((z) => (
                <tr key={z.name} className="border-t border-hairline first:border-0">
                  <td className="py-2">{z.name}</td>
                  <td className="py-2 text-right num">
                    {z.fast} to {z.slow} /km
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Fold>
      ) : null}
      {f.equivalents.length ? (
        <Fold title="The same fitness at other distances">
          <table className="w-full">
            <tbody>
              {f.equivalents.map((e) => (
                <tr key={e.name} className="border-t border-hairline first:border-0">
                  <td className="py-2">{e.name}</td>
                  <td className="py-2 text-right num">{e.time}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </Fold>
      ) : null}
    </Section>
  )
}

function signed(v: number | null): string | null {
  return v == null ? null : `${v > 0 ? '+' : ''}${v}`
}

/** v3-7: form on race morning if the plan is followed. A description, not a prediction. */
function RaceMorning({ f }: { f: RaceForecast }) {
  return (
    <div>
      <Kicker>Race morning, if you follow the plan</Kicker>
      <p className="text-soft">
        {f.race}, {dayLabel(f.date)}, in {f.days} days
      </p>
      <div className="mt-3 grid grid-cols-2 gap-3">
        <Stat value={signed(f.race_morning.tsb)} label="Form" sub={`today ${signed(f.now.tsb) ?? '–'}`} />
        <Stat
          value={f.race_morning.ctl != null ? String(f.race_morning.ctl) : null}
          label="Fitness (6-week)"
          sub={`today ${f.now.ctl ?? '–'}`}
        />
      </div>
      <p className="mt-3 text-soft">
        From your own typical load per km and per gym session. Positive form means fresher than usual. Not a race-time
        prediction, and no reason to change the plan.
      </p>
      {f.notes.length ? <Points items={f.notes.map((text) => ({ tone: 'note' as const, text }))} /> : null}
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
      <Section title="Training load">
        <p className="text-soft">From Garmin's load per session.</p>
        {s.status !== 'ok' ? (
          <>
            <p className="mt-2 font-semibold">
              {s.status === 'insufficient_baseline' ? 'Building your baseline' : 'Some days have no data'}
            </p>
            <Points items={s.reasons.map((text) => ({ tone: 'note' as const, text }))} />
          </>
        ) : null}
        <div className="mt-3 grid grid-cols-2 gap-3">
          <Stat
            value={signed(s.tsb)}
            label="Form"
            sub={form ? `fitness minus fatigue: ${form}` : null}
          />
          <Stat
            value={s.acwr != null ? `${s.acwr}×` : null}
            label="Load change"
            sub={s.acwr != null ? 'this week against the last 4' : 'shown after 12 weeks of data'}
          />
        </div>
      </Section>
      {load.race_forecast ? <RaceMorning f={load.race_forecast} /> : null}
      {load.series.length ? (
        <LineChart
          title="Fitness and fatigue"
          subtitle={`6-week and 1-week load averages${change != null ? `, fitness ${change >= 0 ? '+' : ''}${change} this week` : ''}`}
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
      <p className="text-soft">
        These describe how your training has changed. They are not injury predictions or targets, and they don't
        know a hard gym day from an easy run of the same load.
      </p>
    </>
  )
}

function avg(value: number | null, unit: string): string | null {
  return value != null ? `usually ${value}${unit}` : null
}

function GoalSection({ goal }: { goal: NonNullable<Progress['goal']> }) {
  const share = goal.longest_km != null ? pct(goal.longest_km, goal.peak_km) : null
  return (
    <Section title="Your goal">
      <p>
        {goal.name}
        {goal.days_to_go != null ? <span className="text-soft num">, {goal.days_to_go} days to go</span> : null}
      </p>
      {goal.peak_km ? (
        <div className="mt-3">
          <p>
            Longest run lately <span className="font-semibold num">{goal.longest_km ?? '–'} km</span>
            <span className="text-soft"> of the ~{goal.peak_km} km peak</span>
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
    </Section>
  )
}
