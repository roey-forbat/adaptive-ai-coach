import { describe, expect, it } from 'vitest'
import { shouldAutoSignIn } from './api'

describe('automatic sign-in', () => {
  it('goes the first time', () => {
    expect(shouldAutoSignIn(null, 1_000_000)).toBe(true)
  })
  it('never twice within a minute, so a refused sign-in cannot loop', () => {
    expect(shouldAutoSignIn(1_000_000, 1_030_000)).toBe(false)
    expect(shouldAutoSignIn(1_000_000, 1_061_000)).toBe(true)
  })
})
