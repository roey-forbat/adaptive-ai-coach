// Hand-built SVG charts (no chart library). Mark specs follow the dataviz rules:
// columns <= 24px with a 4px rounded top and a 2px surface gap, 2px lines, >= 8px dots
// with a 2px surface ring, hairline solid gridlines, one y-axis, text in text colours,
// a legend for 2+ series, a tooltip on touch / hover / keyboard, and a table view.
import { useEffect, useId, useRef, useState, type KeyboardEvent, type PointerEvent, type ReactNode } from 'react'
import { columnPath, dayNumber, extent, linear, linePath, nearestIndex, niceTicks, shortDate, widen } from '../lib/chart'

const SURFACE = 'var(--color-night)' // charts sit on the night ground (DESIGN.md, "Horizon")
const GRID = 'rgb(255 255 255 / 0.08)'
const TEXT = 'var(--color-muted)'
const H = 190
const M = { top: 14, right: 14, bottom: 24, left: 40 }

export type Series = {
  key: string
  label: string
  color: string
  values: (number | null)[]
  kind?: 'line' | 'dots'
}

type LegendItem = { label: string; color: string; kind: 'line' | 'dot' | 'rect' | 'band' }

function useWidth<T extends HTMLElement>(): [React.RefObject<T | null>, number] {
  const ref = useRef<T>(null)
  const [w, setW] = useState(0)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const ro = new ResizeObserver(([e]) => setW(Math.floor(e?.contentRect.width ?? 0)))
    ro.observe(el)
    return () => ro.disconnect()
  }, [])
  return [ref, w]
}

function Legend({ items }: { items: LegendItem[] }) {
  if (items.length < 2) return null
  return (
    <ul className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-muted">
      {items.map((it) => (
        <li key={it.label} className="flex items-center gap-2">
          <svg width="16" height="12" aria-hidden>
            {it.kind === 'line' ? <line x1="0" x2="16" y1="6" y2="6" stroke={it.color} strokeWidth="2" strokeLinecap="round" /> : null}
            {it.kind === 'dot' ? <circle cx="8" cy="6" r="4" fill={it.color} /> : null}
            {it.kind === 'rect' ? <rect x="2" y="1" width="12" height="10" rx="2" fill={it.color} /> : null}
            {it.kind === 'band' ? <rect x="0" y="1" width="16" height="10" rx="2" fill="rgb(241 245 249 / 0.12)" /> : null}
          </svg>
          {it.label}
        </li>
      ))}
    </ul>
  )
}

function TableView({ headers, rows }: { headers: string[]; rows: (string | number)[][] }) {
  return (
    <details className="mt-2">
      <summary className="inline-flex min-h-12 cursor-pointer items-center text-muted underline underline-offset-4">Show table</summary>
      <div className="max-h-64 overflow-auto">
        <table className="w-full text-left">
          <thead className="label text-muted">
            <tr>
              {headers.map((h, i) => (
                <th key={h} className={`py-1 ${i ? 'text-right' : ''}`}>{h}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i} className="border-t border-hairline">
                {r.map((cell, j) => (
                  <td key={j} className={`py-1.5 ${j ? 'text-right num' : ''}`}>{cell}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  )
}

type Readout = { title: string; rows: { label: string; color: string; value: string; kind: LegendItem['kind'] }[] }

/** Shared frame: title, legend, the plot, a tooltip, keyboard access and the table view. */
function Frame({
  title,
  subtitle,
  legend,
  count,
  readout,
  table,
  summary,
  children,
}: {
  title: string
  subtitle?: string
  legend: LegendItem[]
  count: number
  readout: (i: number) => Readout
  table: { headers: string[]; rows: (string | number)[][] } | null
  summary: string
  children: (args: {
    width: number
    active: number | null
    pick: (x: number, xs: number[]) => void
    tip: (x: number) => void
    clear: () => void
  }) => ReactNode
}) {
  const [box, width] = useWidth<HTMLDivElement>()
  const [active, setActive] = useState<number | null>(null)
  const [tipX, setTipX] = useState(0)
  const labelId = useId()

  const onKey = (e: KeyboardEvent) => {
    if (!count) return
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      const dir = e.key === 'ArrowRight' ? 1 : -1
      setActive((a) => Math.max(0, Math.min(count - 1, (a ?? (dir > 0 ? -1 : count)) + dir)))
    } else if (e.key === 'Escape') setActive(null)
  }

  const r = active != null ? readout(active) : null
  return (
    <figure aria-labelledby={labelId}>
      <figcaption id={labelId}>
        <span className="text-[1.125rem] font-semibold">{title}</span>
        {subtitle ? <span className="block text-soft">{subtitle}</span> : null}
      </figcaption>
      <Legend items={legend} />
      <div
        ref={box}
        className="relative mt-3 rounded-[8px] focus-visible:outline-2"
        tabIndex={0}
        role="group"
        aria-label={`${summary} Use the arrow keys to read values.`}
        onKeyDown={onKey}
        onBlur={() => setActive(null)}
      >
        {width > 0
          ? children({
              width,
              active,
              pick: (x, xs) => setActive(nearestIndex(xs, x)),
              tip: setTipX,
              clear: () => setActive(null),
            })
          : <div style={{ height: H }} />}
        {r ? (
          <div
            className="pointer-events-none absolute top-0 z-10 min-w-36 rounded-[14px] border border-hairline bg-raised px-3 py-2"
            style={{ left: Math.max(0, Math.min(tipX - 72, width - 160)) }}
          >
            <p className="text-muted">{r.title}</p>
            {r.rows.map((row) => (
              <p key={row.label} className="flex items-center gap-2">
                <svg width="12" height="10" aria-hidden>
                  {row.kind === 'dot' ? <circle cx="6" cy="5" r="4" fill={row.color} /> : <line x1="0" x2="12" y1="5" y2="5" stroke={row.color} strokeWidth="3" strokeLinecap="round" />}
                </svg>
                <span className="font-semibold num">{row.value}</span>
                <span className="text-muted">{row.label}</span>
              </p>
            ))}
          </div>
        ) : null}
        <p className="sr-only" aria-live="polite">
          {r ? `${r.title}: ${r.rows.map((x) => `${x.label} ${x.value}`).join(', ')}` : ''}
        </p>
      </div>
      {table ? <TableView headers={table.headers} rows={table.rows} /> : null}
    </figure>
  )
}

function YAxis({ ticks, y, width, format }: { ticks: number[]; y: (v: number) => number; width: number; format: (v: number) => string }) {
  return (
    <g>
      {ticks.map((t) => (
        <g key={t}>
          <line x1={M.left} x2={width - M.right} y1={y(t)} y2={y(t)} stroke={GRID} strokeWidth="1" />
          <text x={M.left - 6} y={y(t)} dy="0.32em" textAnchor="end" fill={TEXT} fontSize="12" className="num">
            {format(t)}
          </text>
        </g>
      ))}
    </g>
  )
}

function XLabels({ positions, labels, every }: { positions: number[]; labels: string[]; every: number }) {
  return (
    <g>
      {/* Counted back from the latest week, so it is always labelled and never crowded. */}
      {positions.map((x, i) =>
        (positions.length - 1 - i) % every === 0 ? (
          <text key={i} x={x} y={H - 6} textAnchor="middle" fill={TEXT} fontSize="12">
            {labels[i]}
          </text>
        ) : null,
      )}
    </g>
  )
}

/** Columns per week; stacked when there is more than one series. */
export function ColumnChart({
  title,
  subtitle,
  labels,
  series,
  format,
  axisFormat = format,
}: {
  title: string
  subtitle?: string
  labels: string[] // ISO dates (week starts)
  series: Series[]
  format: (v: number) => string
  axisFormat?: (v: number) => string
}) {
  const totals = labels.map((_, i) => series.reduce((s, se) => s + (se.values[i] ?? 0), 0))
  const ticks = niceTicks(0, Math.max(1, ...totals), 4)
  const top = ticks[ticks.length - 1] ?? 1
  const legend: LegendItem[] = series.map((s) => ({ label: s.label, color: s.color, kind: 'rect' }))
  const last = totals.length - 1
  return (
    <Frame
      title={title}
      subtitle={subtitle}
      legend={legend}
      count={labels.length}
      summary={`${title}. Latest week: ${format(totals[last] ?? 0)}.`}
      readout={(i) => ({
        title: `Week of ${shortDate(labels[i] ?? '')}`,
        rows: series.map((s) => ({ label: s.label, color: s.color, value: format(s.values[i] ?? 0), kind: 'line' as const })),
      })}
      table={{
        headers: ['Week', ...series.map((s) => s.label)],
        rows: labels.map((l, i) => [shortDate(l), ...series.map((s) => format(s.values[i] ?? 0))]),
      }}
    >
      {({ width, active, pick, tip, clear }) => {
        const y = linear([0, top], [H - M.bottom, M.top])
        const band = (width - M.left - M.right) / Math.max(1, labels.length)
        const barW = Math.min(24, Math.max(6, band - 8))
        const centers = labels.map((_, i) => M.left + band * i + band / 2)
        const onMove = (e: PointerEvent<SVGRectElement>) => {
          const rect = e.currentTarget.getBoundingClientRect()
          const x = e.clientX - rect.left + M.left
          pick(x, centers)
          tip(x)
        }
        return (
          <svg width={width} height={H} role="img" aria-hidden>
            <YAxis ticks={ticks} y={y} width={width} format={axisFormat} />
            {labels.map((_, i) => {
              let base = H - M.bottom
              const x = (centers[i] ?? 0) - barW / 2
              const stacked = series.filter((s) => (s.values[i] ?? 0) > 0)
              return (
                <g key={i} opacity={active == null || active === i ? 1 : 0.55}>
                  {stacked.map((s, k) => {
                    const v = s.values[i] ?? 0
                    const h = H - M.bottom - y(v) // this part's own height
                    const gap = k > 0 ? 2 : 0 // 2px surface gap between stacked parts
                    const topPart = k === stacked.length - 1
                    const d = topPart
                      ? columnPath(x, base - h, barW, h - gap)
                      : `M${x},${base}V${base - h + gap}H${x + barW}V${base}Z`
                    base -= h
                    return <path key={s.key} d={d} fill={s.color} />
                  })}
                </g>
              )
            })}
            {totals[last] ? (
              <text x={centers[last]} y={y(totals[last] ?? 0) - 6} textAnchor="middle" fill="var(--color-ink)" fontSize="13" fontWeight="600" className="num">
                {format(totals[last] ?? 0)}
              </text>
            ) : null}
            <XLabels positions={centers} labels={labels.map(shortDate)} every={Math.ceil(labels.length / 4)} />
            <rect
              x={M.left}
              y={0}
              width={Math.max(0, width - M.left - M.right)}
              height={H}
              fill="transparent"
              onPointerMove={onMove}
              onPointerDown={onMove}
              onPointerLeave={(e) => e.pointerType === 'mouse' && clear()}
            />
          </svg>
        )
      }}
    </Frame>
  )
}

/** Lines (and/or dots) over time, with an optional shaded personal range. */
export function LineChart({
  title,
  subtitle,
  dates,
  series,
  band,
  invert = false,
  ticksFor,
  minSpan = 0,
  minStep = 0,
  format,
  axisFormat = format,
  endLabel,
  along,
}: {
  title: string
  subtitle?: string
  dates: string[]
  series: Series[]
  band?: { low: (number | null)[]; high: (number | null)[]; label: string }
  invert?: boolean
  ticksFor?: (lo: number, hi: number) => number[]
  minSpan?: number // the y-range is at least this wide (avoids exaggerating small changes)
  minStep?: number // the smallest tick step (1 = whole numbers only)
  format: (v: number) => string
  axisFormat?: (v: number) => string // shorter labels for the y-axis (defaults to `format`)
  endLabel?: string // series key whose last value is labelled at the right end
  // A position axis instead of dates (v3-8a: km along a run). `also` adds the other measures
  // at that point to the tooltip; the page must show the numbers in a table of its own.
  along?: {
    values: number[]
    ticks: number[]
    format: (v: number) => string
    title: (v: number) => string
    also: (i: number) => { label: string; value: string }[]
  }
}) {
  const all = [...series.flatMap((s) => s.values), ...(band ? [...band.low, ...band.high] : [])]
  const raw = extent(all) ?? [0, 1]
  const ex = widen(raw[0], raw[1], minSpan)
  const ticks = ticksFor ? ticksFor(ex[0], ex[1]) : niceTicks(ex[0], ex[1], 4, minStep)
  const lo = Math.min(ticks[0] ?? ex[0], ex[0])
  const hi = Math.max(ticks[ticks.length - 1] ?? ex[1], ex[1])
  const days = along ? along.values : dates.map(dayNumber)
  const count = days.length
  const legend: LegendItem[] = [
    ...series.map((s) => ({ label: s.label, color: s.color, kind: s.kind === 'dots' ? ('dot' as const) : ('line' as const) })),
    ...(band ? [{ label: band.label, color: '', kind: 'band' as const }] : []),
  ]
  const lastIdx = (s: Series) => {
    for (let i = s.values.length - 1; i >= 0; i--) if (s.values[i] != null) return i
    return -1
  }
  const labelled = endLabel ? series.find((s) => s.key === endLabel) : undefined
  const endText = labelled && lastIdx(labelled) >= 0 ? format(labelled.values[lastIdx(labelled)]!) : ''
  const right = labelled ? M.right + Math.max(34, endText.length * 7.5 + 10) : M.right
  return (
    <Frame
      title={title}
      subtitle={subtitle}
      legend={legend}
      count={count}
      summary={`${title}.`}
      readout={(i) => ({
        title: along ? along.title(days[i] ?? 0) : shortDate(dates[i] ?? ''),
        rows: [
          ...series
            .filter((s) => s.values[i] != null)
            .map((s) => ({ label: s.label, color: s.color, value: format(s.values[i]!), kind: s.kind === 'dots' ? ('dot' as const) : ('line' as const) })),
          ...(band && band.low[i] != null && band.high[i] != null
            ? [{ label: band.label, color: TEXT, value: `${format(band.low[i]!)}–${format(band.high[i]!)}`, kind: 'line' as const }]
            : []),
          ...(along ? along.also(i).map((o) => ({ ...o, color: 'transparent', kind: 'line' as const })) : []),
        ],
      })}
      table={along ? null : {
        headers: ['Date', ...series.map((s) => s.label), ...(band ? [band.label] : [])],
        rows: dates.map((d, i) => [
          shortDate(d),
          ...series.map((s) => (s.values[i] != null ? format(s.values[i]!) : '–')),
          ...(band ? [band.low[i] != null && band.high[i] != null ? `${format(band.low[i]!)}–${format(band.high[i]!)}` : '–'] : []),
        ]),
      }}
    >
      {({ width, active, pick, tip, clear }) => {
        const x = linear([days[0] ?? 0, days[days.length - 1] ?? 1], [M.left, width - right])
        const y = invert ? linear([lo, hi], [M.top, H - M.bottom]) : linear([lo, hi], [H - M.bottom, M.top])
        const xs = days.map(x)
        const onMove = (e: PointerEvent<SVGRectElement>) => {
          const rect = e.currentTarget.getBoundingClientRect()
          const px = e.clientX - rect.left + M.left
          pick(px, xs)
          tip(px)
        }
        let bandPath = ''
        if (band) {
          const upper = dates.map((_, i) => (band.high[i] != null ? [xs[i]!, y(band.high[i]!)] : null)).filter(Boolean) as [number, number][]
          const lower = dates.map((_, i) => (band.low[i] != null ? [xs[i]!, y(band.low[i]!)] : null)).filter(Boolean) as [number, number][]
          if (upper.length && lower.length) {
            bandPath = `${linePath(upper)}L${lower
              .reverse()
              .map(([a, b]) => `${a.toFixed(1)},${b.toFixed(1)}`)
              .join('L')}Z`
          }
        }
        const step = Math.ceil(dates.length / 4)
        const tickIdx = dates.map((_, i) => i).filter((i) => i % step === 0)
        return (
          <svg width={width} height={H} role="img" aria-hidden>
            <YAxis ticks={ticks} y={y} width={width - (right - M.right)} format={axisFormat} />
            {bandPath ? <path d={bandPath} fill="rgb(241 245 249 / 0.10)" /> : null}
            {series.map((s) =>
              s.kind === 'dots' ? (
                <g key={s.key}>
                  {s.values.map((v, i) =>
                    v == null ? null : (
                      <circle key={i} cx={xs[i]} cy={y(v)} r="4" fill={s.color} stroke={SURFACE} strokeWidth="2" opacity={active == null || active === i ? 0.85 : 0.45} />
                    ),
                  )}
                </g>
              ) : (
                <path
                  key={s.key}
                  d={linePath(s.values.map((v, i) => (v == null ? null : [xs[i]!, y(v)])))}
                  fill="none"
                  stroke={s.color}
                  strokeWidth="2"
                  strokeLinejoin="round"
                  strokeLinecap="round"
                />
              ),
            )}
            {labelled && lastIdx(labelled) >= 0 ? (
              <g>
                <circle cx={xs[lastIdx(labelled)]} cy={y(labelled.values[lastIdx(labelled)]!)} r="4" fill={labelled.color} stroke={SURFACE} strokeWidth="2" />
                <text x={(xs[lastIdx(labelled)] ?? 0) + 8} y={y(labelled.values[lastIdx(labelled)]!)} dy="0.32em" fill="var(--color-ink)" fontSize="13" fontWeight="600" className="num">
                  {format(labelled.values[lastIdx(labelled)]!)}
                </text>
              </g>
            ) : null}
            {active != null && xs[active] != null ? (
              <line x1={xs[active]} x2={xs[active]} y1={M.top} y2={H - M.bottom} stroke="var(--color-ink)" strokeOpacity="0.4" strokeWidth="1" />
            ) : null}
            {along?.ticks.map((t) => (
              <text key={t} x={x(t)} y={H - 6} textAnchor="middle" fill={TEXT} fontSize="12">
                {along.format(t)}
              </text>
            ))}
            {tickIdx.map((i) => (
              <text key={i} x={xs[i]} y={H - 6} textAnchor="middle" fill={TEXT} fontSize="12">
                {shortDate(dates[i] ?? '')}
              </text>
            ))}
            <rect x={M.left} y={0} width={Math.max(0, width - M.left - right)} height={H} fill="transparent" onPointerMove={onMove} onPointerDown={onMove} onPointerLeave={(e) => e.pointerType === 'mouse' && clear()} />
          </svg>
        )
      }}
    </Frame>
  )
}
