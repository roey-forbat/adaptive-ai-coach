import { KeyRound } from 'lucide-react'
import type { Today } from '../lib/types'

/** The Garmin key expires at most a year after it was made; only the athlete can replace it. */
export default function GarminKeyNotice({ n }: { n: NonNullable<Today['garmin_key']> }) {
  const tone = n.state === 'expired' ? 'border-alert/40' : 'border-caution/40'
  const ink = n.state === 'expired' ? 'text-alert' : 'text-caution'
  return (
    <section role="status" className={`rounded-[20px] border bg-surface p-5 ${tone}`}>
      <p className={`flex items-center gap-2 font-semibold ${ink}`}>
        <KeyRound size={20} aria-hidden /> {n.title}
      </p>
      <p className="mt-2">{n.text}</p>
      <ol className="mt-3 list-decimal space-y-1 pl-5 text-muted">
        <li>
          Make a new key on{' '}
          <a className="text-ink underline underline-offset-4" href={n.url} target="_blank" rel="noreferrer">
            Garmin Connect
          </a>{' '}
          and choose 365 days. It is shown once.
        </li>
        <li>
          On your PC, open <span className="text-ink">replace_garmin_key.cmd</span> in the coach's{' '}
          <span className="text-ink">scripts</span> folder and paste the key there.
        </li>
      </ol>
    </section>
  )
}
