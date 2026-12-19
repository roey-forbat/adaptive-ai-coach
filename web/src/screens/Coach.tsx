import { useCallback, useEffect, useState } from 'react'
import { CalendarCheck2, ClipboardCopy, History, MessageCircle } from 'lucide-react'
import { goSignIn, loadCached, SignInExpired } from '../lib/api'
import { dateRange, dayLabel } from '../lib/format'
import type { ChangeEffect, CoachData, Review } from '../lib/types'
import { Card, Kicker, Points, Stat, TagPill } from '../components/ui'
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
      <div className="space-y-4 pt-2" aria-busy="true" aria-label="Loading the review">
        <div className="h-8 w-32 rounded bg-surface" />
        <div className="h-80 rounded-[20px] bg-surface" />
      </div>
    )
  }
  if (state.kind === 'error') {
    return (
      <div className="pt-8">
        <Card>
          <h1 className="font-display text-[1.75rem]">No review</h1>
          <p className="mt-2 text-muted">{state.message}</p>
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
  const saturday = new Date(`${d.today}T12:00:00`).getDay() === 6
  const posted = d.last_week && d.posted === d.last_week.end
  return (
    <div className="space-y-4 pt-2">
      <header>
        <h1 className="font-display text-[1.75rem] leading-tight">Coach</h1>
        <p className="text-muted">
          Rule-based and free. The Saturday review is also posted to your calendar at 17:30.
          {state.offline ? ' Offline copy.' : ''}
        </p>
      </header>
      {d.chat_url ? <ChatCard url={d.chat_url} /> : null}
      {!d.available ? (
        <Card>
          <p className="text-muted">No training program is loaded, so there's no weekly review yet.</p>
        </Card>
      ) : null}
      {d.this_week ? <ReviewCard r={d.this_week} title={saturday ? "This week's review" : 'Your week so far'} /> : null}
      {d.last_week ? (
        <ReviewCard
          r={d.last_week}
          title="Last week's review"
          footer={posted ? `Posted to your Google Calendar · ${dayLabel(d.last_week.end)}` : null}
        />
      ) : null}
      {d.changes && d.changes.length ? <ChangesCard changes={d.changes} /> : null}
      <SummaryCard summary={d.summary} />
      <NotificationsCard />
    </div>
  )
}

function ChatCard({ url }: { url: string }) {
  return (
    <Card>
      <Kicker>Talk to your coach</Kicker>
      <p className="mt-2">
        Injured, tired, or the plan feels too easy? Talk it through. The coach suggests changes to the training in your
        calendar, and only your click applies them. It runs on your own Claude plan, so it costs nothing extra.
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
      <p className="mt-2 text-muted">Opens claude.ai. Copy your training summary below and paste it in the chat so the coach sees your numbers.</p>
    </Card>
  )
}

function value(v: number | null, unit: string): string {
  if (v === null) return '–'
  return unit === '/10' ? `${v}/10` : `${v} ${unit}`
}

/** v3-7: each recent change you approved, with the week before and after it. */
function ChangesCard({ changes }: { changes: ChangeEffect[] }) {
  return (
    <Card>
      <div className="flex items-center gap-2">
        <History aria-hidden className="size-5 text-muted" />
        <Kicker>After your changes</Kicker>
      </div>
      <ul className="mt-3 space-y-4">
        {changes.map((c) => (
          <li key={`${c.day}-${c.kind}`}>
            <p className="font-semibold">
              {c.label} · {dayLabel(c.day)}
            </p>
            {c.title ? <p className="text-muted line-clamp-2">{c.title}</p> : null}
            {c.status === 'too_early' ? (
              <p className="mt-1 text-muted">Too early to compare: check back in a few days.</p>
            ) : (
              <>
                <table className="mt-2 w-full text-left">
                  <thead className="label text-muted">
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
      <p className="mt-3 text-muted">
        Before and after, not proof of cause: sleep, work and weather change too.
      </p>
    </Card>
  )
}

function ReviewCard({ r, title, footer }: { r: Review; title: string; footer?: string | null }) {
  return (
    <Card>
      <div className="flex items-start justify-between gap-2">
        <Kicker>
          {title} · Week {r.week} of {r.of}
        </Kicker>
        <TagPill tone={r.tone}>{r.tone === 'good' ? 'On track' : r.tone === 'warn' ? 'Watch' : 'Note'}</TagPill>
      </div>
      <p className="text-muted">
        {dateRange(r.start, r.end)} · {r.phase}
      </p>
      <h2 className="mt-2 text-[1.125rem] font-semibold leading-snug">{r.headline}</h2>
      {r.stats.length ? (
        <div className="mt-3 grid grid-cols-2 gap-2">
          {r.stats.map((s) => (
            <Stat key={s.label} value={s.value} label={s.label} sub={s.sub} />
          ))}
        </div>
      ) : null}
      {r.went_well.length ? (
        <>
          <p className="label mt-4 text-muted">What went well</p>
          <Points items={r.went_well} />
        </>
      ) : null}
      {r.watch.length ? (
        <>
          <p className="label mt-4 text-muted">To watch</p>
          <Points items={r.watch} />
        </>
      ) : null}
      {r.next ? (
        <>
          <p className="label mt-4 text-muted">
            Next week · Week {r.next.week} · {r.next.phase}
            {r.next.target_km ? ` · ${r.next.target_km} km` : ''}
          </p>
          <ul className="mt-2 space-y-1">
            {r.next.sessions.map((s) => (
              <li key={s.date + s.text}>
                <span className="label mr-2 text-muted">{dayLabel(s.date)}</span>
                {s.text}
              </li>
            ))}
          </ul>
        </>
      ) : null}
      {r.suggestions.length ? (
        <>
          <p className="label mt-4 text-muted">Suggestions</p>
          <Points items={r.suggestions} />
        </>
      ) : null}
      {footer ? (
        <p className="mt-4 flex gap-2 text-muted">
          <CalendarCheck2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
          {footer}
        </p>
      ) : null}
    </Card>
  )
}

function SummaryCard({ summary }: { summary: string }) {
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
    <Card>
      <Kicker>Ask Claude about your training</Kicker>
      <p className="mt-2">
        Copy a summary of your numbers and paste it into a chat at claude.ai, then ask anything. It holds numbers only:
        no names, titles or places. The app itself makes no AI calls and costs nothing.
      </p>
      <button type="button" onClick={copy} className="mt-4 flex h-12 w-full items-center justify-center gap-2 rounded-[14px] bg-raised font-semibold">
        <ClipboardCopy aria-hidden className="size-5" />
        Copy my training summary
      </button>
      <p role="status" className="mt-2 text-muted">
        {copied === 'yes' ? 'Copied. Paste it into your Claude chat.' : copied === 'no' ? "Couldn't copy here: open the table below and copy it by hand." : ''}
      </p>
      {copied === 'no' ? (
        <textarea readOnly value={summary} className="mt-2 h-40 w-full rounded-[8px] border border-field-edge bg-night p-2 text-ink" />
      ) : null}
    </Card>
  )
}
