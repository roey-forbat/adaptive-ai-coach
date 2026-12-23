import { useCallback, useEffect, useRef, useState } from 'react'
import { Activity, Bike, CloudOff, Download, Dumbbell, Footprints, RefreshCw, Watch } from 'lucide-react'
import { goSignIn, loadToday, SignInExpired, syncNow, type Loaded } from '../lib/api'
import { dayLabel, km, latest, longDay, num, syncAge } from '../lib/format'
import type { Hero, Intervals, RecentWorkout, Session, Today } from '../lib/types'
import { Card, PointRow, Points, Section, Verdict } from '../components/ui'
import CheckInSheet from '../components/CheckInSheet'
import Horizon, { RepLabels, type SkyName } from '../components/Horizon'
import GarminKeyNotice from '../components/GarminKeyNotice'
import PlanUpdates from '../components/PlanUpdates'
import Suggestions from '../components/Suggestions'
import WeekHills from '../components/WeekHills'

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

  const hero = t.hero ?? plainHero(t)
  const checkIn = () => setSheet(true)

  return (
    <div className="space-y-8">
      <div className="space-y-4">
        <Horizon
          hero={hero}
          sky={skyFor(t, hero)}
          top={<Header t={t} offline={offline} syncing={syncing} onSync={() => void sync(true)} />}
        />
        {t.phase === 'after' ? <RepLabels hero={hero} /> : null}
        {syncNote ? (
          <p role="status" className="text-caution">
            {syncNote}
          </p>
        ) : null}
        {t.demo ? <p className="text-caution">Demo data: synthetic, not your real training.</p> : null}
        {t.garmin_key ? <GarminKeyNotice n={t.garmin_key} /> : null}
        {t.phase === 'before' ? (
          <BeforeRun t={t} hero={hero} onCheckIn={checkIn} />
        ) : (
          <AfterRun t={t} hero={hero} onCheckIn={checkIn} />
        )}
      </div>

      {t.week ? <WeekHills week={t.week} today={t.date} /> : null}

      <div className="space-y-4 empty:hidden">
        <Suggestions stamp={t} onApplied={() => void refresh()} />
        <PlanUpdates stamp={t} onChanged={() => void refresh()} />
      </div>

      {t.phase === 'before' && t.brief ? <Brief t={t} brief={t.brief} hero={hero} /> : null}
      {t.phase === 'before' && t.take ? <LastWorkout take={t.take} /> : null}
      <Tomorrow s={t.tomorrow} today={t.date} />
      <Recovery t={t} />
      <Recent items={t.recent} />
      {t.goal ? (
        <p className="text-soft">
          <span className="font-display text-[1.75rem] text-ink num">{t.goal.days_to_go}</span> days to {t.goal.name}
          {t.goal.goal_time ? `, goal ${t.goal.goal_time}` : ''}
        </p>
      ) : null}

      {sheet ? <CheckInSheet t={t} onClose={() => setSheet(false)} onSaved={onSaved} /> : null}
    </div>
  )
}

/** An offline copy saved before Horizon has no hero: show its session on plain ground. */
function plainHero(t: Today): Hero {
  const after = t.phase === 'after' && t.take
  return {
    title: after ? 'Done' : (t.session?.title ?? 'No plan today'),
    sub: after ? after.headline : km(t.session?.km),
    note: after ? null : (t.session?.detail ?? null),
    cue: after ? null : (t.session?.hint ?? null),
    hills: null,
    planned_hills: null,
    lifts: null,
    reps: null,
  }
}

function skyFor(t: Today, hero: Hero): SkyName {
  if (t.phase === 'after') return 'day'
  if (hero.planned_hills || t.readiness.level === 'red') return 'cloud'
  if (t.session?.family === 'strength') return 'rose'
  if (!t.session || t.session.kind === 'rest') return 'rest'
  return 'dawn'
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
  const label = offline ? 'Offline' : syncing ? 'Syncing…' : synced ? `Synced ${synced}` : 'Not synced'
  return (
    <header className="flex items-start justify-between gap-3">
      <p className="leading-snug">
        <span className="block font-semibold">{longDay(t.date)}</span>
        {t.week ? (
          <span className="block text-haze">
            Week {t.week.number} of {t.week.of}, {t.week.phase.toLowerCase()}
          </span>
        ) : null}
      </p>
      <button
        type="button"
        onClick={onSync}
        disabled={offline || syncing}
        aria-label={`Sync now. ${label}`}
        className="-my-0.5 -mr-2 flex h-12 shrink-0 items-center gap-1.5 rounded-full px-2 text-haze"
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
function WatchSteps({ day, id }: { day: string; id: string }) {
  return (
    <div id={id} className="rounded-[14px] bg-surface p-4">
      <ol className="list-decimal space-y-1 pl-5 text-soft">
        <li>On a computer, download the file.</li>
        <li>Connect the watch by USB and open GARMIN, then NewFiles.</li>
        <li>Copy the file there and eject the watch.</li>
        <li>On the watch, open Training, then Workouts.</li>
      </ol>
      <a
        href={`/api/workout/${day}.fit`}
        download
        className="mt-3 flex h-12 items-center justify-center gap-2 rounded-[14px] bg-raised font-semibold"
      >
        <Download aria-hidden className="size-5" />
        Download the workout
      </a>
    </div>
  )
}

const QUIET = 'flex h-14 w-full items-center justify-center gap-2 rounded-[14px] bg-raised px-3 font-semibold'

function WatchButton({ open, onToggle, controls }: { open: boolean; onToggle: () => void; controls: string }) {
  return (
    <button type="button" onClick={onToggle} aria-expanded={open} aria-controls={controls} className={QUIET}>
      <Watch aria-hidden className="size-5" />
      Watch file
    </button>
  )
}

function cueOnTop(t: Today, hero: Hero): boolean {
  return !t.brief || hero.eased === true || !['quality', 'test', 'strength'].includes(t.session?.kind ?? '')
}

/** Said once, in the words of the rule: "If you're tired: ..." (src/coach/if_tired.py). */
function hrvLine(t: Today): string | null {
  const s = t.recovery.status
  return s === 'within normal range' || s === 'above normal range' ? `HRV is ${s.replace('normal', 'your normal')}.` : null
}

/** 05:30: what, how fast, am I OK. The first thing on the screen (UX audit HIER-01). */
function BeforeRun({ t, hero, onCheckIn }: { t: Today; hero: Hero; onCheckIn: () => void }) {
  const s = t.session
  const [watch, setWatch] = useState(false)
  const reasons = t.readiness.reasons.map((r) => r.text)
  // Running by feel is the point of an easy day; other advice waits in "Before you go".
  const cue = cueOnTop(t, hero) ? hero.cue : null
  const why = reasons.length ? reasons : [hrvLine(t)].filter((x): x is string => !!x)
  return (
    <>
      {hero.note || cue ? (
        <div className="space-y-1">
          {hero.note ? <p>{hero.note}</p> : null}
          {cue ? <p className="text-soft">{cue}</p> : null}
        </div>
      ) : null}
      <div className="space-y-1">
        <Verdict level={t.readiness.level}>{t.readiness.label}</Verdict>
        {why.map((x) => (
          <p key={x}>{x}</p>
        ))}
        {s?.if_tired ? <p className="pt-1 text-soft">{s.if_tired}</p> : null}
      </div>
      {hero.lifts ? <Lifts lifts={hero.lifts} /> : null}
      <CheckedIn t={t} onOpen={onCheckIn} />
      {s?.watch_file || !t.checkin.done ? (
        <div className="grid auto-cols-fr grid-flow-col gap-3">
          {s?.watch_file ? <WatchButton open={watch} onToggle={() => setWatch(!watch)} controls="watch-today" /> : null}
          {!t.checkin.done ? (
            <button type="button" onClick={onCheckIn} className={QUIET}>
              Check in
            </button>
          ) : null}
        </div>
      ) : null}
      {watch ? <WatchSteps id="watch-today" day={t.date} /> : null}
    </>
  )
}

function Lifts({ lifts }: { lifts: NonNullable<Hero['lifts']> }) {
  return (
    <ul className="divide-y divide-hairline">
      {lifts.map((l) => (
        <li key={l.name} className="flex items-baseline justify-between gap-4 py-2">
          <span>
            {l.name}
            {l.focus ? <span className="block text-soft">{l.focus}</span> : null}
          </span>
          <span className="shrink-0 font-semibold num">{l.sets}</span>
        </li>
      ))}
    </ul>
  )
}

function Brief({ t, brief, hero }: { t: Today; brief: NonNullable<Today['brief']>; hero: Hero }) {
  // The top of the screen already says the session, its distance and the exercises.
  const said = new Set((hero.lifts ?? []).map((l) => l.name))
  // On an eased day the paces and rep targets don't apply: showing them would contradict the top.
  const plan = (hero.eased ? [] : brief.plan).filter(
    (line) =>
      line &&
      line !== t.session?.detail &&
      !/^(Session|Distance|If you're tired|If it hurts)/.test(line) &&
      !(said.size && (/^Workout /.test(line) || said.has(line.split(': ')[0] ?? ''))),
  )
  // The brief already tells how to run the reps; for the gym only the cue does.
  if (hero.cue && t.session?.kind === 'strength') plan.unshift(hero.cue)
  return (
    <Section title="Before you go">
      {plan.length ? (
        <ul className="space-y-1.5">
          {plan.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      ) : null}
      {brief.readiness.length ? (
        <ul className="mt-3 space-y-1 text-soft">
          {brief.readiness.map((line, i) => (
            <li key={i}>{line}</li>
          ))}
        </ul>
      ) : null}
      <Points items={hero.eased ? brief.adjustments.filter((a) => !a.text.startsWith('Swap the quality')) : brief.adjustments} />
      {brief.focus && !hero.eased ? (
        <ul className="mt-2">
          <PointRow tone={brief.focus.tone} text={brief.focus.text} />
        </ul>
      ) : null}
    </Section>
  )
}

/** After the workout: how it went, then the one thing left to do, the check-in. */
function AfterRun({ t, hero, onCheckIn }: { t: Today; hero: Hero; onCheckIn: () => void }) {
  const s = t.session
  const take = t.take
  // Don't repeat a number the title or the headline already says.
  const stats = take ? take.stats.filter((x) => !`${hero.title} ${hero.sub} ${take.headline}`.includes(x.value)) : []
  return (
    <>
      {take ? (
        <div className="space-y-1">
          <Verdict tone={take.tone}>{take.tag}</Verdict>
          <p>{take.headline}</p>
          {take.planned ? <p className="text-soft">Planned: {take.planned}</p> : null}
        </div>
      ) : null}
      {stats.length ? (
        <dl className="grid grid-cols-3 gap-x-3 gap-y-4">
          {stats.map((x) => (
            <div key={x.label} className="flex flex-col-reverse justify-end">
              <dt className="text-soft">
                {x.label}
                {x.sub ? <span className="block">{x.sub}</span> : null}
              </dt>
              <dd className="font-display text-[1.75rem] leading-tight num">{x.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {t.checkin.done ? (
        <CheckedIn t={t} onOpen={onCheckIn} />
      ) : (
        <button
          type="button"
          onClick={onCheckIn}
          className="h-14 w-full rounded-[14px] bg-sunrise text-[1.125rem] font-semibold text-on-sunrise"
        >
          Check in, 10 seconds
        </button>
      )}
      {s && s.done === false ? (
        <p>
          <span className="font-semibold">Still planned today: {s.title}</span>
          {s.km ? `, ${km(s.km)}` : ''}. You trained, just not this session.
        </p>
      ) : null}
      {take ? <TakeDetails take={take} /> : null}
    </>
  )
}

type Take = NonNullable<Today['take']>

function TakeDetails({ take, brief = false }: { take: Take; brief?: boolean }) {
  return (
    <div>
      <Points items={brief ? take.points.slice(0, 2) : take.points} />
      {!brief && take.intervals ? <RepsTable iv={take.intervals} /> : null}
      {take.next ? (
        <p className="mt-3 text-soft">
          <span className="font-semibold text-ink">Next:</span> {take.next.text}
        </p>
      ) : null}
      {take.run_id != null ? <RunLink id={take.run_id} label="See the run in detail" /> : null}
    </div>
  )
}

/** Before today's session: how the last one went, in short. */
function LastWorkout({ take }: { take: Take }) {
  return (
    <Section title={take.when === 'yesterday' ? "Yesterday's workout" : 'Last workout'}>
      <Verdict tone={take.tone} small>
        {take.tag}
      </Verdict>
      <p className="mt-1">{take.headline}</p>
      {take.planned ? <p className="text-soft">Planned: {take.planned}</p> : null}
      <TakeDetails take={take} brief />
    </Section>
  )
}

/** v3-8a: opens one run (splits, zones, heart-rate drift). A link, so Android's back works. */
function RunLink({ id, label }: { id: number; label: string }) {
  return (
    <a href={`#run-${id}`} className="inline-flex min-h-12 items-center text-ink underline underline-offset-4">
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
        <thead className="text-soft">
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
      <p className="mt-1 text-soft">
        {iv.source === 'workout' ? 'From the workout steps on your watch' : 'From your lap button presses'}
        {iv.rest_s ? `, with recoveries of about ${mmss(iv.rest_s)}` : ''}
      </p>
    </div>
  )
}

function CheckedIn({ t, onOpen }: { t: Today; onOpen: () => void }) {
  const v = t.checkin.values
  if (!t.checkin.done || !v) return null
  const parts = [
    v.rpe != null ? `effort ${v.rpe}/10` : null,
    v.soreness != null ? `soreness ${v.soreness}/10` : null,
    v.fatigue != null ? `tiredness ${v.fatigue}/10` : null,
    v.pain_location ? `pain: ${v.pain_location}` : null,
    v.ill ? 'feeling ill' : null,
  ].filter(Boolean)
  return (
    <div className="flex items-center justify-between gap-3">
      <p>
        <span className="block font-semibold">Checked in</span>
        <span className="text-soft">{parts.length ? parts.join(', ') : 'Saved.'}</span>
      </p>
      <button type="button" onClick={onOpen} className="h-12 shrink-0 rounded-[14px] bg-raised px-5 font-semibold">
        Update
      </button>
    </div>
  )
}

function nextDay(iso: string): string {
  const d = new Date(`${iso}T12:00:00Z`)
  d.setUTCDate(d.getUTCDate() + 1)
  return d.toISOString().slice(0, 10)
}

const FAMILY = {
  run: { icon: Footprints, cls: 'text-run', label: 'Run' },
  strength: { icon: Dumbbell, cls: 'text-strength', label: 'Gym' },
  other: { icon: Bike, cls: 'text-soft', label: 'Cross-training' },
} as const

function Tomorrow({ s, today }: { s: Session | null; today: string }) {
  const [watch, setWatch] = useState(false)
  if (!s) return null
  const f = s.family ? FAMILY[s.family] : null
  const Icon = f?.icon
  return (
    <Section title="Tomorrow">
      <p className="flex items-center gap-3 text-[1.125rem] font-semibold">
        {Icon ? <Icon aria-hidden className={`size-6 shrink-0 ${f.cls}`} /> : null}
        <span>
          {s.title}
          {s.km ? `, ${km(s.km)}` : ''}
        </span>
      </p>
      {s.flexible ? <p className="text-soft">Long run on Friday or Saturday; rest on the other day.</p> : null}
      {s.hint ? <p className="mt-1 text-soft">{s.hint}</p> : null}
      {s.watch_file ? (
        <div className="mt-3 space-y-3">
          <WatchButton open={watch} onToggle={() => setWatch(!watch)} controls="watch-tomorrow" />
          {watch ? <WatchSteps id="watch-tomorrow" day={nextDay(today)} /> : null}
        </div>
      ) : null}
    </Section>
  )
}

/** Where the 7-day HRV sits in the athlete's own range (the only one with a personal range). */
function HrvRange({ value, range }: { value: number; range: [number, number] }) {
  const [lo, hi] = range
  const pad = Math.max(hi - lo, 4) * 0.6
  const from = Math.min(lo - pad, value)
  const at = (v: number) => (100 * (v - from)) / (Math.max(hi + pad, value) - from)
  return (
    <span className="block">
      <span aria-hidden className="relative block h-3">
        <span className="absolute inset-x-0 top-[5px] h-0.5 bg-[#2b3658]" />
        <span
          className="absolute top-0.5 h-2 rounded-full bg-[#4a5c92]"
          style={{ left: `${at(lo)}%`, width: `${at(hi) - at(lo)}%` }}
        />
        <span className="absolute top-0 size-3 -translate-x-1/2 rounded-full bg-ink" style={{ left: `clamp(6px, ${at(value)}%, 100% - 6px)` }} />
      </span>
      <span className="text-soft num">
        yours: {num(lo)} to {num(hi)}
      </span>
    </span>
  )
}

function Recovery({ t }: { t: Today }) {
  const r = t.recovery
  const row = 'grid grid-cols-[7rem_4.5rem_minmax(0,1fr)] items-center py-1.5'
  return (
    <Section title="Recovery">
      <p>{r.title}</p>
      <dl className="mt-1">
        <div className={row}>
          <dt className="text-soft">HRV</dt>
          <dd className="font-semibold num">{r.hrv_7d_ms != null ? `${num(r.hrv_7d_ms)} ms` : 'no data'}</dd>
          <dd>
            {r.hrv_7d_ms != null && r.hrv_range_ms ? (
              <HrvRange value={r.hrv_7d_ms} range={r.hrv_range_ms} />
            ) : (
              <span className="text-soft">your range needs more nights</span>
            )}
          </dd>
        </div>
        <div className={row}>
          <dt className="text-soft">Resting HR</dt>
          <dd className="font-semibold num">{num(r.resting_hr_7d) ?? 'no data'}</dd>
          <dd className="text-soft num">{r.resting_hr_baseline ? `usually ${num(r.resting_hr_baseline)}` : ''}</dd>
        </div>
        <div className={row}>
          <dt className="text-soft">Sleep</dt>
          <dd className="font-semibold num">{r.sleep_7d_h != null ? `${num(r.sleep_7d_h, 1)} h` : 'no data'}</dd>
          <dd className="text-soft">a night</dd>
        </div>
      </dl>
      <p className="mt-1 text-soft">Averages of the last 7 days.</p>
    </Section>
  )
}

/** The last 7 days of workouts, newest first. */
function Recent({ items }: { items: RecentWorkout[] }) {
  return (
    <Section title="Last 7 days">
      {items.length ? (
        <ul className="divide-y divide-hairline">
          {items.map((w) => {
            const f = FAMILY[w.family as keyof typeof FAMILY] ?? { icon: Activity, cls: 'text-soft', label: 'Workout' }
            const Icon = f.icon
            const facts = [
              w.km != null ? `${w.km} km` : null,
              w.minutes != null ? `${w.minutes} min` : null,
              w.pace,
              w.avg_hr != null ? `HR ${w.avg_hr}` : null,
            ].filter(Boolean)
            return (
              <li key={w.id} className="grid grid-cols-[1.5rem_minmax(0,1fr)] gap-x-3 py-3">
                <Icon aria-label={f.label} className={`mt-0.5 size-6 ${f.cls}`} />
                <div>
                  <p className="flex items-baseline justify-between gap-3">
                    <span className="min-w-0 font-semibold">{w.name ?? f.label}</span>
                    <span className="shrink-0 text-soft num">
                      {dayLabel(w.date).slice(0, 3)}
                      {w.time ? ` ${w.time}` : ''}
                    </span>
                  </p>
                  <p className="text-soft num">{facts.join(', ')}</p>
                  {w.detail ? <RunLink id={w.id} label="Run in detail" /> : null}
                </div>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="text-soft">No workouts recorded in the last 7 days.</p>
      )}
    </Section>
  )
}

function Skeleton() {
  return (
    <div className="space-y-4" aria-busy="true" aria-label="Loading today">
      <div className="-mx-4 -mt-[max(1rem,env(safe-area-inset-top))] h-[25rem] bg-[#121838]" />
      <div className="h-8 w-48 rounded-lg bg-surface" />
      <div className="h-14 rounded-[14px] bg-surface" />
      <div className="h-20 rounded-[14px] bg-surface" />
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
