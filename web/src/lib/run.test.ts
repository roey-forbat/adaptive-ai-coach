import { describe, expect, it } from 'vitest'
import { clock, kmTicks, runFromHash, runPaceTicks, signedPct } from './run'

describe('run detail helpers', () => {
  it('reads only a run hash', () => {
    expect(runFromHash('#run-12')).toBe(12)
    expect(runFromHash('#plan')).toBeNull()
    expect(runFromHash('#run-1x')).toBeNull()
  })
  it('keeps the ticks few', () => {
    expect(kmTicks(4.2)).toEqual([0, 1, 2, 3, 4])
    expect(kmTicks(21.1)).toEqual([0, 5, 10, 15, 20])
    expect(kmTicks(0)).toEqual([])
    expect(runPaceTicks(325, 355)).toEqual([315, 330, 345, 360])
    expect(runPaceTicks(300, 880).length).toBeLessThan(8)
  })
  it('formats times and drift', () => {
    expect(clock(285.2)).toBe('4:45')
    expect(clock(3725)).toBe('1:02:05')
    expect(signedPct(4.21)).toBe('+4.2%')
    expect(signedPct(-1)).toBe('−1.0%')
  })
})
