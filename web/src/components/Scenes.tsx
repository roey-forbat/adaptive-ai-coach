import type { ReactNode } from 'react'
import { dayLabel, km } from '../lib/format'
import { filled, peaks, planRidge, rangeRidge, terrain, weekAt, weekHeights } from '../lib/horizon'
import { clock } from '../lib/run'
import { paceLabel } from '../lib/chart'
import type { CoachData, Plan, Progress, RunDetail } from '../lib/types'
import { weeksOf } from '../lib/year'
import { NIGHT, Scene, ScreenHead, type SkyName } from './Horizon'

type Loaded = Extract<Plan, { available: true }>

const DAY = 86_400_000

/** Plan: the weeks as one mountain range (by their km); the sun stands over the week you're in. */
export function PlanScene({ p, action }: { p: Loaded; action?: ReactNode }) {
  const weeks = p.program.blocks.flatMap((b) => b.weeks)
  const now = weeks.findIndex((w) => w.state === 'current')
  const past = weeks.length > 0 && weeks.every((w) => w.state === 'past')
  const at = now >= 0 ? weekAt(now, weeks.length) : past ? 1 : 0
  const days = Math.round((Date.parse(p.race.date) - Date.parse(p.today)) / DAY)
  const title = days > 1 ? `${days} days to go` : days === 1 ? 'Race tomorrow' : days === 0 ? 'Race day' : 'Race done'
  const goal = p.race.goal_time
    ? ` Goal: ${p.race.goal_time}${p.race.goal_pace ? `, ${p.race.goal_pace.replace(' /km', ' per km')}` : ''}.`
    : ''
  return (
    <div>
      <Scene
        compact
        sky="dawn"
        sunX={at}
        title={title}
        sub={`${p.race.name}, ${dayLabel(p.race.date)}.${goal}`}
        top={
          <ScreenHead name="Plan" line={p.week ? `Week ${p.week.number} of ${p.week.of}, ${p.week.phase.toLowerCase()}` : null}>
            {action}
          </ScreenHead>
        }
        describe={`The ${weeks.length} weeks of the plan as a mountain range: the higher, the more running. The sun is over ${now >= 0 ? `week ${weeks[now]!.week}` : 'the plan'}.`}
        art={weeks.length ? <path d={filled(planRidge(weeks.map((w) => w.total_km)))} fill={NIGHT} /> : null}
      />
      {now >= 0 ? (
        <div aria-hidden className="relative -mx-4 -mt-2 h-6 text-[0.8125rem] leading-6">
          {now > 3 ? <span className="absolute left-4 text-soft">Week 1</span> : null}
          <span
            className="absolute -translate-x-1/2 rounded-full bg-ink px-2 font-semibold whitespace-nowrap text-night"
            style={{ left: `clamp(3rem, ${at * 100}%, calc(100% - 3rem))` }}
          >
            This week
          </span>
          {now < weeks.length - 4 ? <span className="absolute right-4 text-soft">Race</span> : null}
        </div>
      ) : null}
    </div>
  )
}

/** Progress: the training of the last 12 months, week by week, as one mountain range. */
export function ProgressScene({ p, line }: { p: Progress; line: ReactNode }) {
  const r = p.fitness.race
  const lower = p.fitness.status === 'lower_bound'
  const minutes = p.year
    ? weeksOf(p.year).map((w) => (w.every((c) => c.state === 'none') ? null : w.reduce((a, c) => a + (c.day?.minutes ?? 0), 0)))
    : []
  const gap = r.predicted_s != null && r.goal_s != null ? r.predicted_s - r.goal_s : null
  const goal =
    gap == null
      ? ''
      : gap <= 0
        ? `, ${clock(-gap)} faster than your ${r.goal} goal`
        : `. Your goal is ${r.goal}, ${clock(gap)} to find`
  return (
    <div>
      <Scene
        compact
        sky="blue"
        title={r.predicted ? r.predicted : p.year ? `${p.year.hours} hours` : 'Progress'}
        sub={r.predicted ? `${lower ? 'Or faster, predicted' : 'Predicted'} for ${r.name}${goal}.` : 'of training in the last 12 months. No race prediction yet.'}
        top={<ScreenHead name="Progress" line={line} />}
        describe="A mountain range: your training minutes, week by week, over the last 12 months."
        art={minutes.length ? <path d={filled(rangeRidge(minutes))} fill={NIGHT} /> : null}
      />
      {p.year ? (
        <p className="-mt-1 text-soft">
          The mountains are your last 12 months: {p.year.hours} hours on {p.year.training_days} days.
        </p>
      ) : null}
    </div>
  )
}

const MOOD: Record<'good' | 'note' | 'warn', { sky: SkyName; title: string }> = {
  good: { sky: 'day', title: 'On track' },
  note: { sky: 'dawn', title: 'Getting there' },
  warn: { sky: 'cloud', title: 'Take a look' },
}

/** Coach: this week. Solid hills are done, the dotted line is what was planned. */
export function CoachScene({ d, offline }: { d: CoachData; offline: boolean }) {
  const r = d.this_week
  const days = d.days ?? []
  const heights = weekHeights(days)
  const mood = r ? MOOD[r.tone] : { sky: 'dawn' as const, title: 'Your coach' }
  const line = [r ? `Week ${r.week} of ${r.of}, ${r.phase.toLowerCase()}` : null, offline ? 'offline copy' : null].filter(Boolean).join(', ')
  const done = days.filter((x) => x.status === 'done' && x.family).length
  return (
    <div>
      <Scene
        compact
        sky={mood.sky}
        title={mood.title}
        sub={r ? r.headline : "Rules, not AI: every suggestion comes with its reason."}
        top={<ScreenHead name="Coach" line={line || null} />}
        describe={days.length ? `Your week as hills: ${done} done, the dotted line is the plan.` : 'A plain horizon.'}
        art={
          <>
            {days.length ? (
              <path
                d={peaks(heights)}
                fill="none"
                stroke={mood.sky === 'day' ? '#f1f5f9' : '#a9b6ce'}
                strokeWidth="2"
                strokeDasharray="3 6"
                vectorEffect="non-scaling-stroke"
              />
            ) : null}
            <path d={filled(days.length ? peaks(days.map((x, i) => (x.status === 'done' ? heights[i]! : 14))) : rangeRidge([1]))} fill={NIGHT} />
          </>
        }
      />
      {days.length ? (
        <ol aria-hidden className="relative -mx-4 -mt-2 grid text-center text-[0.8125rem] leading-6" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
          {days.map((x) => (
            <li key={x.date}>
              <span className={x.date === d.today ? 'rounded-full bg-ink px-2 font-semibold text-night' : 'text-soft'}>
                {dayLabel(x.date).slice(0, 3)}
              </span>
            </li>
          ))}
        </ol>
      ) : null}
    </div>
  )
}

/** One run: its real ground, from the watch's altitude. */
export function RunScene({ r, back }: { r: RunDetail; back: ReactNode }) {
  const ground = terrain(r.series)
  const facts = [
    `${clock(r.time_s)} at ${paceLabel(r.time_s / (r.distance_m / 1000))} per km`,
    r.avg_hr != null ? `average heart rate ${r.avg_hr}` : null,
    r.climb_m != null ? `${r.climb_m} m climbed` : null,
  ].filter(Boolean)
  return (
    <Scene
      compact
      sky="day"
      title={km(r.distance_m / 1000) ?? 'Run'}
      sub={`${facts.join(', ')}.`}
      top={
        <>
          {back}
          <ScreenHead name={r.name ?? 'Run'} line={`${dayLabel(r.date)}, ${r.time}`} />
        </>
      }
      describe={ground ? 'The real ground of this run, from the altitude your watch recorded.' : 'A plain horizon: this run has no altitude.'}
      art={<path d={filled(ground ?? rangeRidge([1]))} fill={NIGHT} />}
    />
  )
}
