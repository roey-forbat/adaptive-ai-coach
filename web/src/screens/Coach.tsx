import { useCallback, useEffect, useState } from 'react'
import { CalendarCheck2, ClipboardCopy, History, MessageCircle } from 'lucide-react'
import { goSignIn, loadCached, SignInExpired } from '../lib/api'
import { dateRange, dayLabel } from '../lib/format'
import type { ChangeEffect, CoachData, Review } from '../lib/types'
import { Card, Fold, Points, Section, Stat } from '../components/ui'
import { SceneSkeleton } from '../components/Horizon'
import { CoachScene } from '../components/Scenes'
import NotificationsCard from '../components/NotificationsCard'

export default function CoachScreen() {
  const [state, setState] = useState<
    | { kind: 'loading' }
    | { kind: 'ready'; data: CoachData; offline: boolean }
    | { kind: 'error'; message: string; signin: boolean }
  >({ kind: 'loading' })

  const load = useCallback(async () => {
    try {
      const { value, offline } = await loadCached<CoachData>('/api/coach', 'coach.coach.v1')
      setState({ kind: 'ready', data: value, offline })
    } catch (e) {
      setState({
        kind: 'error',
        signin: e instanceof SignInExpired,
        message: e instanceof SignInExpired ? 'Your Google sign-in expired.' : "Can't load the review.",
      })
    }
  }, [])

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load()
  }, [load])

  if (state.kind === 'loading') {
    return (
      <SceneSkeleton label="Loading the review" />
    )
  }
  if (state.kind === 'error') {
    return (
      <div className="pt-8">
        <Card>
          <h1 className="font-display text-[1.75rem]">No review</h1>
          <p className="mt-2 text-soft">{state.message}</p>
          {state.signin ? (
            <button type="button" onClick={() => goSignIn()} className="mt-4 h-14 w-full rounded-[14px] bg-sunrise font-semibold text-on-sunrise">
              Sign in again
            </button>
          ) : null}
        </Card>
      </div>
    )
  }

  const d = state.data
  const weekday = new Date(`${d.today}T12:00:00`).getDay()
  const posted = d.last_week && d.posted === d.last_week.end
  return (
    <div className="space-y-8">
      <CoachScene d={d} offline={state.offline} />
      {d.this_week ? <ReviewBody r={d.this_week} title={weekday === 6 ? "This week's review" : 'Your week so far'} /> : null}
      {!d.available ? <p className="text-soft">No training program is loaded, so there's no weekly review yet.</p> : null}
      {d.chat_url ? <Chat url={d.chat_url} /> : null}
      <Section title="More">
        {d.last_week ? (
          // On Sunday the week that just ended is the news.
          <Fold icon={CalendarCheck2} title="Last week's review" sub={d.last_week.headline} open={weekday === 0}>
            <ReviewBody r={d.last_week} />
            {posted ? <p className="mt-4 text-soft">Posted to your Google Calendar on {dayLabel(d.last_week.end)}.</p> : null}
          </Fold>
        ) : null}
        {d.changes && d.changes.length ? <Changes changes={d.changes} /> : null}
        <Summary summary={d.summary} />
        <NotificationsCard />
      </Section>
      <p className="text-soft">
        The review follows fixed rules and is free. It is also posted to your calendar every Saturday at 17:30.
      </p>
    </div>
  )
}

function Chat({ url }: { url: string }) {
  return (
    <Section title="Talk to your coach">
      <p>
        Injured, tired, or the plan feels too easy? Talk it through. The coach suggests changes to the training in your
        calendar, and only your click applies them.
      </p>
      <a
        href={url}
        target="_blank"
        rel="noopener noreferrer"
        className="mt-4 flex h-14 w-full items-center justify-center gap-2 rounded-[14px] bg-sunrise font-semibold text-on-sunrise"
      >
        <MessageCircle aria-hidden className="size-5" />
        Open the coach chat
      </a>
      <p className="mt-2 text-soft">
        Opens claude.ai on your own Claude plan, at no extra cost. Copy your training summary below and paste it there, so
        the coach sees your numbers.
      </p>
    </Section>
  )
}

function value(v: number | null, unit: string): string {
  if (v === null) return '–'
  return unit === '/10' ? `${v}/10` : `${v} ${unit}`
}

/** v3-7: each recent change you approved, with the week before and after it. */
function Changes({ changes }: { changes: ChangeEffect[] }) {
  return (
    <Fold icon={History} title="After your changes" sub="The week before and after each one">
      <ul className="space-y-4">
        {changes.map((c) => (
          <li key={`${c.day}-${c.kind}`}>
            <p className="font-semibold">
              {c.label}, {dayLabel(c.day)}
            </p>
            {c.title ? <p className="text-soft line-clamp-2">{c.title}</p> : null}
            {c.status === 'too_early' ? (
              <p className="mt-1 text-soft">Too early to compare: check back in a few days.</p>
            ) : (
              <>
                <table className="mt-2 w-full text-left">
                  <thead className="label text-soft">
                    <tr>
                      <th className="font-normal" scope="col">
                        <span className="sr-only">Measure</span>
                      </th>
                      <th className="font-normal" scope="col">
                        Week before
                      </th>
                      <th className="font-normal" scope="col">
                        {c.status === 'partial' ? `After (${c.days_after} days)` : 'Week after'}
                      </th>
                    </tr>
                  </thead>
                  <tbody>
                    {c.metrics.map((m) => (
                      <tr key={m.key}>
                        <th scope="row" className="py-0.5 pr-2 font-normal">
                          {m.label}
                        </th>
                        <td className="num">{value(m.before, m.unit)}</td>
                        <td className="num">{value(m.after, m.unit)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
          </li>
        ))}
      </ul>
      <p className="mt-3 text-soft">
        Before and after, not proof of cause: sleep, work and weather change too.
      </p>
    </Fold>
  )
}

function ReviewBody({ r, title }: { r: Review; title?: string }) {
  const part = 'mt-6 text-[1.125rem] font-semibold'
  const body = (
    <>
      <p className="text-soft">{dateRange(r.start, r.end)}</p>
      {r.stats.length ? (
        <div className="mt-3 grid grid-cols-2 gap-x-3 gap-y-5">
          {r.stats.map((s) => (
            <Stat key={s.label} value={s.value} label={s.label} sub={s.sub} />
          ))}
        </div>
      ) : null}
      {r.went_well.length ? (
        <>
          <h3 className={part}>What went well</h3>
          <Points items={r.went_well} />
        </>
      ) : null}
      {r.watch.length ? (
        <>
          <h3 className={part}>To watch</h3>
          <Points items={r.watch} />
        </>
      ) : null}
      {r.suggestions.length ? (
        <>
          <h3 className={part}>Suggestions</h3>
          <Points items={r.suggestions} />
        </>
      ) : null}
      {r.next ? (
        <>
          <h3 className={part}>Next week</h3>
          <p className="text-soft num">
            Week {r.next.week}, {r.next.phase.toLowerCase()}
            {r.next.target_km ? `, ${r.next.target_km} km` : ''}
          </p>
          <ul className="mt-1 divide-y divide-hairline">
            {r.next.sessions.map((s) => (
              <li key={s.date + s.text} className="grid grid-cols-[2.75rem_minmax(0,1fr)] gap-x-3 py-2">
                <span className="text-soft">{dayLabel(s.date).slice(0, 3)}</span>
                <span>{s.text}</span>
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </>
  )
  return title ? <Section title={title}>{body}</Section> : body
}

function Summary({ summary }: { summary: string }) {
  const [copied, setCopied] = useState<'yes' | 'no' | null>(null)
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(summary)
      setCopied('yes')
    } catch {
      setCopied('no')
    }
  }
  return (
    <Fold icon={ClipboardCopy} title="Copy my training summary" sub="Numbers only, to paste into a Claude chat">
      <p>
        Copy a summary of your numbers and paste it into a chat at claude.ai, then ask anything. It holds numbers only:
        no names, titles or places. The app itself makes no AI calls and costs nothing.
      </p>
      <button type="button" onClick={copy} className="mt-4 flex h-12 w-full items-center justify-center gap-2 rounded-[14px] bg-raised font-semibold">
        <ClipboardCopy aria-hidden className="size-5" />
        Copy my training summary
      </button>
      <p role="status" className="mt-2 text-soft">
        {copied === 'yes' ? 'Copied. Paste it into your Claude chat.' : copied === 'no' ? "Couldn't copy here: copy the text below by hand." : ''}
      </p>
      {copied === 'no' ? (
        <textarea readOnly value={summary} className="mt-2 h-40 w-full rounded-[8px] border border-field-edge bg-night p-2 text-ink" />
      ) : null}
    </Fold>
  )
}
