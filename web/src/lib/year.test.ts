import { describe as suite, expect, it } from 'vitest'
import type { YearView } from './types'
import { describe, level, monthLabels, weeksOf } from './year'

const day = { date: '2026-12-02', minutes: 90, run_min: 50, strength_min: 40, other_min: 0, run_km: 9 }
const y: YearView = {
  start: '2026-11-23', end: '2026-12-02', data_from: '2026-11-30',
  training_days: 1, hours: 2, days: [day], months: [],
}

suite('the 12-month map', () => {
  it('lays days out in Monday-first weeks and stops today', () => {
    const w = weeksOf(y)
    expect(w.map((c) => c.length)).toEqual([7, 3])
    expect(w[1]!.map((c) => c.state)).toEqual(['rest', 'rest', 'trained'])
  })
  it('never calls time before the data a rest day', () => {
    expect(weeksOf(y)[0]!.every((c) => c.state === 'none')).toBe(true)
    expect(weeksOf({ ...y, data_from: null, days: [] }).flat().every((c) => c.state === 'none')).toBe(true)
  })
  it('names months and days', () => {
    expect(monthLabels(weeksOf(y))).toEqual([{ col: 1, text: 'Dec' }])
    expect(describe(weeksOf(y)[1]![2]!)).toBe('run 50 min (9 km) · gym 40 min')
    expect(describe(weeksOf(y)[1]![0]!)).toBe('no workout recorded')
  })
  it('has four steps', () => {
    expect([10, 30, 60, 90].map(level)).toEqual([0, 1, 2, 3])
  })
})
