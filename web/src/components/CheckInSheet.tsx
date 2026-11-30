import { useEffect, useRef, useState } from 'react'
import { X } from 'lucide-react'
import { saveCheckIn } from '../lib/api'
import { hasAnswer } from '../lib/format'
import type { CheckInBody, Today } from '../lib/types'

const ZERO_TO_TEN = Array.from({ length: 11 }, (_, i) => i)
const ONE_TO_TEN = ZERO_TO_TEN.slice(1)

/** The 10-second check-in. Every scale starts blank: only what you tap is saved
 *  (UX audit FORM-01). 48px chips, the save button in thumb reach (A11Y-02). */
export default function CheckInSheet({
  t,
  onClose,
  onSaved,
}: {
  t: Today
  onClose: () => void
  onSaved: (next: Today) => void
}) {
  const prev = t.checkin.values
  const [form, setForm] = useState<CheckInBody>({
    rpe: prev?.rpe ?? null,
    soreness: prev?.soreness ?? null,
    fatigue: prev?.fatigue ?? null,
    pain: prev?.pain_location ?? null,
    ill: prev?.ill ?? false,
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const closeRef = useRef(onClose)
  useEffect(() => {
    closeRef.current = onClose
  }, [onClose])

  // Android back closes the sheet instead of leaving the app.
  useEffect(() => {
    window.history.pushState({ sheet: 'checkin' }, '')
    const onPop = () => closeRef.current()
    window.addEventListener('popstate', onPop)
    document.body.style.overflow = 'hidden'
    return () => {
      window.removeEventListener('popstate', onPop)
      document.body.style.overflow = ''
    }
  }, [])

  const close = () => window.history.back() // fires popstate -> onClose

  const set = <K extends keyof CheckInBody>(key: K, value: CheckInBody[K]) =>
    setForm((f) => ({ ...f, [key]: value }))

  const submit = async () => {
    setSaving(true)
    setError(null)
    const result = await saveCheckIn(form)
    setSaving(false)
    if (result.ok) {
      window.history.back()
      onSaved(result.today)
    } else {
      setError(result.reason)
    }
  }

  const ready = hasAnswer(form)
  return (
    <div className="fixed inset-0 z-20 flex flex-col justify-end">
      <button type="button" aria-label="Close check-in" onClick={close} className="absolute inset-0 bg-night/80" />
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="checkin-title"
        className="relative mx-auto max-h-[92dvh] w-full max-w-[640px] overflow-y-auto rounded-t-[20px] bg-surface px-4 pt-4 pb-[calc(1rem+env(safe-area-inset-bottom))]"
      >
        <div className="flex items-center justify-between">
          <h2 id="checkin-title" className="font-display text-[1.75rem]">
            Check-in
          </h2>
          <button type="button" onClick={close} aria-label="Close" className="flex size-12 items-center justify-center rounded-full bg-raised">
            <X aria-hidden className="size-6" />
          </button>
        </div>
        <p className="text-muted">Tap a number for each question you want to answer. Skipped ones stay blank.</p>

        {t.checkin.trained ? (
          <Scale
            label="How hard did today's workout feel?"
            help="1 = very easy, 10 = all-out"
            options={ONE_TO_TEN}
            value={form.rpe}
            onChange={(v) => set('rpe', v)}
          />
        ) : null}
        <Scale
          label="Muscle soreness"
          help="0 = none"
          options={ZERO_TO_TEN}
          value={form.soreness}
          onChange={(v) => set('soreness', v)}
        />
        <Scale
          label="How tired are you?"
          help="0 = fresh"
          options={ZERO_TO_TEN}
          value={form.fatigue}
          onChange={(v) => set('fatigue', v)}
        />

        <fieldset className="mt-5">
          <legend className="font-semibold">Any pain?</legend>
          <div className="mt-2 flex flex-wrap gap-2">
            {[null, ...t.checkin.pain_areas].map((area) => (
              <Chip key={area ?? 'none'} selected={form.pain === area} onClick={() => set('pain', area)}>
                {area ?? 'No pain'}
              </Chip>
            ))}
          </div>
        </fieldset>

        <div className="mt-5">
          <Chip selected={form.ill} onClick={() => set('ill', !form.ill)} wide>
            {form.ill ? 'Feeling ill ✓' : 'Feeling ill?'}
          </Chip>
        </div>

        {error ? (
          <p role="alert" className="mt-4 text-caution">
            {error}
          </p>
        ) : null}
        <button
          type="button"
          disabled={!ready || saving}
          onClick={submit}
          className="mt-5 h-14 w-full rounded-[14px] bg-sunrise text-[1.125rem] font-semibold text-on-sunrise disabled:bg-raised disabled:text-muted"
        >
          {saving ? 'Saving…' : ready ? 'Save check-in' : 'Tap an answer to save'}
        </button>
      </div>
    </div>
  )
}

function Scale({
  label,
  help,
  options,
  value,
  onChange,
}: {
  label: string
  help: string
  options: number[]
  value: number | null
  onChange: (v: number | null) => void
}) {
  return (
    <fieldset className="mt-5">
      <legend className="font-semibold">
        {label} <span className="font-normal text-muted">({help})</span>
      </legend>
      <div className="mt-2 flex flex-wrap gap-2">
        {options.map((n) => (
          <Chip key={n} selected={value === n} onClick={() => onChange(value === n ? null : n)} round>
            {n}
          </Chip>
        ))}
      </div>
    </fieldset>
  )
}

function Chip({
  selected,
  onClick,
  children,
  round = false,
  wide = false,
}: {
  selected: boolean
  onClick: () => void
  children: React.ReactNode
  round?: boolean
  wide?: boolean
}) {
  const shape = round ? 'size-12 rounded-full num' : `h-12 rounded-full px-4 ${wide ? 'w-full' : ''}`
  const look = selected ? 'bg-ink text-night border-ink' : 'bg-night text-ink border-field-edge'
  return (
    <button type="button" aria-pressed={selected} onClick={onClick} className={`border font-semibold ${shape} ${look}`}>
      {children}
    </button>
  )
}
