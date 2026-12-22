import { useState, type KeyboardEvent, type PointerEvent } from 'react'
import { dayLabel } from '../lib/format'
import type { YearView } from '../lib/types'
import { describe, level, monthLabels, monthName, weeksOf, type Cell } from '../lib/year'
import { Card, Kicker } from './ui'

// One hue, dark to light: more minutes is brighter. Neutral on purpose, because blue and
// pink mean running and gym everywhere else (DESIGN.md).
const STEPS = ['#3b4a70', '#6478a3', '#9cadd0', '#e3eaf6'] as const
const REST = 'var(--color-raised)'
const PITCH = 12
const SIZE = 10
const TOP = 16

/** v3-8c: every day of the last 12 months, in two half-year rows so it fits a phone. */
export default function YearMap({ y }: { y: YearView }) {
  const weeks = weeksOf(y)
  const cells = weeks.flat()
  const [active, setActive] = useState<number | null>(null)
  const half = Math.ceil(weeks.length / 2)
  const c = active != null ? cells[active] : undefined

  const onKey = (e: KeyboardEvent) => {
    const step = { ArrowLeft: -7, ArrowRight: 7, ArrowUp: -1, ArrowDown: 1 }[e.key]
    if (step == null) return
    e.preventDefault()
    setActive((a) => (a == null ? cells.length - 1 : Math.max(0, Math.min(cells.length - 1, a + step))))
  }

  return (
    <Card>
      <Kicker>Your last 12 months</Kicker>
      <p className="mt-1">
        <span className="font-display text-[1.75rem] leading-none num">{y.training_days}</span> training days ·{' '}
        <span className="font-display text-[1.75rem] leading-none num">{y.hours}</span> hours
      </p>
      {y.data_from && y.data_from > y.start ? (
        <p className="mt-1 text-muted">Your data starts on {dayLabel(y.data_from)}.</p>
      ) : null}
      <div
        tabIndex={0}
        role="group"
        aria-label="Training minutes per day. Use the arrow keys to read a day."
        onKeyDown={onKey}
        className="mt-3 space-y-2 rounded-[8px] focus-visible:outline-2"
      >
        <Half weeks={weeks.slice(0, half)} columns={half} offset={0} active={active} onPick={setActive} />
        <Half weeks={weeks.slice(half)} columns={half} offset={half * 7} active={active} onPick={setActive} />
      </div>
      <p className="mt-2 min-h-12" aria-live="polite">
        {c ? (
          <>
            <span className="font-semibold">{dayLabel(c.date)}</span> <span className="text-muted">{describe(c)}</span>
          </>
        ) : (
          <span className="text-muted">Tap a day to see it.</span>
        )}
      </p>
      <ul className="flex flex-wrap gap-x-3 gap-y-1 text-muted">
        <Key fill="none" label="No data" />
        <Key fill={REST} label="No workout" />
        {['under 30 min', '30–59', '60–89', '90+'].map((label, i) => (
          <Key key={label} fill={STEPS[i]!} label={label} />
        ))}
      </ul>
      {y.months.length ? (
        <details className="mt-2">
          <summary className="inline-flex min-h-12 cursor-pointer items-center text-muted underline underline-offset-4">
            Show months
          </summary>
          <table className="w-full">
            <thead className="label text-muted">
              <tr>
                <th scope="col" className="py-1 text-left font-normal">Month</th>
                <th scope="col" className="py-1 text-right font-normal">Training days</th>
                <th scope="col" className="py-1 text-right font-normal">Hours</th>
              </tr>
            </thead>
            <tbody>
              {[...y.months].reverse().map((m) => (
                <tr key={m.month} className="border-t border-hairline">
                  <td className="py-1.5">
                    {monthName(m.month)} {m.month.slice(0, 4)}
                  </td>
                  <td className="py-1.5 text-right num">{m.days}</td>
                  <td className="py-1.5 text-right num">{(m.minutes / 60).toFixed(1)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </details>
      ) : null}
    </Card>
  )
}

function Key({ fill, label }: { fill: string; label: string }) {
  return (
    <li className="flex items-center gap-1.5">
      <svg width="12" height="12" aria-hidden>
        <rect x="1" y="1" width="10" height="10" rx="2" fill={fill} stroke={fill === 'none' ? 'var(--color-hairline)' : 'none'} />
      </svg>
      {label}
    </li>
  )
}

function Half({
  weeks,
  columns,
  offset,
  active,
  onPick,
}: {
  weeks: Cell[][]
  columns: number
  offset: number
  active: number | null
  onPick: (i: number) => void
}) {
  const width = columns * PITCH
  const height = TOP + 7 * PITCH
  // The whole plot is the target: a finger is bigger than a day, so the nearest day wins.
  const onPointer = (e: PointerEvent<SVGSVGElement>) => {
    const r = e.currentTarget.getBoundingClientRect()
    const col = Math.max(0, Math.min(weeks.length - 1, Math.floor(((e.clientX - r.left) / r.width) * columns)))
    const row = Math.floor((((e.clientY - r.top) / r.height) * height - TOP) / PITCH)
    onPick(offset + col * 7 + Math.max(0, Math.min((weeks[col]?.length ?? 1) - 1, row)))
  }
  return (
    <svg viewBox={`0 0 ${width} ${height}`} className="block w-full" aria-hidden onPointerDown={onPointer} onPointerMove={(e) => e.pointerType === 'mouse' && onPointer(e)}>
      {monthLabels(weeks).map((m) => (
        <text key={m.col} x={Math.min(m.col * PITCH, width - 20)} y={10} fontSize="10" fill="var(--color-muted)">
          {m.text}
        </text>
      ))}
      {weeks.map((w, col) =>
        w.map((c, row) => {
          const i = offset + col * 7 + row
          const fill = c.state === 'none' ? 'none' : c.day ? STEPS[level(c.day.minutes)] : REST
          return (
            <rect
              key={c.date}
              x={col * PITCH + 1}
              y={TOP + row * PITCH + 1}
              width={SIZE}
              height={SIZE}
              rx="2"
              fill={fill}
              stroke={i === active ? 'var(--color-ink)' : c.state === 'none' ? 'var(--color-hairline)' : 'none'}
              strokeWidth={i === active ? 2 : 1}
            />
          )
        }),
      )}
    </svg>
  )
}
