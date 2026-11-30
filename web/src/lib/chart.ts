// Pure chart maths for the hand-built SVG charts (tested in chart.test.ts).

export type Scale = (v: number) => number

export function linear(domain: [number, number], range: [number, number]): Scale {
  const [d0, d1] = domain
  const [r0, r1] = range
  const span = d1 - d0 || 1
  return (v) => r0 + ((v - d0) / span) * (r1 - r0)
}

/** Widen [min, max] around its middle to at least `span`, so tiny wobbles don't look dramatic. */
export function widen(min: number, max: number, span: number): [number, number] {
  if (max - min >= span) return [min, max]
  const mid = (min + max) / 2
  return [mid - span / 2, mid + span / 2]
}

/** Round, readable ticks covering [min, max] (about `count` of them), never finer than `minStep`. */
export function niceTicks(min: number, max: number, count = 4, minStep = 0): number[] {
  if (!Number.isFinite(min) || !Number.isFinite(max)) return []
  if (min === max) {
    const pad = Math.abs(min) * 0.1 || 1
    min -= pad
    max += pad
  }
  const raw = Math.max((max - min) / Math.max(1, count), minStep)
  const mag = 10 ** Math.floor(Math.log10(raw))
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag
  const start = Math.floor(min / step) * step
  const end = Math.ceil(max / step) * step
  const out: number[] = []
  for (let v = start; v <= end + step / 2; v += step) out.push(Number(v.toFixed(10)))
  return out
}

/** Ticks for paces in seconds/km, on whole 15 s steps ("5:00", "5:15"). */
export function paceTicks(min: number, max: number): number[] {
  const step = max - min > 120 ? 30 : 15
  const start = Math.floor(min / step) * step
  const end = Math.ceil(max / step) * step
  const out: number[] = []
  for (let v = start; v <= end; v += step) out.push(v)
  return out
}

/** 342 -> "5:42". */
export function paceLabel(seconds: number | null | undefined): string {
  if (seconds == null || !Number.isFinite(seconds)) return '–'
  const s = Math.round(seconds)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** Index of the value closest to `x` in an ascending list. */
export function nearestIndex(xs: number[], x: number): number {
  if (!xs.length) return -1
  let best = 0
  for (let i = 1; i < xs.length; i++) {
    if (Math.abs(xs[i]! - x) < Math.abs(xs[best]! - x)) best = i
  }
  return best
}

/** Extent of the non-null numbers, or null when there are none. */
export function extent(values: (number | null | undefined)[]): [number, number] | null {
  const xs = values.filter((v): v is number => v != null && Number.isFinite(v))
  if (!xs.length) return null
  return [Math.min(...xs), Math.max(...xs)]
}

/** An SVG path for a line through points, breaking at nulls (missing stays missing). */
export function linePath(points: ([number, number] | null)[]): string {
  let d = ''
  let pen = false
  for (const p of points) {
    if (!p) {
      pen = false
      continue
    }
    d += `${pen ? 'L' : 'M'}${p[0].toFixed(1)},${p[1].toFixed(1)}`
    pen = true
  }
  return d
}

/** A column with a 4px rounded top and a square base (DESIGN/dataviz mark spec). */
export function columnPath(x: number, y: number, w: number, h: number, r = 4): string {
  if (h <= 0 || w <= 0) return ''
  const rr = Math.min(r, w / 2, h)
  return (
    `M${x},${y + h}V${y + rr}Q${x},${y} ${x + rr},${y}` +
    `H${x + w - rr}Q${x + w},${y} ${x + w},${y + rr}V${y + h}Z`
  )
}

/** "16 Nov" from an ISO date (read as a local date). */
export function shortDate(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  return new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

/** Days since the epoch for an ISO date, for a time x-axis. */
export function dayNumber(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number)
  return Date.UTC(y ?? 1970, (m ?? 1) - 1, d ?? 1) / 86_400_000
}
