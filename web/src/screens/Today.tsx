import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, BatteryLow, Bike, CloudOff, Dumbbell, Footprints, RefreshCw, Timer, Watch } from 'lucide-react'
import { goSignIn, loadToday, SignInExpired, syncNow, type Loaded } from '../lib/api'
import { dayLabel, km, latest, num, syncAge } from '../lib/format'
import type { Intervals, RecentWorkout, Session, Today } from '../lib/types'
import { Card, Kicker, LevelPill, PointRow, Points, Stat, TagPill } from '../components/ui'
import CheckInSheet from '../components/CheckInSheet'
import GarminKeyNotice from '../components/GarminKeyNotice'
import PlanUpdates from '../components/PlanUpdates'
import Suggestions from '../components/Suggestions'

type State =
  | { kind: 'loading' }
  | { kind: 'ready'; data: Loaded }
  | { kind: 'signin' }
  | { kind: 'error'; message: string }

export default function TodayScreen() {
  const [state, setState] = useState<State>({ kind: 'loading' })
  const [sheet, setSheet] = useState(false)
  const [syncing, setSyncing] = useState(false)
  const [syncNote, setSyncNote] = useState<string | null>(null)
  const busy = useRef(false)

  const refresh = useCallback(async () => {
    try {
      setState({ kind: 'ready', data: await loadToday() })
    } catch (e) {
      // Sign-in expired: go through Google again automatically (at most once a minute).
      if (e instanceof SignInExpired) {
        if (!goSignIn(true)) setState({ kind: 'signin' })
      } else setState({ kind: 'error', message: "Can't load today. Check your connection." })
    }
  }, [])

  /** Pull fresh Garmin / Calendar data (stale-only unless forced), then reload if it changed. */
  const sync = useCallback(
    async (force: boolean) => {
      if (busy.current || !navigator.onLine) return
      busy.current = true
      setSyncing(true)
      const r = await syncNow(force)
      busy.current = false
      setSyncing(false)
      if (!r.ok) {
        if (force) setSyncNote(r.reason)
        return
      }
      const failed = r.value.sources.filter((s) => s.status === 'failed')
      const names = failed.map((s) => (s.source === 'garmin' ? 'Garmin' : 'Calendar')).join(' and ')
      setSyncNote(failed.length ? `${names} didn't sync. Showing the last data.` : null)
      if (r.value.changed || force || failed.length) await refresh()
    },
    [refresh],
  )

  useEffect(() => {
    // Show what we have at once, then sync in the background (UX: data first, fresh second).
    // Again whenever the app comes back to the foreground.
    const open = async () => {
      await refresh()
      await sync(false)
    }
    void open()
    const onVisible = () => document.visibilityState === 'visible' && void open()
    document.addEventListener('visibilitychange', onVisible)
    return () => document.removeEventListener('visibilitychange', onVisible)
  }, [refresh, sync])

  useEffect(() => {
    // The 17:30 notification opens /#checkin: show the check-in panel, then tidy the URL.
    const openCheckIn = () => {
      if (window.location.hash !== '#checkin') return
      setSheet(true)
      window.history.replaceState(null, '', window.location.pathname)
    }
    openCheckIn()
    window.addEventListener('hashchange', openCheckIn)
    return () => window.removeEventListener('hashchange', openCheckIn)
  }, [])

  if (state.kind === 'loading') return <Skeleton />
  if (state.kind === 'signin') {
    return (
      <Message title="Sign in again" text="Your Google sign-in expired (it lasts about an hour). Sign in again to continue.">
        <button
          type="button"
          onClick={() => goSignIn()}
          className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise"
        >
          Sign in again
        </button>
      </Message>
    )
  }
  if (state.kind === 'error') return <Message title="No data" text={state.message} />

  const { today: t, offline } = state.data
  const onSaved = (next: Today) => {
    setState({ kind: 'ready', data: { today: next, offline: false } })
    setSheet(false)
  }

  return (
    <div className="space-y-4 pt-2">
      <Header t={t} offline={offline} syncing={syncing} onSync={() => void sync(true)} />
      {syncNote ? (
        <p role="status" className="text-caution">
          {syncNote}
        </p>
      ) : null}
      {t.demo ? (
        <p className="rounded-[14px] border border-caution/40 px-3 py-2 text-caution">
          Demo data: synthetic, not your real training.
        </p>
      ) : null}

      {t.garmin_key ? <GarminKeyNotice n={t.garmin_key} /> : null}

      {t.phase === 'before' ? <BeforeRun t={t} /> : <AfterRun t={t} />}

      <Suggestions stamp={t} onApplied={() => void refresh()} />
      <PlanUpdates stamp={t} onChanged={() => void refresh()} />

      <CheckInEntry t={t} primary={t.phase === 'after'} onOpen={() => setSheet(true)} />

      {t.phase === 'before' && t.take ? <TakeCard take={t.take} compact /> : null}
      <Tomorrow s={t.tomorrow} today={t.date} />
      <Recovery t={t} />
      <Recent items={t.recent} />
      {t.goal ? (
        <p className="px-1 text-muted">
          <span className="font-display text-[1.75rem] text-ink num">{t.goal.days_to_go}</span> days to{' '}
          {t.goal.name}
          {t.goal.goal_time ? ` · goal ${t.goal.goal_time}` : ''}
        </p>
      ) : null}

      {sheet ? <CheckInSheet t={t} onClose={() => setSheet(false)} onSaved={onSaved} /> : null}
    </div>
  )
}

function Header({
  t,
  offline,
  syncing,
  onSync,
}: {
  t: Today
  offline: boolean
  syncing: boolean
  onSync: () => void
}) {
  const synced = syncAge(latest(t.sync.garmin, t.sync.calendar))
  const week = t.week ? ` · Week ${t.week.number}/${t.week.of} · ${t.week.phase}` : ''
  const label = offline ? 'Offline' : syncing ? 'Syncing…' : synced ? `Synced ${synced}` : 'Not synced'
  return (
    <header className="flex items-center justify-between gap-3">
      <Kicker>
        {dayLabel(t.date)}
        {week}
      </Kicker>
      <button
        type="button"
        onClick={onSync}
        disabled={offline || syncing}
        aria-label={`Sync now. ${label}`}
        className="-mr-2 flex h-12 shrink-0 items-center gap-1.5 rounded-full px-2 text-muted disabled:opacity-70"
      >
        {offline ? (
          <CloudOff aria-hidden className="size-5" />
        ) : (
          <RefreshCw aria-hidden className={`size-5 ${syncing ? 'animate-spin' : ''}`} />
        )}
        <span aria-live="polite">{label}</span>
      </button>
    </header>
  )
}

/** v3-7: the session as a workout file; the watch then shows each step and its pace. */
function WatchFile({ day }: { day: string }) {
  const [open, setOpen] = useState(false)
  return (
    <div className="mt-3">
      <div className="flex items-center gap-3">
        <a
          href={`/api/workout/${day}.fit`}
          download
          className="flex h-12 items-center gap-2 rounded-[14px] bg-raised px-4 font-semibold"
        >
          <Watch aria-hidden className="size-5" />
          Workout for your watch
        </a>
        <button type="button" onClick={() => setOpen(!open)} aria-expanded={open} className="h-12 px-2 text-muted underline">
          How?
        </button>
      </div>
      {open ? (
        <ol className="mt-2 list-decimal pl-5 text-muted">
          <li>Download the file (on a computer).</li>
          <li>Connect the watch by USB and open its GARMIN → NewFiles folder.</li>
          <li>Copy the file there, then eject the watch.</li>
          <li>On the watch: Training → Workouts.</li>
        </ol>
      ) : null}
    </div>
  )
}

function familyIcon(s: Session) {
  return s.family === 'strength' ? Dumbbell : s.family === 'other' ? Bike : Footprints
}

/** 05:30: what, how fast, am I OK — the first thing on the screen (UX audit HIER-01). */
function BeforeRun({ t }: { t: Today }) {
  const s = t.session
  return (
    <>
      <Card>
        <Kicker>Today</Kicker>
        {s && s.kind !== 'rest' ? (
          <>
            <div className="mt-2 flex items-center gap-2">
              {(() => {
                const Icon = familyIcon(s)
                return (
                  <Icon
                    aria-hidden
                    className={`size-6 ${s.family === 'strength' ? 'text-strength' : s.family === 'other' ? 'text-ink' : 'text-run'}`}
                  />
                )
              })()}
              <h1 className="font-display text-[1.75rem] leading-tight">{s.title}</h1>
            </div>
            {s.km ? <p className="font-display text-[3.5rem] leading-none num">{km(s.km)}</p> : null}
            {s.detail ? <p className="mt-2">{s.detail}</p> : null}
            {s.hint ? (
              <p className="mt-3 flex gap-2 text-muted">
                <Timer aria-hidden className="mt-0.5 size-5 shrink-0" />
                {s.hint}
              </p>
            ) : null}
            {s.if_tired ? (
              <p className="mt-2 flex gap-2 text-muted">
                <BatteryLow aria-hidden className="mt-0.5 size-5 shrink-0" />
                {s.if_tired}
              </p>
            ) : null}
            {s.watch_file ? <WatchFile day={t.date} /> : null}
          </>
        ) : (
          <h1 className="mt-2 font-display text-[1.75rem] leading-tight">
            {s?.kind === 'rest' ? 'Rest day' : 'Nothing planned'}
          </h1>
        )}
        <div className="mt-4">
          <LevelPill level={t.readiness.level} label={t.readiness.label} />
        </div>
        <Points items={[...(s?.notes ?? []), ...t.readiness.reasons]} />
      </Card>
      {t.brief ? <BriefCard brief={t.brief} /> : null}
    </>
  )
}

function BriefCard({ brief }: { brief: NonNullable<Today['brief']> }) {
  // The card above already shows the session and its distance: don't say them twice.
  const plan = brief.plan.filter((line) => line && !/^(Session|Distance|If you're tired|If it hurts)/.test(line))
  return (
    <Card>
      <Kicker>Before you go</Kicker>
      {plan.length ? (
        <ul className="mt-3 space-y-1.5">
          {plan.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      ) : null}
      {brief.readiness.length ? (
        <ul className="mt-3 space-y-1 text-muted">
          {brief.readiness.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      ) : null}
      <Points items={brief.adjustments} />
      {brief.focus ? (
        <ul className="mt-2">
          <PointRow tone={brief.focus.tone} text={brief.focus.text} />
        </ul>
      ) : null}
    </Card>
  )
}

/** After the workout: the Coach's take first, then the check-in. */
function AfterRun({ t }: { t: Today }) {
  const s = t.session
  return (
    <>
      {t.take ? <TakeCard take={t.take} /> : null}
      {s && s.done === false ? (
        <Card>
          <Kicker>Planned today</Kicker>
          <p className="mt-2 font-semibold">{s.short}: not done yet.</p>
          <p className="mt-1 text-muted">You trained, just not this session. The week plan shows what's left.</p>
        </Card>
      ) : null}
    </>
  )
}

function TakeCard({ take, compact = false }: { take: NonNullable<Today['take']>; compact?: boolean }) {
  const when = take.when === 'today' ? "Today's workout" : take.when === 'yesterday' ? "Yesterday's workout" : 'Last workout'
  // Don't repeat a number the headline already says ("Gym · 47 min" + "Time 47 min").
  const stats = take.stats.filter((s) => !take.headline.includes(s.value))
  return (
    <Card>
      <div className="flex items-center justify-between gap-2">
        <Kicker>Coach's take · {when}</Kicker>
        <TagPill tone={take.tone}>{take.tag}</TagPill>
      </div>
      <h2 className="mt-2 text-[1.125rem] font-semibold leading-snug">{take.headline}</h2>
      {take.planned ? <p className="mt-1 text-muted">Planned: {take.planned}</p> : null}
      {!compact && stats.length ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          {stats.map((s) => (
            <Stat key={s.label} value={s.value} label={s.label} sub={s.sub} />
          ))}
        </div>
      ) : null}
      <Points items={compact ? take.points.slice(0, 2) : take.points} />
      {!compact && take.intervals ? <RepsTable iv={take.intervals} /> : null}
      {take.run_id != null ? <RunLink id={take.run_id} label="See the run in detail" /> : null}
      {take.next ? (
        <p className="mt-3 border-l-2 border-hairline pl-3 text-muted">
          <span className="label text-ink">Next</span> {take.next.text}
        </p>
      ) : null}
    </Card>
  )
}

/** v3-8a: opens one run (splits, zones, heart-rate drift). A link, so Android's back works. */
function RunLink({ id, label }: { id: number; label: string }) {
  return (
    <a href={`#run-${id}`} className="mt-1 inline-flex min-h-12 items-center text-ink underline underline-offset-4">
      {label}
    </a>
  )
}

function mmss(seconds: number): string {
  const s = Math.round(seconds)
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`
}

/** v3-7: each rep of an interval session, from the watch's laps. */
function RepsTable({ iv }: { iv: Intervals }) {
  return (
    <div className="mt-3">
      <p>{iv.summary}</p>
      <table className="mt-2 w-full text-left">
        <thead className="label text-muted">
          <tr>
            <th scope="col" className="font-normal">Rep</th>
            <th scope="col" className="font-normal">Distance</th>
            <th scope="col" className="font-normal">Time</th>
            <th scope="col" className="font-normal">Pace</th>
            <th scope="col" className="font-normal">HR</th>
          </tr>
        </thead>
        <tbody className="num">
          {iv.reps.map((r) => (
            <tr key={r.n}>
              <td>{r.n}</td>
              <td>{r.distance_m >= 1000 ? `${(r.distance_m / 1000).toFixed(2)} km` : `${r.distance_m} m`}</td>
              <td>{mmss(r.time_s)}</td>
              <td>{mmss(r.pace_s)}/km</td>
              <td>{r.avg_hr ?? '–'}</td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-1 text-muted">
        {iv.source === 'workout' ? 'From the workout steps on your watch' : 'From your lap button presses'}
        {iv.rest_s ? ` · recoveries about ${mmss(iv.rest_s)}` : ''}
      </p>
    </div>
  )
}

function CheckInEntry({ t, primary, onOpen }: { t: Today; primary: boolean; onOpen: () => void }) {
  const v = t.checkin.values
  if (t.checkin.done && v) {
    const parts = [
      v.rpe != null ? `effort ${v.rpe}/10` : null,
      v.soreness != null ? `soreness ${v.soreness}/10` : null,
      v.fatigue != null ? `tiredness ${v.fatigue}/10` : null,
      v.pain_location ? `pain: ${v.pain_location}` : null,
      v.ill ? 'feeling ill' : null,
    ].filter(Boolean)
    return (
      <Card className="flex items-center justify-between gap-3">
        <div>
          <Kicker>Checked in</Kicker>
          <p className="mt-1">{parts.length ? parts.join(' · ') : 'Saved.'}</p>
        </div>
        <button type="button" onClick={onOpen} className="h-12 shrink-0 rounded-[14px] bg-raised px-5 font-semibold">
          Update
        </button>
      </Card>
    )
  }
  return primary ? (
    <button
      type="button"
      onClick={onOpen}
      className="h-14 w-full rounded-[14px] bg-sunrise text-[1.125rem] font-semibold text-on-sunrise"
    >
      Check in · 10 seconds
    </button>
  ) : (
    <button type="button" onClick={onOpen} className="h-12 w-full rounded-[14px] bg-raised font-semibold">
      How do you feel? Check in
    </button>
  )
}

function nextDay(iso: string): string {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10)
}

function Tomorrow({ s, today }: { s: Session | null; today: string }) {
  if (!s) return null
  return (
    <Card>
      <Kicker>Tomorrow</Kicker>
      <p className="mt-2 text-[1.125rem] font-semibold">{s.short}</p>
      {s.flexible ? <p className="text-muted">Long run on Friday or Saturday; rest on the other day.</p> : null}
      {s.hint ? <p className="mt-1 text-muted">{s.hint}</p> : null}
      {s.watch_file ? <WatchFile day={nextDay(today)} /> : null}
    </Card>
  )
}

function Recovery({ t }: { t: Today }) {
  const r = t.recovery
  const range = r.hrv_range_ms ? `range ${num(r.hrv_range_ms[0])}–${num(r.hrv_range_ms[1])}` : 'range pending'
  return (
    <Card>
      <Kicker>Recovery</Kicker>
      <p className="mt-2 text-[1.125rem] font-semibold">{r.title}</p>
      <div className="mt-3 grid grid-cols-3 gap-2">
        <Stat value={num(r.hrv_7d_ms)} label="HRV ms" sub={range} />
        <Stat
          value={num(r.resting_hr_7d)}
          label="Rest HR"
          sub={r.resting_hr_baseline ? `base ${num(r.resting_hr_baseline)}` : null}
        />
        <Stat value={num(r.sleep_7d_h, 1)} label="Sleep h" sub="7-day avg" />
      </div>
    </Card>
  )
}

const FAMILY = {
  run: { icon: Footprints, cls: 'text-run', label: 'Run' },
  strength: { icon: Dumbbell, cls: 'text-strength', label: 'Gym' },
} as const

/** The last 7 days of workouts, newest first. */
function Recent({ items }: { items: RecentWorkout[] }) {
  return (
    <Card>
      <Kicker>Last 7 days</Kicker>
      {items.length ? (
        <ul className="mt-2 divide-y divide-hairline">
          {items.map((w) => {
            const f = FAMILY[w.family as keyof typeof FAMILY] ?? { icon: Activity, cls: 'text-muted', label: 'Workout' }
            const Icon = f.icon
            const facts = [
              w.km != null ? `${w.km} km` : null,
              w.minutes != null ? `${w.minutes} min` : null,
              w.pace,
              w.avg_hr != null ? `HR ${w.avg_hr}` : null,
            ].filter(Boolean)
            return (
              <li key={w.id} className="flex gap-3 py-3">
                <Icon aria-label={f.label} className={`mt-0.5 size-6 shrink-0 ${f.cls}`} />
                <div className="min-w-0">
                  <p>
                    <span className="label mr-2 text-muted">
                      {dayLabel(w.date).split(' ').slice(0, 2).join(' ')}
                      {w.time ? ` · ${w.time}` : ''}
                    </span>
                    <span className="font-semibold">{w.name ?? f.label}</span>
                  </p>
                  <p className="text-muted num">{facts.join(' · ')}</p>
                  {w.detail ? <RunLink id={w.id} label="Run in detail" /> : null}
                </div>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="mt-2 text-muted">No workouts recorded in the last 7 days.</p>
      )}
    </Card>
  )
}

function Skeleton() {
  return (
    <div className="space-y-4 pt-2" aria-busy="true" aria-label="Loading today">
      <div className="h-4 w-40 rounded bg-surface" />
      <div className="h-56 rounded-[20px] bg-surface" />
      <div className="h-14 rounded-[14px] bg-surface" />
      <div className="h-32 rounded-[20px] bg-surface" />
    </div>
  )
}

function Message({ title, text, children }: { title: string; text: string; children?: React.ReactNode }) {
  return (
    <div className="pt-8">
      <Card>
        <h1 className="font-display text-[1.75rem]">{title}</h1>
        <p className="mt-2 text-muted">{text}</p>
        {children}
      </Card>
    </div>
  )
}
