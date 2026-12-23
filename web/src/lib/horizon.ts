// Horizon: the pure geometry of the skylines (tested in horizon.test.ts).
//
// The hills are the workout: one hill per rep, low rolling ground for easy running, a climb for a
// faster finish. Order, count and effort come from the plan (src/coach/session_face.py); the
// widths are approximate, so nothing here ever draws a scale.

import type { Hill, Rep, WeekDay } from './types'

export const W = 390 // the drawing's own width; the SVG stretches it to the screen
export const RIDGE_H = 130

const HEIGHT: Record<Hill['effort'], number> = { easy: 28, rest: 34, steady: 72, hard: 88 }
const GROUND = 28

type Block = { w: number; h: number }

function smooth(t: number): number {
  return t * t * (3 - 2 * t)
}

/** Small swells, so easy ground reads as land and not as a bar. */
function swell(x: number): number {
  return 4 * Math.sin(x / 23) + 2.5 * Math.sin(x / 9.5 + 1)
}

/** The outline of blocks laid side by side, as [x, height above the ground line]. */
export function outline(blocks: Block[], width = W, step = 1.5, rough = false): [number, number][] {
  const total = blocks.reduce((a, b) => a + b.w, 0)
  if (!total) return []
  const spans: { a: number; b: number; h: number }[] = []
  let x = 0
  for (const b of blocks) {
    const w = (b.w / total) * width
    spans.push({ a: x, b: x + w, h: b.h })
    x += w
  }
  const out: [number, number][] = []
  let i = 0
  for (let k = 0; k <= Math.round(width / step); k++) {
    const px = Math.min(width, k * step)
    while (i < spans.length - 1 && px > spans[i]!.b) i++
    const s = spans[i]!
    let h = s.h
    for (const [l, r] of [
      [spans[i - 1], s],
      [s, spans[i + 1]],
    ] as const) {
      if (!l || !r) continue
      // The slope reaches up to the middle of each neighbour, so a rep is a rounded hill.
      const left = Math.min(22, (l.b - l.a) / 2)
      const right = Math.min(22, (r.b - r.a) / 2)
      const t = (px - (l.b - left)) / (left + right || 1)
      if (t > 0 && t < 1) h = l.h + (r.h - l.h) * smooth(t)
    }
    // The higher the hill, the calmer its outline (a long range stays rough all the way up).
    out.push([px, Math.max(4, h + swell(px) * (rough ? 0.8 : Math.max(0, 1 - Math.max(0, h - GROUND) / 30)))])
  }
  return out
}

function toPath(points: [number, number][], base: number): string {
  return points.map(([x, h], i) => `${i ? 'L' : 'M'}${x.toFixed(1)} ${(base - h).toFixed(1)}`).join('')
}

function blocksOf(hills: Hill[]): Block[] {
  const total = hills.reduce((a, h) => a + h.weight, 0) || 1
  return hills.map((h) => {
    // A 20-second stride is a small bump: short efforts stay low, but wide enough to be seen.
    const lift = h.effort === 'hard' ? Math.max(0.35, Math.min(1, h.weight / 60)) : 1
    const least = h.effort === 'hard' ? 11 : h.effort === 'rest' ? 8 : 0
    return { w: Math.max(h.weight, (least / W) * total), h: GROUND + (HEIGHT[h.effort] - GROUND) * lift }
  })
}

/** The skyline of a planned session; plain ground when its text couldn't be read (null). */
export function ridge(hills: Hill[] | null, base = RIDGE_H): string {
  const blocks = hills?.length ? blocksOf(hills) : [{ w: 1, h: GROUND }]
  return toPath(outline(blocks), base)
}

/** An open outline closed down to the ground, for filling. */
export function filled(path: string, base = RIDGE_H): string {
  return `${path}V${base}H0Z`
}

export const REP_EDGE = 0.1 // share of the width left of the first rep and right of the last

/** The reps as they were run: the faster the rep, the taller its hill. */
export function repRidge(reps: Rep[], base = RIDGE_H): string {
  const paces = reps.map((r) => r.pace_s)
  const fastest = Math.min(...paces)
  // At least 15 s/km from top to bottom, so a 2-second wobble doesn't look like a collapse.
  const span = Math.max(15, Math.max(...paces) - fastest)
  return peaks(
    paces.map((p) => 98 - 44 * ((p - fastest) / span)),
    { edge: REP_EDGE, valley: 36, base },
  )
}

/** One separate hill per height, side by side, with a valley between them. */
export function peaks(heights: number[], { edge = 0, valley = 20, base = RIDGE_H } = {}): string {
  const slot = (1 - 2 * edge) / heights.length
  const blocks: Block[] = [{ w: edge, h: 14 }]
  for (const h of heights) {
    const low = Math.min(valley, h)
    blocks.push({ w: slot * 0.22, h: low }, { w: slot * 0.56, h }, { w: slot * 0.22, h: low })
  }
  blocks.push({ w: edge, h: 14 })
  return toPath(outline(blocks.filter((b) => b.w > 0)), base)
}

/**
 * The plan as one mountain range, week by week: it climbs, dips on the down weeks and falls to
 * the race. The ground is 60% of the biggest week, so a down week shows; no scale is drawn.
 */
export function planRidge(km: (number | null)[]): string {
  const most = Math.max(1, ...km.map((v) => v ?? 0))
  const floor = 0.6 * most
  return toPath(
    outline(
      km.flatMap((v) => {
        const h = 14 + 66 * Math.max(0, ((v ?? 0) - floor) / (most - floor))
        return [{ w: 0.3, h: h * 0.84 }, { w: 0.4, h }, { w: 0.3, h: h * 0.84 }] // a summit per week
      }),
    ),
    RIDGE_H,
  )
}

/** Where a week stands along the plan's skyline, 0 to 1. */
export function weekAt(index: number, weeks: number): number {
  return (index + 0.5) / Math.max(1, weeks)
}

/** Many weeks as one mountain range, by training minutes; no data (null) is bare flat ground. */
export function rangeRidge(values: (number | null)[]): string {
  const most = Math.max(1, ...values.map((v) => v ?? 0))
  return toPath(outline(values.map((v) => ({ w: 1, h: v == null ? 8 : 14 + 80 * (v / most) })), W, 1.5, true), RIDGE_H)
}

/** The real ground of a run from the watch's altitude; at least 40 m from bottom to top. */
export function terrain(points: { km: number; alt_m: number | null }[]): string | null {
  const known = points.filter((p): p is { km: number; alt_m: number } => p.alt_m != null)
  const first = known[0]
  const last = known[known.length - 1]
  if (!first || !last || known.length < 5 || last.km <= first.km) return null
  const alts = known.map((p) => p.alt_m)
  const low = Math.min(...alts)
  const span = Math.max(40, Math.max(...alts) - low)
  return toPath(
    known.map((p) => [(W * (p.km - first.km)) / (last.km - first.km), 18 + 80 * ((p.alt_m - low) / span)]),
    RIDGE_H,
  )
}

/** A week as heights for `peaks`: runs by distance, gym and cross-training at a fixed height. */
export function weekHeights(days: WeekDay[]): number[] {
  const longest = Math.max(0, ...days.map((d) => d.km ?? 0))
  return days.map((d) => (d.family === null ? 14 : d.family === 'run' ? weekHill(d.km, longest) * 1.6 : 38))
}

export type Mesa = { path: string; lines: { x1: number; x2: number; y: number }[] }

/** One flat-topped rock per exercise, one layer per set. No set count: a low rock, no layers. */
export function mesas(layers: (number | null)[], base = RIDGE_H): Mesa[] {
  if (!layers.length) return []
  const most = Math.max(1, ...layers.map((n) => n ?? 1))
  const unit = Math.min(20, 100 / most)
  const pad = 20
  const slot = (W - 2 * pad) / layers.length
  const w = slot * 0.84
  return layers.map((n, i) => {
    const x = pad + i * slot + (slot - w) / 2
    const h = (n ?? 1) * unit
    const lean = Math.min(5, w * 0.08)
    const r = Math.min(6, w * 0.12)
    const top = base - h
    const f = (v: number) => v.toFixed(1)
    const path =
      `M${f(x)} ${base}L${f(x + lean)} ${f(top + r)}Q${f(x + lean)} ${f(top)} ${f(x + lean + r)} ${f(top)}` +
      `H${f(x + w - lean - r)}Q${f(x + w - lean)} ${f(top)} ${f(x + w - lean)} ${f(top + r)}L${f(x + w)} ${base}Z`
    const lines = Array.from({ length: Math.max(0, (n ?? 1) - 1) }, (_, k) => ({
      x1: x + lean * 0.5,
      x2: x + w - lean * 0.5,
      y: base - (k + 1) * unit,
    }))
    return { path, lines }
  })
}

type Side = { hills: Hill[]; km: number | null }

/** Two sessions on one scale (km when both have them): the coach's suggestion against the plan. */
export function compare(planned: Side, suggested: Side, width: number, base: number): [string, string] {
  const byKm = !!planned.km && !!suggested.km
  const size = (s: Side) => (byKm ? s.km! : s.hills.reduce((a, h) => a + h.weight, 0))
  const most = Math.max(size(planned), size(suggested)) || 1
  const one = (s: Side) => {
    const w = (size(s) / most) * width
    const scale = (base - 6) / HEIGHT.hard
    const pts = outline(
      blocksOf(s.hills).map((b) => ({ w: b.w, h: b.h * scale })),
      w,
    ).map(([x, h]): [number, number] => {
      const edge = Math.min(1, x / 8, (w - x) / 8) // both ends come down to the ground
      return [x, h * smooth(Math.max(0, edge))]
    })
    return toPath(pts, base)
  }
  return [one(planned), one(suggested)]
}

/** Height of a run in the week strip, by distance; a run without a distance gets a middle hill. */
export function weekHill(km: number | null, longest: number): number {
  if (km == null) return 26
  return 14 + 42 * Math.min(1, km / Math.max(longest, 10))
}

/** The hero title's size: as big as fits on one line, never under 44 px (then it wraps). */
export function titleSize(title: string): string {
  return `max(2.75rem, min(5.75rem, calc((min(100vw, 640px) - 32px) / ${(Math.max(4, title.length) * 0.415).toFixed(2)})))`
}
