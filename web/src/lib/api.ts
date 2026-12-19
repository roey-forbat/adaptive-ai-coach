import type {
  Injury,
  CalendarPreview,
  CheckInBody,
  DaysPreview,
  DaysView,
  NewPlan,
  Plan,
  PlanUpdateApplied,
  PlanUpdates,
  Proposal,
  SetupBody,
  SetupInfo,
  SyncResult,
  Today,
  TrainingDays,
  WriteResult,
} from './types'

const CACHE_KEY = 'coach.today.v1'

export type Loaded = { today: Today; offline: boolean }

/** The sign-in (Google IAP) expired. */
export class SignInExpired extends Error {}

const SIGNIN_KEY = 'coach.signin.at'
const AUTO_SIGNIN_GAP_MS = 60_000

/** Automatic sign-in at most once a minute, so a refused sign-in can never loop. */
export function shouldAutoSignIn(lastAttempt: number | null, now: number): boolean {
  return lastAttempt == null || now - lastAttempt > AUTO_SIGNIN_GAP_MS
}

/**
 * Renew Google's sign-in. A plain reload is answered by the offline copy (service worker)
 * and never reaches Google, so go to /api/signin, which the service worker never serves:
 * Google signs you in on the way and the server sends you back to the app.
 * Returns false when `auto` and an automatic attempt was made in the last minute.
 */
export function goSignIn(auto = false): boolean {
  let last: number | null = null
  try {
    last = Number(sessionStorage.getItem(SIGNIN_KEY)) || null
  } catch {
    // no session storage: treat as never tried
  }
  const now = Date.now()
  if (auto && !shouldAutoSignIn(last, now)) return false
  try {
    sessionStorage.setItem(SIGNIN_KEY, String(now))
  } catch {
    // fine: the server-side redirect still works
  }
  window.location.assign('/api/signin')
  return true
}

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

export async function postJson<T>(url: string, body: unknown): Promise<Outcome<T>> {
  try {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Coach-Request': '1' },
      body: JSON.stringify(body),
      redirect: 'manual',
    })
    if (res.ok) return { ok: true, value: (await res.json()) as T }
    if (res.type === 'opaqueredirect' || res.status === 403) {
      return { ok: false, reason: "Your Google sign-in expired. Close this, go to Today and sign in again; this wasn't saved." }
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

export type PreviewRequest = { start: string; end: string; time: string; minutes: number; leftovers?: boolean }

export const previewCalendar = (req: PreviewRequest) =>
  postJson<CalendarPreview>('/api/calendar/preview', req)

/** Refresh Garmin / Calendar on the server: stale-only, or everything with `force`. */
export const syncNow = (force: boolean) => postJson<SyncResult>('/api/sync', { force })

export const applyCalendar = (previewId: string) =>
  postJson<WriteResult>('/api/calendar/apply', { preview_id: previewId })

/** The coach's open suggestions (plan changes). Empty when offline or on any error. */
export async function loadProposals(): Promise<Proposal[]> {
  try {
    const res = await fetch('/api/proposals', { headers: { Accept: 'application/json' }, redirect: 'manual' })
    if (!res.ok) return []
    return ((await res.json()) as { proposals: Proposal[] }).proposals
  } catch {
    return []
  }
}

export const dismissProposal = (id: number) => postJson<{ ok: true }>('/api/proposals/dismiss', { id })

/** The calendar change for one suggestion; applied with `applyCalendar(preview.id)`. */
export const previewProposal = (id: number) => postJson<CalendarPreview>('/api/proposals/preview', { id })

/** Open plan updates (v3-2d) and the recent one that can be undone. Empty on any error. */
export async function loadPlanUpdates(): Promise<PlanUpdates> {
  try {
    const res = await fetch('/api/plan-updates', { headers: { Accept: 'application/json' }, redirect: 'manual' })
    if (!res.ok) return { updates: [], undo: null }
    return (await res.json()) as PlanUpdates
  } catch {
    return { updates: [], undo: null }
  }
}

export const applyPlanUpdate = (id: number) => postJson<PlanUpdateApplied>('/api/plan-updates/apply', { id })

export const dismissPlanUpdate = (id: number) => postJson<{ ok: true }>('/api/plan-updates/dismiss', { id })

export const undoPlanUpdate = (version: number) =>
  postJson<{ version: number }>('/api/plan-updates/undo', { version })

/** What the data says, for the New plan form. Null on any error. */
/** Change my days (v3-3b): what can be chosen; null when it can't be read. */
export async function getDays(): Promise<DaysView | null> {
  try {
    const res = await fetch('/api/days', { headers: { Accept: 'application/json' }, redirect: 'manual' })
    return res.ok ? ((await res.json()) as DaysView) : null
  } catch {
    return null
  }
}

/** The new days placed, as a preview; nothing is stored until `applyDays(id)`. */
export const previewDays = (days: TrainingDays, fromWeek: number) =>
  postJson<DaysPreview>('/api/days/preview', { days, from_week: fromWeek })

export const applyDays = (previewId: string) =>
  postJson<PlanUpdateApplied>('/api/days/apply', { preview_id: previewId })

export async function loadSetup(): Promise<SetupInfo | null> {
  try {
    const res = await fetch('/api/setup', { headers: { Accept: 'application/json' }, redirect: 'manual' })
    return res.ok ? ((await res.json()) as SetupInfo) : null
  } catch {
    return null
  }
}

/** A generated plan to look at; nothing is stored until `createPlan(id)`. */
export const previewPlan = (body: SetupBody) => postJson<{ id: string; plan: NewPlan }>('/api/setup/preview', body)

export const createPlan = (previewId: string) =>
  postJson<{ version: number }>('/api/setup/create', { preview_id: previewId })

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
      return { ok: false, reason: "Your Google sign-in expired. Close this, go to Today and sign in again; this wasn't saved." }
    }
    if (res.status === 422) return { ok: false, reason: 'Tap at least one answer.' }
    return { ok: false, reason: "Couldn't save. Try again in a moment." }
  } catch {
    return { ok: false, reason: "You're offline. Try again when you have signal." }
  }
}

/** The injury period (v3-7); null when it can't be read. */
export async function loadInjury(): Promise<Injury | null> {
  try {
    const res = await fetch('/api/injury', { headers: { Accept: 'application/json' }, redirect: 'manual' })
    return res.ok ? ((await res.json()) as Injury) : null
  } catch {
    return null
  }
}

export const saveInjury = (start: string, end: string, note: string) =>
  postJson<Injury>('/api/injury/save', { start, end, note })

export const injuryBack = () => postJson<Injury>('/api/injury/back', {})

export const cancelInjury = () => postJson<Injury>('/api/injury/cancel', {})
