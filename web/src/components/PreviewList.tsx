import { CheckCircle2, ChevronDown } from 'lucide-react'
import { dateRange, dayLabel } from '../lib/format'
import type { CalendarPreview } from '../lib/types'

const ACTION = { create: 'New', update: 'Update', unchanged: 'Up to date' } as const
const WEEKDAY = ['Mondays', 'Tuesdays', 'Wednesdays', 'Thursdays', 'Fridays', 'Saturdays', 'Sundays']

/** A calendar preview (what would be created / updated), then one click to write it. */
export default function PreviewList({
  preview,
  busy,
  onWrite,
  onCancel,
  writeLabel,
}: {
  preview: CalendarPreview
  busy: boolean
  onWrite: () => void
  onCancel: () => void
  writeLabel?: string
}) {
  const c = preview.counts
  return (
    <div className="mt-4">
      <p className="font-semibold">
        {dateRange(preview.start, preview.end)}: {c.create} new · {c.update} to update · {c.unchanged} up to date
      </p>
      <ul className="mt-2 max-h-[50dvh] space-y-1 overflow-y-auto">
        {preview.changes.map((ch) => (
          <li key={`${ch.date}-${ch.title}`}>
            <details className="group rounded-[14px] bg-raised px-3 py-2">
              <summary className="flex min-h-10 cursor-pointer list-none items-center gap-2">
                <span className={`label w-20 shrink-0 ${ch.action === 'unchanged' ? 'text-muted' : 'text-ink'}`}>
                  {ACTION[ch.action]}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="text-muted">{dayLabel(ch.date)} · </span>
                  {ch.title}
                </span>
                <ChevronDown aria-hidden className="size-5 shrink-0 text-muted transition group-open:rotate-180" />
              </summary>
              <p className="mt-2 text-muted">
                {ch.time}
                {ch.current && ch.current !== ch.title ? ` · now: ${ch.current}` : ''}
              </p>
              <pre className="mt-2 whitespace-pre-wrap font-sans text-ink">{ch.description}</pre>
            </details>
          </li>
        ))}
      </ul>

      {preview.leftovers && preview.leftovers.count > 0 ? (
        <div className="mt-3 rounded-[14px] bg-raised px-3 py-2.5">
          <p>
            {preview.leftovers.count} event{preview.leftovers.count === 1 ? '' : 's'} no longer fit the plan; remove{' '}
            {preview.leftovers.count === 1 ? 'it' : 'them'} in Google Calendar if you don't need{' '}
            {preview.leftovers.count === 1 ? 'it' : 'them'}. The app doesn't delete events.
          </p>
          {preview.leftovers.series.map((s) => (
            <p key={`${s.title}-${s.weekday}`} className="mt-1 text-muted">
              Your repeating "{s.title}" on {WEEKDAY[s.weekday]} is still there ({s.count} in these weeks).
            </p>
          ))}
        </div>
      ) : null}

      {preview.pending === 0 ? (
        <p role="status" className="mt-3 flex gap-2">
          <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
          Your calendar already matches the plan.
        </p>
      ) : preview.can_write ? (
        <div className="mt-4 grid gap-2">
          <button
            type="button"
            onClick={onWrite}
            disabled={busy}
            className="h-14 w-full rounded-[14px] bg-sunrise text-[1.125rem] font-semibold text-on-sunrise disabled:bg-raised disabled:text-muted"
          >
            {busy
              ? 'Writing…'
              : (writeLabel ?? `Write ${preview.pending} change${preview.pending === 1 ? '' : 's'} to my calendar`)}
          </button>
          <button type="button" onClick={onCancel} disabled={busy} className="h-12 w-full rounded-[14px] bg-raised font-semibold">
            Cancel
          </button>
        </div>
      ) : (
        <p className="mt-3 text-caution">Calendar write access isn't set up, so these can't be written from here.</p>
      )}
    </div>
  )
}
