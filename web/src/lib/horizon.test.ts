import { describe, expect, it } from 'vitest'
import {
  compare,
  filled,
  mesas,
  outline,
  planRidge,
  rangeRidge,
  repRidge,
  ridge,
  RIDGE_H,
  terrain,
  titleSize,
  W,
  weekAt,
  weekHill,
} from './horizon'
import type { Hill } from './types'

const hill = (effort: Hill['effort'], weight: number): Hill => ({ effort, weight })

/** Heights above the ground along a path. */
function heights(path: string): number[] {
  return [...path.matchAll(/[ML][\d.]+ ([\d.]+)/g)].map((m) => RIDGE_H - Number(m[1]))
}

/** How many separate peaks rise above `level`. */
function peaks(path: string, level: number): number {
  const up = heights(path).map((h) => h > level)
  return up.filter((v, i) => v && !up[i - 1]).length
}

const intervals = (n: number): Hill[] => [
  hill('easy', 760),
  ...Array.from({ length: n }, () => [hill('hard', 240), hill('rest', 80)]).flat(),
  hill('easy', 460),
]

describe('the skyline is the workout', () => {
  it('has one peak per rep', () => {
    expect(peaks(ridge(intervals(6)), 62)).toBe(6)
    expect(peaks(ridge(intervals(3)), 62)).toBe(3)
  })
  it('keeps easy running low and climbs for a faster finish', () => {
    expect(Math.max(...heights(ridge([hill('easy', 2700)])))).toBeLessThan(40)
    const long = heights(ridge([hill('easy', 4000), hill('steady', 900)]))
    expect(Math.max(...long.slice(0, 150))).toBeLessThan(40)
    expect(Math.max(...long.slice(-30))).toBeGreaterThan(60)
  })
  it('draws strides as small bumps, not needles', () => {
    const strides = [hill('easy', 1900), ...Array.from({ length: 5 }, () => [hill('hard', 20), hill('rest', 40)]).flat()]
    expect(Math.max(...heights(ridge(strides)))).toBeLessThan(70)
  })
  it('draws plain ground for a session it could not read', () => {
    expect(ridge(null)).toBe(ridge([hill('easy', 1)]))
    expect(ridge([])).toBe(ridge(null))
  })
  it('spans the full width and stays inside the drawing', () => {
    const path = ridge(intervals(12))
    expect(path.startsWith('M0.0 ')).toBe(true)
    expect(path).toContain(`L${W}.0 `)
    expect(Math.max(...heights(path))).toBeLessThan(RIDGE_H)
    expect(filled(path).endsWith(`V${RIDGE_H}H0Z`)).toBe(true)
    expect(outline([])).toEqual([])
  })
})

describe('reps as they were run', () => {
  const rep = (pace_s: number) => ({ label: '4:00', pace_s, weight: 240 })
  it('makes the fastest rep the tallest', () => {
    const hs = heights(repRidge([rep(300), rep(300), rep(280)]))
    const third = Math.floor(hs.length / 3)
    expect(Math.max(...hs.slice(2 * third))).toBeGreaterThan(Math.max(...hs.slice(0, third)) + 20)
  })
  it('does not turn a one-second wobble into a cliff', () => {
    const hs = heights(repRidge([rep(300), rep(301)]))
    const half = Math.floor(hs.length / 2)
    expect(Math.abs(Math.max(...hs.slice(0, half)) - Math.max(...hs.slice(half)))).toBeLessThan(14)
  })
})

describe('gym rocks', () => {
  it('has a layer per set and none when the plan gives no count', () => {
    const [four, none] = mesas([4, null])
    expect(four!.lines).toHaveLength(3)
    expect(none!.lines).toHaveLength(0)
    expect(mesas([])).toEqual([])
  })
  it('fits ten sets under the sky', () => {
    expect(mesas([10])[0]!.lines.every((l) => l.y > RIDGE_H - 100)).toBe(true)
  })
})

describe('sizes', () => {
  it('compares two sessions on one scale', () => {
    const [planned, suggested] = compare({ hills: [hill('hard', 5000)], km: 10 }, { hills: [hill('easy', 9000)], km: 5 }, 300, 60)
    const end = (p: string) => Math.max(...[...p.matchAll(/[ML]([\d.]+) /g)].map((m) => Number(m[1])))
    expect(end(planned)).toBeGreaterThan(290)
    expect(end(suggested)).toBeLessThan(155)
  })
  it('falls back to the estimated time when a distance is missing', () => {
    const [, b] = compare({ hills: [hill('easy', 4000)], km: null }, { hills: [hill('easy', 1000)], km: 5 }, 300, 60)
    expect(b).toContain('L75.0 ')
  })
  it('scales the week by distance and copes with a missing one', () => {
    expect(weekHill(15, 15)).toBe(56)
    expect(weekHill(5, 15)).toBeLessThan(weekHill(8, 15))
    expect(weekHill(null, 15)).toBe(26)
  })
  it('makes a longer title smaller', () => {
    expect(titleSize('6 × 400 m')).toContain('/ 3.73')
    expect(titleSize('Cross-training')).toContain('/ 5.81')
  })
})

describe('the other screens', () => {
  const tops = (path: string) => path.slice(1).split('L').map((p) => RIDGE_H - Number(p.split(' ')[1]))
  it('gives the biggest weeks of the plan the tallest hills, and keeps a down week lower', () => {
    const t = tops(planRidge([50, 25, 50]))
    const third = Math.floor(t.length / 3)
    expect(Math.max(...t.slice(0, third))).toBeGreaterThan(Math.max(...t.slice(third + 8, 2 * third - 8)) + 25)
  })
  it('leaves weeks without data as flat, bare ground', () => {
    const t = tops(rangeRidge([null, null, null, null, 300, 300]))
    expect(Math.max(...t.slice(0, 100))).toBeLessThan(20)
    expect(Math.max(...t)).toBeGreaterThan(80)
  })
  it('does not turn a flat run into a mountain', () => {
    const flat = Array.from({ length: 20 }, (_, i) => ({ km: i / 2, alt_m: 30 + (i % 3) }))
    expect(Math.max(...tops(terrain(flat)!))).toBeLessThan(26)
    expect(terrain([{ km: 0, alt_m: null }])).toBeNull()
  })
  it('puts the sun over the middle of the current week', () => {
    expect(weekAt(0, 10)).toBeCloseTo(0.05)
    expect(weekAt(9, 10)).toBeCloseTo(0.95)
  })
})
