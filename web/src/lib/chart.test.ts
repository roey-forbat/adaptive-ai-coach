import { describe, expect, it } from 'vitest'
import { columnPath, dayNumber, extent, linear, linePath, nearestIndex, niceTicks, paceLabel, paceTicks, widen } from './chart'

describe('scales and ticks', () => {
  it('maps linearly', () => {
    const s = linear([0, 10], [100, 0])
    expect(s(0)).toBe(100)
    expect(s(5)).toBe(50)
  })
  it('makes round ticks that cover the data', () => {
    expect(niceTicks(0, 33.6)).toEqual([0, 10, 20, 30, 40])
    expect(niceTicks(47.2, 58.7, 3)).toEqual([45, 50, 55, 60])
    expect(niceTicks(5, 5).length).toBeGreaterThan(1)
    expect(niceTicks(Number.NaN, 3)).toEqual([])
  })
  it('keeps whole-number ticks and a minimum span', () => {
    const t = niceTicks(51, 53, 4, 1)
    expect(new Set(t.map(Math.round)).size).toBe(t.length) // no repeated labels
    expect(widen(51, 53, 8)).toEqual([48, 56])
    expect(widen(40, 60, 8)).toEqual([40, 60])
  })
  it('makes pace ticks on 15 s steps', () => {
    expect(paceTicks(293, 352)).toEqual([285, 300, 315, 330, 345, 360])
  })
})

describe('labels and lookups', () => {
  it('formats paces', () => {
    expect(paceLabel(342)).toBe('5:42')
    expect(paceLabel(299.6)).toBe('5:00')
    expect(paceLabel(null)).toBe('–')
  })
  it('finds the nearest point and the extent', () => {
    expect(nearestIndex([0, 10, 20], 14)).toBe(1)
    expect(nearestIndex([], 3)).toBe(-1)
    expect(extent([null, 3, 1, undefined, 7])).toEqual([1, 7])
    expect(extent([null])).toBeNull()
  })
  it('counts days for the time axis', () => {
    expect(dayNumber('2026-11-30') - dayNumber('2026-11-23')).toBe(7)
  })
})

describe('paths', () => {
  it('breaks lines at missing values instead of inventing them', () => {
    expect(linePath([[0, 0], [1, 1], null, [3, 3]])).toBe('M0.0,0.0L1.0,1.0M3.0,3.0')
  })
  it('draws columns with a rounded top and nothing for zero', () => {
    expect(columnPath(0, 10, 20, 30)).toMatch(/^M0,40V14Q0,10 4,10H16Q20,10 20,14V40Z$/)
    expect(columnPath(0, 10, 20, 0)).toBe('')
  })
})
