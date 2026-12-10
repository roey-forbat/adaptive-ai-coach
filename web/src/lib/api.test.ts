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

describe('plan updates', () => {
  it('shows nothing when the server fails or the phone is offline', async () => {
    const { loadPlanUpdates } = await import('./api')
    const real = globalThis.fetch
    try {
      globalThis.fetch = (async () => new Response('nope', { status: 500 })) as typeof fetch
      expect(await loadPlanUpdates()).toEqual({ updates: [], undo: null })
      globalThis.fetch = (async () => {
        throw new TypeError('offline')
      }) as typeof fetch
      expect(await loadPlanUpdates()).toEqual({ updates: [], undo: null })
    } finally {
      globalThis.fetch = real
    }
  })

  it('posts apply with the app header', async () => {
    const { applyPlanUpdate } = await import('./api')
    const real = globalThis.fetch
    const seen: RequestInit[] = []
    try {
      globalThis.fetch = (async (_url: string, init: RequestInit) => {
        seen.push(init)
        return new Response(JSON.stringify({ version: 3, calendar: null }), { status: 200 })
      }) as typeof fetch
      expect(await applyPlanUpdate(7)).toEqual({ ok: true, value: { version: 3, calendar: null } })
      expect(seen[0]?.body).toBe('{"id":7}')
      expect((seen[0]?.headers as Record<string, string>)['X-Coach-Request']).toBe('1')
    } finally {
      globalThis.fetch = real
    }
  })
})

describe('new plan form', () => {
  it('leaves empty fields out, so the server uses your data', async () => {
    const { toBody } = await import('../components/NewPlan')
    const base = {
      race_name: '  City Half ',
      race_date: '2027-03-05',
      distance: 'half' as const,
      goal_time: ' ',
      weekly_km: '',
      long_km: '0',
      result_distance: '10k' as const,
      result_time: '',
      keep_gym: false,
    }
    expect(toBody(base)).toEqual({
      race_name: 'City Half',
      race_date: '2027-03-05',
      distance: 'half',
      goal_time: undefined,
      weekly_km: undefined,
      long_km: undefined,
      result_distance: undefined,
      result_time: undefined,
      keep_gym: false,
    })
    const filled = toBody({ ...base, weekly_km: '32.5', result_time: '48:30', goal_time: '1:50:00' })
    expect(filled).toMatchObject({ weekly_km: 32.5, result_distance: '10k', result_time: '48:30', goal_time: '1:50:00' })
  })
})

describe('change my days', () => {
  it('posts the days and asks the calendar for leftovers', async () => {
    const { previewDays, applyDays, previewCalendar } = await import('./api')
    const real = globalThis.fetch
    const seen: [string, RequestInit][] = []
    try {
      globalThis.fetch = (async (url: string, init: RequestInit) => {
        seen.push([url, init])
        return new Response(JSON.stringify({ id: 'p1' }), { status: 200 })
      }) as typeof fetch
      const days = { sun: 'run', mon: 'gym', tue: 'run', wed: 'gym', thu: 'gym' } as const
      await previewDays(days, 5)
      await applyDays('p1')
      await previewCalendar({ start: '2026-12-27', end: '2027-03-05', time: '06:00', minutes: 60, leftovers: true })
      expect(seen.map(([u]) => u)).toEqual(['/api/days/preview', '/api/days/apply', '/api/calendar/preview'])
      expect(JSON.parse(String(seen[0]?.[1].body))).toEqual({ days, from_week: 5 })
      expect(seen[1]?.[1].body).toBe('{"preview_id":"p1"}')
      expect(JSON.parse(String(seen[2]?.[1].body)).leftovers).toBe(true)
      expect((seen[0]?.[1].headers as Record<string, string>)['X-Coach-Request']).toBe('1')
    } finally {
      globalThis.fetch = real
    }
  })

  it('counts the run days', async () => {
    const { runCount } = await import('../components/DayPicker')
    expect(runCount({ sun: 'run', mon: 'gym', tue: 'run', wed: 'off', thu: 'run' })).toBe(3)
  })
})
