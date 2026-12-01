import type { CalendarPreview, CheckInBody, Plan, SyncResult, Today, WriteResult } from './types'

const CACHE_KEY = 'coach.today.v1'

export type Loaded = { today: Today; offline: boolean }

/** The sign-in (Google IAP) expired: a full reload goes through Google again. */
export class SignInExpired extends Error {}

function readCache(): Today | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    return raw ? (JSON.parse(raw) as Today) : null
  } catch {
    return null
  }
}

function writeCache(today: Today): void {
  try {
    localStorage.setItem(CACHE_KEY, JSON.stringify(today))
  } catch {
    // private mode or full storage: the app still works, just without the offline copy
  }
}

/** Today's data; falls back to the last copy when offline (UX audit PERF-01). */
export async function loadToday(): Promise<Loaded> {
  let res: Response
  try {
    res = await fetch('/api/today', { headers: { Accept: 'application/json' }, redirect: 'manual' })
  } catch {
    const cached = readCache()
    if (cached && !navigator.onLine) return { today: cached, offline: true }
    if (navigator.onLine) throw new SignInExpired('sign-in needed')
    throw new Error('offline and nothing cached yet')
  }
  if (res.type === 'opaqueredirect' || res.status === 401 || res.status === 403) {
    throw new SignInExpired('sign-in needed')
  }
  if (!res.ok) throw new Error(`server error ${res.status}`)
  const today = (await res.json()) as Today
  writeCache(today)
  return { today, offline: false }
}

const PLAN_KEY = 'coach.plan.v1'

/** The Plan screen; falls back to the last copy when offline. */
export async function loadPlan(): Promise<{ plan: Plan; offline: boolean }> {
  let res: Response
  try {
    res = await fetch('/api/plan', { headers: { Accept: 'application/json' }, redirect: 'manual' })
  } catch {
    try {
      const raw = localStorage.getItem(PLAN_KEY)
      if (raw && !navigator.onLine) return { plan: JSON.parse(raw) as Plan, offline: true }
    } catch {
      // no offline copy
    }
    if (navigator.onLine) throw new SignInExpired('sign-in needed')
    throw new Error('offline and nothing cached yet')
  }
  if (res.type === 'opaqueredirect' || res.status === 401 || res.status === 403) {
    throw new SignInExpired('sign-in needed')
  }
  if (!res.ok) throw new Error(`server error ${res.status}`)
  const plan = (await res.json()) as Plan
  try {
    localStorage.setItem(PLAN_KEY, JSON.stringify(plan))
  } catch {
    // fine without the offline copy
  }
  return { plan, offline: false }
}

/** GET a screen's data; falls back to the last copy (by `key`) when offline. */
export async function loadCached<T>(url: string, key: string): Promise<{ value: T; offline: boolean }> {
  let res: Response
  try {
    res = await fetch(url, { headers: { Accept: 'application/json' }, redirect: 'manual' })
  } catch {
    try {
      const raw = localStorage.getItem(key)
      if (raw && !navigator.onLine) return { value: JSON.parse(raw) as T, offline: true }
    } catch {
      // no offline copy
    }
    if (navigator.onLine) throw new SignInExpired('sign-in needed')
    throw new Error('offline and nothing cached yet')
  }
  if (res.type === 'opaqueredirect' || res.status === 401 || res.status === 403) {
    throw new SignInExpired('sign-in needed')
  }
  if (!res.ok) throw new Error(`server error ${res.status}`)
  const value = (await res.json()) as T
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch {
    // fine without the offline copy
  }
  return { value, offline: false }
}

type Outcome<T> = { ok: true; value: T } | { ok: false; reason: string }

async function postJson<T>(url: string, body: unknown): Promise<Outcome<T>> {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Coach-Request': '1' },
      body: JSON.stringify(body),
      redirect: 'manual',
    })
    if (res.ok) return { ok: true, value: (await res.json()) as T }
    if (res.type === 'opaqueredirect' || res.status === 403) {
      return { ok: false, reason: 'Your sign-in expired. Reload the app and try again.' }
    }
    let reason = "Couldn't do that. Try again in a moment."
    try {
      const data = (await res.json()) as { error?: string }
      if (data.error && data.error !== 'invalid') reason = data.error
      else if (res.status === 422) reason = 'Check the dates and times.'
    } catch {
      // keep the generic message
    }
    return { ok: false, reason }
  } catch {
    return { ok: false, reason: "You're offline. Try again when you have signal." }
  }
}

export type PreviewRequest = { start: string; end: string; time: string; minutes: number }

export const previewCalendar = (req: PreviewRequest) =>
  postJson<CalendarPreview>('/api/calendar/preview', req)

/** Refresh Garmin / Calendar on the server: stale-only, or everything with `force`. */
export const syncNow = (force: boolean) => postJson<SyncResult>('/api/sync', { force })

export const applyCalendar = (previewId: string) =>
  postJson<WriteResult>('/api/calendar/apply', { preview_id: previewId })

export type SaveResult = { ok: true; today: Today } | { ok: false; reason: string }

export async function saveCheckIn(body: CheckInBody): Promise<SaveResult> {
  try {
    const res = await fetch('/api/checkin', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Coach-Request': '1' },
      body: JSON.stringify(body),
      redirect: 'manual',
    })
    if (res.ok) {
      const today = (await res.json()) as Today
      writeCache(today)
      return { ok: true, today }
    }
    if (res.type === 'opaqueredirect' || res.status === 403) {
      return { ok: false, reason: 'Your sign-in expired. Reload the app and try again.' }
    }
    if (res.status === 422) return { ok: false, reason: 'Tap at least one answer.' }
    return { ok: false, reason: "Couldn't save. Try again in a moment." }
  } catch {
    return { ok: false, reason: "You're offline. Try again when you have signal." }
  }
}
