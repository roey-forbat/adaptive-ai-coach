import { useEffect, useState } from 'react'
import { ArrowDown, CheckCircle2, Lightbulb } from 'lucide-react'
import { applyCalendar, dismissProposal, loadProposals, previewProposal } from '../lib/api'
import { dayLabel, km } from '../lib/format'
import type { CalendarPreview, Proposal, ProposedSession } from '../lib/types'
import { Card, Kicker } from './ui'
import PreviewList from './PreviewList'

/**
 * "Coach suggests": the engine's plan changes (src/coach/engine/proposals.py). Nothing
 * changes until the athlete previews the calendar change and presses Apply; Dismiss hides a
 * suggestion for good. Reloads whenever Today's data changes (`stamp`).
 */
export default function Suggestions({ stamp, onApplied }: { stamp: unknown; onApplied: () => void }) {
  const [items, setItems] = useState<Proposal[]>([])
  const [done, setDone] = useState<string | null>(null)

  useEffect(() => {
    let live = true
    void loadProposals().then((p) => live && setItems(p))
    return () => {
      live = false
    }
  }, [stamp])

  const drop = (id: number) => setItems((all) => all.filter((p) => p.id !== id))

  if (!items.length && !done) return null
  return (
    <>
      {done ? (
        <p role="status" className="flex gap-2 px-1">
          <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
          {done}
        </p>
      ) : null}
      {items.map((p) => (
        <SuggestionCard
          key={p.id}
          p={p}
          onDismissed={() => drop(p.id)}
          onApplied={(note) => {
            drop(p.id)
            setDone(note)
            onApplied()
          }}
        />
      ))}
    </>
  )
}

function label(s: ProposedSession): string {
  const dist = km(s.km)
  return dist ? `${s.title} · ${dist}` : s.title
}

function SuggestionCard({
  p,
  onDismissed,
  onApplied,
}: {
  p: Proposal
  onDismissed: () => void
  onApplied: (note: string) => void
}) {
  const [preview, setPreview] = useState<CalendarPreview | null>(null)
  const [busy, setBusy] = useState<'preview' | 'write' | 'dismiss' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const runPreview = async () => {
    setBusy('preview')
    setError(null)
    const r = await previewProposal(p.id)
    setBusy(null)
    if (r.ok) setPreview(r.value)
    else setError(r.reason)
  }

  const write = async () => {
    if (!preview) return
    setBusy('write')
    setError(null)
    const r = await applyCalendar(preview.id)
    setBusy(null)
    setPreview(null)
    if (!r.ok) return setError(r.reason)
    if (r.value.stale || r.value.failed) {
      setError("That event changed in your calendar since the preview, so nothing was written. Preview again.")
      return
    }
    onApplied(`Done: ${dayLabel(p.date)} is now ${label(p.proposed)} in your calendar.`)
  }

  const dismiss = async () => {
    setBusy('dismiss')
    setError(null)
    const r = await dismissProposal(p.id)
    setBusy(null)
    if (r.ok) onDismissed()
    else setError(r.reason)
  }

  return (
    <Card className="border border-sunrise/40">
      <div className="flex items-center gap-2">
        <Lightbulb aria-hidden className="size-5 text-sunrise" />
        <Kicker>Coach suggests · {dayLabel(p.date)}</Kicker>
      </div>
      <h2 className="mt-2 text-[1.125rem] font-semibold leading-snug">{p.title}</h2>
      <p className="mt-1 text-muted">{p.reason}</p>

      <div className="mt-3 rounded-[14px] bg-raised px-3 py-2.5">
        <p>
          <span className="label mr-2 inline-block w-20 text-muted">Planned</span>
          <span className="text-muted line-through decoration-muted/60">{label(p.current)}</span>
        </p>
        <ArrowDown aria-hidden className="my-1 ml-1 size-4 text-muted" />
        <p>
          <span className="label mr-2 inline-block w-20 text-ink">Suggested</span>
          <span className="font-semibold">{label(p.proposed)}</span>
        </p>
        {p.proposed.detail ? <p className="mt-1 text-muted">{p.proposed.detail}</p> : null}
      </div>

      {error ? (
        <p role="alert" className="mt-3 text-caution">
          {error}
        </p>
      ) : null}

      {preview ? (
        <PreviewList
          preview={preview}
          busy={busy === 'write'}
          onWrite={write}
          onCancel={() => setPreview(null)}
          writeLabel="Apply to my calendar"
        />
      ) : (
        <div className="mt-4 grid grid-cols-[1fr_auto] gap-2">
          <button
            type="button"
            onClick={runPreview}
            disabled={busy !== null}
            className="h-12 rounded-[14px] bg-raised font-semibold disabled:text-muted"
          >
            {busy === 'preview' ? 'Reading your calendar…' : 'Preview in calendar'}
          </button>
          <button
            type="button"
            onClick={dismiss}
            disabled={busy !== null}
            className="h-12 rounded-[14px] px-4 font-semibold text-muted"
          >
            {busy === 'dismiss' ? 'Hiding…' : 'Dismiss'}
          </button>
        </div>
      )}
    </Card>
  )
}
