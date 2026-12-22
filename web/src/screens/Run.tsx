import { useEffect, useState } from 'react'
import { ArrowLeft } from 'lucide-react'
import { LineChart } from '../components/charts'
import { Card, Kicker, Points, Stat } from '../components/ui'
import { goSignIn, loadCached, SignInExpired } from '../lib/api'
import { paceLabel } from '../lib/chart'
import { dayLabel } from '../lib/format'
import { clock, kmTicks, runPaceTicks, signedPct } from '../lib/run'
import type { RunDetail } from '../lib/types'

/** v3-8a: one run in detail. Opened by #run-{id}. */
export default function RunScreen({ id }: { id: number }) {
  const [run, setRun] = useState<RunDetail | null>(null)
  const [error, setError] = useState<{ message: string; signin: boolean } | null>(null)

  useEffect(() => {
    let live = true
    window.scrollTo({ top: 0 })
    loadCached<RunDetail>(`/api/run/${id}`, 'coach.run.v1')
      // Offline, the one saved copy may be another run: never show it as this one.
      .then(({ value }) => {
        if (!live) return
        if (value.id === id) setRun(value)
        else setError({ signin: false, message: "This run isn't saved for offline use." })
      })
      .catch((e: unknown) => {
        if (!live) return
        const signin = e instanceof SignInExpired
        setError({ signin, message: signin ? 'Your Google sign-in expired.' : "Can't load this run." })
      })
    return () => {
      live = false
    }
  }, [id])

  return (
    <div className="space-y-4 pt-2">
      <button
        type="button"
        onClick={() => (window.history.length > 1 ? window.history.back() : (window.location.hash = '#today'))}
        className="inline-flex h-12 items-center gap-2 font-semibold"
      >
        <ArrowLeft aria-hidden className="size-6" /> Back
      </button>
      {run ? <Detail r={run} /> : null}
      {!run && error ? (
        <Card>
          <h1 className="font-display text-[1.75rem]">No detail</h1>
          <p className="mt-2 text-muted">{error.message}</p>
          {error.signin ? (
            <button type="button" onClick={() => goSignIn()} className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise">
              Sign in again
            </button>
          ) : null}
        </Card>
      ) : null}
      {!run && !error ? (
        <div className="space-y-4" aria-busy="true" aria-label="Loading the run">
          <div className="h-40 rounded-[20px] bg-surface" />
          <div className="h-64 rounded-[20px] bg-surface" />
        </div>
      ) : null}
    </div>
  )
}

function Detail({ r }: { r: RunDetail }) {
  const s = r.series
  const at = s.map((p) => p.km)
  const pace = (v: number | null | undefined) => (v != null ? `${paceLabel(v)} /km` : '–')
  const hr = (v: number | null | undefined) => (v != null ? `${v} bpm` : '–')
  const alt = (v: number | null | undefined) => (v != null ? `${Math.round(v)} m` : '–')
  const has = { hr: s.some((p) => p.hr != null), pace: s.some((p) => p.pace_s != null), alt: s.some((p) => p.alt_m != null) }
  // One measure per chart (never a second axis); the tooltip gives all three at that point.
  const along = (own: 'hr' | 'pace' | 'alt') => ({
    values: at,
    ticks: kmTicks(at[at.length - 1] ?? 0),
    format: (v: number) => `${v} km`,
    title: (v: number) => `${v.toFixed(1)} km`,
    also: (i: number) => [
      ...(own !== 'hr' && has.hr ? [{ label: 'Heart rate', value: hr(s[i]?.hr) }] : []),
      ...(own !== 'pace' && has.pace ? [{ label: 'Pace', value: pace(s[i]?.pace_s) }] : []),
      ...(own !== 'alt' && has.alt ? [{ label: 'Altitude', value: alt(s[i]?.alt_m) }] : []),
    ],
  })
  return (
    <>
      <header>
        <p className="label text-muted">
          {dayLabel(r.date)} · {r.time}
        </p>
        <h1 className="font-display text-[1.75rem] leading-tight">{r.name ?? 'Run'}</h1>
      </header>
      <section aria-label="Summary" className="grid grid-cols-2 gap-2">
        <Stat value={(r.distance_m / 1000).toFixed(2)} label="km" sub={r.climb_m != null ? `${r.climb_m} m climbed` : null} />
        <Stat value={clock(r.time_s)} label="Time" sub="without pauses" />
        <Stat value={paceLabel(r.time_s / (r.distance_m / 1000))} label="Pace /km" />
        <Stat value={r.avg_hr != null ? String(r.avg_hr) : null} label="Average HR" />
      </section>

      <DriftCard r={r} />

      {has.hr ? (
        <LineChart
          title="Heart rate"
          subtitle="bpm along the run"
          dates={[]}
          along={along('hr')}
          series={[{ key: 'hr', label: 'Heart rate', color: 'var(--color-ink)', values: s.map((p) => p.hr) }]}
          format={(v) => hr(Math.round(v))}
          axisFormat={(v) => `${Math.round(v)}`}
          minSpan={30}
          minStep={5}
        />
      ) : null}
      {has.pace ? (
        <LineChart
          title="Pace"
          subtitle="min/km · faster is higher"
          dates={[]}
          along={along('pace')}
          series={[{ key: 'pace', label: 'Pace', color: 'var(--color-run)', values: s.map((p) => p.pace_s) }]}
          invert
          format={(v) => pace(v)}
          axisFormat={paceLabel}
          ticksFor={runPaceTicks}
          minSpan={60}
        />
      ) : null}
      {has.alt ? (
        <LineChart
          title="Altitude"
          subtitle="metres"
          dates={[]}
          along={along('alt')}
          series={[{ key: 'alt', label: 'Altitude', color: 'var(--color-muted)', values: s.map((p) => p.alt_m) }]}
          format={alt}
          axisFormat={(v) => `${Math.round(v)}`}
          minSpan={40}
          minStep={5}
        />
      ) : null}

      {r.zones ? <ZonesCard zones={r.zones} /> : null}
      <SplitsCard splits={r.splits} />
      <p className="px-1 text-muted">From your watch's own recording. A description of one run, not medical advice.</p>
    </>
  )
}

function DriftCard({ r }: { r: RunDetail }) {
  const d = r.drift
  if (!d) {
    return r.drift_reason ? (
      <Card>
        <Kicker>Heart-rate drift</Kicker>
        <p className="mt-2 text-muted">{r.drift_reason}</p>
      </Card>
    ) : null
  }
  return (
    <Card>
      <Kicker>Heart-rate drift</Kicker>
      <p className="mt-1 font-display text-[3.5rem] leading-none">{signedPct(d.pct)}</p>
      <p className="mt-1 text-muted">How much less speed each heartbeat gave in the second half</p>
      <table className="mt-3 w-full">
        <thead className="label text-muted">
          <tr>
            <th scope="col" className="py-1 text-left font-normal">After a 10 min warm-up</th>
            <th scope="col" className="py-1 text-right font-normal">Pace</th>
            <th scope="col" className="py-1 text-right font-normal">HR</th>
          </tr>
        </thead>
        <tbody>
          {([['First half', d.first], ['Second half', d.second]] as const).map(([name, h]) => (
            <tr key={name} className="border-t border-hairline">
              <td className="py-2">{name}</td>
              <td className="py-2 text-right num">{paceLabel(h.pace_s)}</td>
              <td className="py-2 text-right num">{h.avg_hr}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {r.drift_read ? <Points items={[r.drift_read]} /> : null}
      {r.drift_history.length ? (
        <>
          <p className="label mt-4 text-muted">Your earlier runs</p>
          <ul className="mt-1">
            {r.drift_history.map((h) => (
              <li key={h.date} className="flex justify-between border-t border-hairline py-2">
                <span>
                  {dayLabel(h.date)} · {h.km} km
                </span>
                <span className="num">{signedPct(h.pct)}</span>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </Card>
  )
}

function ZonesCard({ zones }: { zones: NonNullable<RunDetail['zones']> }) {
  const total = zones.reduce((a, z) => a + z.seconds, 0) || 1
  return (
    <Card>
      <Kicker>Time in heart-rate zones</Kicker>
      <ul className="mt-3 space-y-3">
        {zones
          .filter((z) => z.zone > 0 || z.seconds > 0)
          .map((z) => {
            const range = z.low == null ? `up to ${z.high}` : z.high == null ? `${z.low} and up` : `${z.low}–${z.high}`
            const share = (100 * z.seconds) / total
            return (
              <li key={z.zone}>
                <p className="flex justify-between gap-3">
                  <span>
                    <span className="font-semibold">{z.zone ? `Zone ${z.zone}` : 'Below zone 1'}</span>
                    <span className="text-muted num"> · {range} bpm</span>
                  </span>
                  <span className="num">
                    {clock(z.seconds)} <span className="text-muted">({Math.round(share)}%)</span>
                  </span>
                </p>
                <div aria-hidden className="mt-1 h-2 overflow-hidden rounded-full bg-raised">
                  <div className="h-full rounded-full bg-run" style={{ width: `${share}%` }} />
                </div>
              </li>
            )
          })}
      </ul>
      <p className="mt-3 text-muted">The zones set on your watch.</p>
    </Card>
  )
}

function SplitsCard({ splits }: { splits: RunDetail['splits'] }) {
  return (
    <Card>
      <Kicker>Splits</Kicker>
      <table className="mt-2 w-full">
        <thead className="label text-muted">
          <tr>
            <th scope="col" className="py-1 text-left font-normal">Km</th>
            <th scope="col" className="py-1 text-right font-normal">Pace</th>
            <th scope="col" className="py-1 text-right font-normal">HR</th>
            <th scope="col" className="py-1 text-right font-normal">Up/down</th>
          </tr>
        </thead>
        <tbody className="num">
          {splits.map((x) => (
            <tr key={x.n} className="border-t border-hairline">
              <td className="py-1.5">{x.distance_m === 1000 ? x.n : `last ${x.distance_m} m`}</td>
              <td className="py-1.5 text-right">{paceLabel(x.pace_s)}</td>
              <td className="py-1.5 text-right">{x.avg_hr ?? '–'}</td>
              <td className="py-1.5 text-right">{x.climb_m != null ? `${x.climb_m > 0 ? '+' : ''}${x.climb_m} m` : '–'}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Card>
  )
}
