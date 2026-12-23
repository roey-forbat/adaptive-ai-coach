// Pure formatting helpers (tested in format.test.ts).

const DAY = 24 * 60 * 60 * 1000

/** "8 km", "12.5 km". */
export function km(value: number | null | undefined): string | null {
  if (value == null || !Number.isFinite(value)) return null
  return `${Number(value.toFixed(1))} km`
}

/** "Tue 1 Dec" for an ISO date (yyyy-mm-dd), read as a local date. */
export function dayLabel(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1)
  return date.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
}

/** "Tuesday 1 December" for an ISO date. */
export function longDay(iso: string): string {
  const [y, m, d] = iso.split('-').map(Number)
  const date = new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1)
  return date.toLocaleDateString('en-GB', { weekday: 'long', day: 'numeric', month: 'long' }).replace(',', '')
}

function hhmm(d: Date): string {
  return d.toLocaleTimeString('en-GB', { hour: '2-digit', minute: '2-digit', hour12: false })
}

/** How fresh a sync is: "05:12", "yesterday 22:10", "Mon 30 Nov", or null when never. */
export function syncAge(iso: string | null, now: Date = new Date()): string | null {
  if (!iso) return null
  const then = new Date(iso)
  if (Number.isNaN(then.getTime())) return null
  const startOfToday = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  if (then.getTime() >= startOfToday) return hhmm(then)
  if (then.getTime() >= startOfToday - DAY) return `yesterday ${hhmm(then)}`
  return then.toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
}

/** The latest of several sync times (ISO strings), or null. */
export function latest(...isos: (string | null)[]): string | null {
  const times = isos.filter((s): s is string => !!s).sort()
  return times.length ? times[times.length - 1]! : null
}

/** "HRV 56 ms" style numbers with no trailing noise; null stays null. */
export function num(value: number | null | undefined, digits = 0): string | null {
  if (value == null || !Number.isFinite(value)) return null
  return value.toFixed(digits)
}

/** "29 Nov – 5 Dec" for two ISO dates. */
export function dateRange(start: string, end: string): string {
  const fmt = (iso: string) => {
    const [y, m, d] = iso.split('-').map(Number)
    return new Date(y ?? 1970, (m ?? 1) - 1, d ?? 1).toLocaleDateString('en-GB', {
      day: 'numeric',
      month: 'short',
    })
  }
  return `${fmt(start)} – ${fmt(end)}`
}

/** Share of the way from done to target, 0–100; null without a target. */
export function pct(done: number, target: number | null): number | null {
  if (!target || target <= 0) return null
  return Math.max(0, Math.min(100, (100 * done) / target))
}

/** Whether a check-in form has anything worth saving. */
export function hasAnswer(v: {
  rpe: number | null
  soreness: number | null
  fatigue: number | null
  pain: string | null
  ill: boolean
}): boolean {
  return v.rpe != null || v.soreness != null || v.fatigue != null || v.pain != null || v.ill
}
