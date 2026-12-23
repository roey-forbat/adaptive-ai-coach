import { useEffect, useState } from 'react'
import { CheckCircle2, Lightbulb } from 'lucide-react'
import { applyCalendar, dismissProposal, loadProposals, previewProposal } from '../lib/api'
import { dayLabel, km } from '../lib/format'
import type { CalendarPreview, Proposal, ProposedSession } from '../lib/types'
import { compare, filled } from '../lib/horizon'
import { Card } from './ui'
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
  return dist ? `${s.title}, ${dist}` : s.title
}

/** The two sessions on one scale: dotted is the plan, solid is the suggestion. */
function Compare({ p }: { p: Proposal }) {
  const { current: a, proposed: b } = p
  if (!a.hills?.length || !b.hills?.length) return null
  const [planned, suggested] = compare({ hills: a.hills, km: a.km }, { hills: b.hills, km: b.km }, 326, 64)
  return (
    <svg
      role="img"
      aria-label="The planned session as a dotted line, the suggested one solid."
      viewBox="0 0 326 66"
      preserveAspectRatio="none"
      className="mt-3 block h-[66px] w-full border-b-2 border-[#2b3658]"
    >
      <path d={filled(suggested, 64)} fill="var(--color-run)" />
      <path
        d={planned}
        fill="none"
        stroke="#dbe2f0"
        strokeWidth="2"
        strokeDasharray="3 6"
        vectorEffect="non-scaling-stroke"
      />
    </svg>
  )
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
    <Card>
      <p className="flex items-center gap-2 text-soft">
        <Lightbulb aria-hidden className="size-5 shrink-0 text-sunrise" />
        Coach suggests for {dayLabel(p.date)}
      </p>
      <h2 className="mt-2 text-[1.375rem] leading-tight font-semibold">{p.title}</h2>
      <Compare p={p} />
      <dl className="mt-3 grid grid-cols-[6rem_minmax(0,1fr)] gap-y-1">
        <dt className="text-soft">Planned</dt>
        <dd className="text-soft">{label(p.current)}</dd>
        <dt>Suggested</dt>
        <dd className="font-semibold">{label(p.proposed)}</dd>
      </dl>
      {p.proposed.detail ? <p className="mt-1 text-soft">{p.proposed.detail}</p> : null}
      <p className="mt-3">{p.reason}</p>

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
