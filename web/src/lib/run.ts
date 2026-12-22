// Pure helpers for the run detail screen (tested in run.test.ts).

/** "#run-12" -> 12; anything else -> null. */
export function runFromHash(hash: string): number | null {
  const m = /^#run-(\d{1,12})$/.exec(hash)
  return m ? Number(m[1]) : null
}

/** Whole-km ticks along a run, about five of them. */
export function kmTicks(total: number): number[] {
  if (!(total > 0)) return []
  const step = [1, 2, 5, 10].find((s) => total / s <= 6) ?? 20
  const out: number[] = []
  for (let v = 0; v <= total; v += step) out.push(v)
  return out
}

/** Pace ticks (s/km) for one run: wider steps when a walk or stop stretches the range. */
export function runPaceTicks(lo: number, hi: number): number[] {
  const step = [15, 30, 60, 120].find((s) => (hi - lo) / s <= 5) ?? 180
  const out: number[] = []
  for (let v = Math.floor(lo / step) * step; v <= Math.ceil(hi / step) * step; v += step) out.push(v)
  return out
}

/** 3725 -> "1:02:05", 285 -> "4:45". */
export function clock(seconds: number): string {
  const s = Math.round(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const ss = String(s % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`
}

/** "+4.2%", "−1.0%", "0.0%". */
export function signedPct(v: number): string {
  return `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toFixed(1)}%`
}
