import type { ReactNode } from 'react'
import { AlertTriangle, CheckCircle2, ChevronDown, CircleAlert, Info, type LucideIcon } from 'lucide-react'
import type { Insight, Level, Tone } from '../lib/types'

// Status is never color alone: every tone/level has an icon and words (DESIGN.md).
const TONE = {
  good: { icon: CheckCircle2, cls: 'text-done', label: 'Good' },
  note: { icon: Info, cls: 'text-muted', label: 'Note' },
  warn: { icon: AlertTriangle, cls: 'text-caution', label: 'Watch' },
} as const

const LEVEL = {
  green: { icon: CheckCircle2, cls: 'text-done border-done/40' },
  amber: { icon: AlertTriangle, cls: 'text-caution border-caution/40' },
  red: { icon: CircleAlert, cls: 'text-alert border-alert/40' },
} as const

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <section className={`rounded-[20px] bg-surface p-5 ${className}`}>{children}</section>
}

/** The heading of a card. */
export function Kicker({ children }: { children: ReactNode }) {
  return <h2 className="text-[1.125rem] leading-snug font-semibold">{children}</h2>
}

/** A block of a screen: a plain heading on the night ground, no box (DESIGN.md, "Horizon"). */
export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h2 className="mb-2 text-[1.375rem] leading-tight font-semibold">{title}</h2>
      {children}
    </section>
  )
}

/** One line that opens in place, on the night ground: tools and long reference texts. */
export function Fold({
  title,
  sub,
  icon: Icon,
  open = false,
  children,
}: {
  title: string
  sub?: ReactNode
  icon?: LucideIcon
  open?: boolean
  children: ReactNode
}) {
  return (
    <details open={open} className="group border-b border-hairline">
      <summary className="flex min-h-16 cursor-pointer list-none items-center gap-3 py-3">
        {Icon ? <Icon aria-hidden className="size-6 shrink-0 text-soft" /> : null}
        <span className="min-w-0 flex-1">
          <span className="block text-[1.125rem] leading-snug font-semibold">{title}</span>
          {sub ? <span className="block text-soft">{sub}</span> : null}
        </span>
        <ChevronDown aria-hidden className="size-5 shrink-0 text-soft transition group-open:rotate-180" />
      </summary>
      <div className="pb-6">{children}</div>
    </details>
  )
}

/** The answer to "am I OK" / "how did it go": an icon and words in the status color. */
export function Verdict({
  level,
  tone,
  small = false,
  children,
}: {
  level?: Level
  tone?: Tone
  small?: boolean
  children: ReactNode
}) {
  const v = level ? LEVEL[level] : TONE[tone ?? 'note']
  const Icon = v.icon
  // The color only (LEVEL also carries a border for the pill).
  const ink = v.cls.split(' ')[0]!.replace('text-muted', 'text-ink')
  return (
    <p className={`flex items-center gap-2.5 font-semibold ${small ? 'text-[1.125rem]' : 'text-[1.5rem] leading-8'} ${ink}`}>
      <Icon aria-hidden className={small ? 'size-5 shrink-0' : 'size-[1.625rem] shrink-0'} strokeWidth={2.2} />
      {children}
    </p>
  )
}

export function Points({ items }: { items: Insight[] }) {
  if (!items.length) return null
  return (
    <ul className="mt-3 space-y-2">
      {items.map((p, i) => (
        <PointRow key={i} tone={p.tone} text={p.text} />
      ))}
    </ul>
  )
}

export function PointRow({ tone, text }: { tone: Tone; text: string }) {
  const t = TONE[tone]
  const Icon = t.icon
  return (
    <li className="flex gap-3 rounded-[14px] bg-raised px-3 py-2.5">
      <Icon aria-label={t.label} className={`mt-0.5 size-5 shrink-0 ${t.cls}`} strokeWidth={2.2} />
      <span>{text}</span>
    </li>
  )
}

export function LevelPill({ level, label }: { level: Level; label: string }) {
  const l = LEVEL[level]
  const Icon = l.icon
  return (
    <span className={`inline-flex items-center gap-2 rounded-full border px-3 py-1.5 font-semibold ${l.cls}`}>
      <Icon aria-hidden className="size-5" strokeWidth={2.2} />
      {label}
    </span>
  )
}

export function TagPill({ tone, children }: { tone: Tone; children: ReactNode }) {
  const t = TONE[tone]
  const Icon = t.icon
  return (
    <span className={`inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full bg-raised px-3 py-1 label ${t.cls}`}>
      <Icon aria-hidden className="size-4" strokeWidth={2.4} />
      {children}
    </span>
  )
}

export function Stat({ value, label, sub }: { value: string | null; label: string; sub?: string | null }) {
  return (
    <div>
      <p className="font-display text-[1.75rem] leading-tight num">{value ?? '–'}</p>
      <p className="leading-snug text-soft">
        {label}
        {sub ? <span className="block">{sub}</span> : null}
      </p>
    </div>
  )
}

export const INPUT =
  'h-12 w-full rounded-[8px] border border-field-edge bg-night px-3 text-ink [color-scheme:dark]'

export function Field({ label, hint, children }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <label className="block">
      <span className="mb-1 block font-semibold">{label}</span>
      {children}
      {hint ? <span className="mt-1 block text-muted">{hint}</span> : null}
    </label>
  )
}
