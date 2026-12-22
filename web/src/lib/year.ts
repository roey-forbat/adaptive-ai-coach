// Pure helpers for the 12-month map (tested in year.test.ts).
import type { YearView } from './types'

export type Cell = { date: string; state: 'none' | 'rest' | 'trained'; day: YearView['days'][number] | null }

const iso = (ms: number) => new Date(ms).toISOString().slice(0, 10)

/** Every day from start to end, as weeks (columns) of up to 7 days, Monday first. */
export function weeksOf(y: YearView): Cell[][] {
  const byDate = new Map(y.days.map((d) => [d.date, d]))
  const out: Cell[][] = []
  const last = Date.parse(y.end)
  let i = 0
  for (let t = Date.parse(y.start); t <= last; t += 86_400_000, i++) {
    const date = iso(t)
    const day = byDate.get(date) ?? null
    const known = y.data_from != null && date >= y.data_from
    if (i % 7 === 0) out.push([])
    out[out.length - 1]!.push({ date, day, state: day ? 'trained' : known ? 'rest' : 'none' })
  }
  return out
}

/** 0 to 3: under 30, 30-59, 60-89, 90 minutes and more. */
export function level(minutes: number): 0 | 1 | 2 | 3 {
  return minutes >= 90 ? 3 : minutes >= 60 ? 2 : minutes >= 30 ? 1 : 0
}

/** The month name for the first column of each month (and never two labels side by side). */
export function monthLabels(weeks: Cell[][]): { col: number; text: string }[] {
  const out: { col: number; text: string }[] = []
  weeks.forEach((w, col) => {
    const first = w.find((c) => c.date.endsWith('-01'))
    if (first) out.push({ col, text: monthName(first.date.slice(0, 7)) })
  })
  return out
}

/** "2026-12" -> "Dec". */
export function monthName(month: string): string {
  const [y, m] = month.split('-').map(Number)
  return new Date(y ?? 1970, (m ?? 1) - 1, 1).toLocaleDateString('en-GB', { month: 'short' })
}

export function describe(c: Cell): string {
  if (c.state === 'none') return 'no data yet'
  if (!c.day) return 'no workout recorded'
  const d = c.day
  const parts = [
    d.run_min ? `run ${d.run_min} min${d.run_km ? ` (${d.run_km} km)` : ''}` : null,
    d.strength_min ? `gym ${d.strength_min} min` : null,
    d.other_min ? `other ${d.other_min} min` : null,
  ].filter(Boolean)
  return parts.join(' · ') || `${d.minutes} min`
}
