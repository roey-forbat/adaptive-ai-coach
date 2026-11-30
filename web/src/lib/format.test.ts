import { describe, expect, it } from 'vitest'
import { dateRange, dayLabel, hasAnswer, km, latest, num, pct, syncAge } from './format'

describe('dateRange / pct', () => {
  it('formats a week', () => {
    expect(dateRange('2026-11-29', '2026-12-05')).toBe('29 Nov – 5 Dec')
  })
  it('clamps progress and needs a target', () => {
    expect(pct(4.7, 27)).toBeCloseTo(17.4, 1)
    expect(pct(40, 27)).toBe(100)
    expect(pct(3, null)).toBeNull()
    expect(pct(3, 0)).toBeNull()
  })
})

describe('km', () => {
  it('drops a trailing .0 and keeps one decimal', () => {
    expect(km(8)).toBe('8 km')
    expect(km(12.54)).toBe('12.5 km')
  })
  it('keeps missing data missing', () => {
    expect(km(null)).toBeNull()
    expect(km(Number.NaN)).toBeNull()
  })
})

describe('dayLabel', () => {
  it('reads the ISO date as a local date', () => {
    expect(dayLabel('2026-12-01')).toBe('Tue 1 Dec')
  })
})

describe('syncAge', () => {
  const now = new Date('2026-12-01T05:30:00+02:00')
  it('shows the time for today', () => {
    expect(syncAge('2026-12-01T03:12:00Z', now)).toBe('05:12')
  })
  it('says yesterday', () => {
    expect(syncAge('2026-11-30T20:10:00Z', now)).toBe('yesterday 22:10')
  })
  it('shows a date when older', () => {
    expect(syncAge('2026-11-28T08:00:00Z', now)).toBe('Sat 28 Nov')
  })
  it('is null when never synced or unreadable', () => {
    expect(syncAge(null, now)).toBeNull()
    expect(syncAge('not a date', now)).toBeNull()
  })
})

describe('latest / num / hasAnswer', () => {
  it('picks the newest time', () => {
    expect(latest(null, '2026-12-01T03:00:00Z', '2026-11-30T03:00:00Z')).toBe('2026-12-01T03:00:00Z')
    expect(latest(null, null)).toBeNull()
  })
  it('formats numbers without inventing them', () => {
    expect(num(56.4)).toBe('56')
    expect(num(6.84, 1)).toBe('6.8')
    expect(num(null)).toBeNull()
  })
  it('knows an empty check-in', () => {
    const empty = { rpe: null, soreness: null, fatigue: null, pain: null, ill: false }
    expect(hasAnswer(empty)).toBe(false)
    expect(hasAnswer({ ...empty, soreness: 0 })).toBe(true)
    expect(hasAnswer({ ...empty, ill: true })).toBe(true)
  })
})
