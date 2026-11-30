import type { CheckInBody, Today } from './types'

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
