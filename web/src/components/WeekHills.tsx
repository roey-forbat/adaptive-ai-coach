import { weekHill } from '../lib/horizon'
import { dayLabel, km } from '../lib/format'
import type { Today, WeekDay } from '../lib/types'

const COLOR = { run: 'var(--color-run)', strength: 'var(--color-strength)', other: 'var(--color-muted)' } as const
const WHAT = { run: 'run', strength: 'gym', other: 'cross-training' } as const

function shape(d: WeekDay, longest: number): string {
  if (d.family === 'strength') return 'M7 64V43q0-5 5-5H38q5 0 5 5V64Z'
  if (d.family === null) return 'M7 64V61H43V64Z'
  const t = 64 - (d.family === 'other' ? 20 : weekHill(d.km, longest))
  return `M3 64C13 64 14 ${t} 25 ${t}S37 64 47 64Z`
}

function words(d: WeekDay): string {
  const what = d.family ? [WHAT[d.family], km(d.km)].filter(Boolean).join(' ') : 'rest'
  const how = d.status === 'done' ? ', done' : d.status === 'missed' ? ', missed' : d.status === 'today' ? ', today' : ''
  return `${dayLabel(d.date)}: ${what}${how}`
}

/**
 * The week as small hills: solid is done or today, faded is still to
 * come, an outline was missed.
 */
export default function WeekHills({ week, today }: { week: NonNullable<Today['week']>; today: string }) {
  const days = week.days ?? []
  if (!days.length) return null
  const longest = Math.max(0, ...days.map((d) => d.km ?? 0))
  const missed = days.filter((d) => d.status === 'missed').length
  return (
    <section aria-label="This week">
      <ol className="grid border-b border-[#2b3658]" style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}>
        {days.map((d) => {
          const color = d.family ? COLOR[d.family] : '#3a4668'
          const gone = d.status === 'missed'
          return (
            <li key={d.date}>
              <span className="sr-only">{words(d)}</span>
              <svg aria-hidden viewBox="0 0 50 64" preserveAspectRatio="none" className="block h-16 w-full">
                <path
                  d={shape(d, longest)}
                  fill={gone ? 'none' : color}
                  fillOpacity={d.status === 'upcoming' ? 0.42 : 1}
                  stroke={gone ? color : 'none'}
                  strokeWidth="1.5"
                  strokeDasharray="3 3"
                  vectorEffect="non-scaling-stroke"
                />
              </svg>
            </li>
          )
        })}
      </ol>
      <div
        aria-hidden
        className="mt-1.5 grid text-center text-[0.8125rem] leading-[1.4]"
        style={{ gridTemplateColumns: `repeat(${days.length}, minmax(0, 1fr))` }}
      >
        {days.map((d) => (
          <span
            key={d.date}
            className={d.date === today ? 'mx-1 rounded-full bg-ink font-semibold text-night' : 'font-medium text-soft'}
          >
            {dayLabel(d.date).slice(0, 3)}
          </span>
        ))}
      </div>
      {week.target_km != null && week.done_km != null ? (
        <p className="mt-2 text-soft num">
          {Number(week.done_km.toFixed(1))} of {km(week.target_km)} this week
          {missed ? `, ${missed} ${missed === 1 ? 'session' : 'sessions'} missed` : ''}
        </p>
      ) : null}
    </section>
  )
}
