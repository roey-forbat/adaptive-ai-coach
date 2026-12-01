import { useEffect, useState } from 'react'
import { Bell, BellOff, CheckCircle2 } from 'lucide-react'
import { pushState, sendTest, turnOff, turnOn, type PushState } from '../lib/push'
import { Card, Kicker } from './ui'

/**
 * Notifications on/off for this phone (v2-4). Android's permission prompt appears only after
 * a tap on "Turn on", never on page load.
 */
export default function NotificationsCard() {
  const [state, setState] = useState<PushState | null>(null)
  const [busy, setBusy] = useState<'on' | 'off' | 'test' | null>(null)
  const [note, setNote] = useState<{ tone: 'ok' | 'warn'; text: string } | null>(null)

  useEffect(() => {
    let live = true
    void pushState().then((s) => live && setState(s))
    return () => {
      live = false
    }
  }, [])

  if (state === null) return null

  const act = async (what: 'on' | 'off' | 'test') => {
    setBusy(what)
    setNote(null)
    if (what === 'test') {
      const r = await sendTest()
      setNote(r.ok ? { tone: 'ok', text: 'Test sent: it should appear in a few seconds.' } : { tone: 'warn', text: r.reason })
    } else {
      const r = what === 'on' && 'key' in state ? await turnOn(state.key) : await turnOff()
      if (!r.ok) setNote({ tone: 'warn', text: r.reason })
      setState(await pushState())
    }
    setBusy(null)
  }

  return (
    <Card>
      <div className="flex items-center gap-2">
        {state.kind === 'on' ? (
          <Bell aria-hidden className="size-5 text-sunrise" />
        ) : (
          <BellOff aria-hidden className="size-5 text-muted" />
        )}
        <Kicker>Notifications</Kicker>
      </div>
      <p className="mt-2 text-muted">
        The 05:30 brief on training days and a 17:30 check-in reminder (skipped once you've checked in). The lock
        screen shows the session's name only.
      </p>

      {state.kind === 'unsupported' ? (
        <p className="mt-3 text-caution">
          This browser can't show notifications. Open the installed app (Chrome ⋮ → Add to Home screen) and try
          there.
        </p>
      ) : null}
      {state.kind === 'unavailable' ? (
        <p className="mt-3 text-muted">Notifications aren't set up on the server yet.</p>
      ) : null}
      {state.kind === 'blocked' ? (
        <p className="mt-3 text-caution">
          Notifications are blocked for this app. Allow them in Android Settings → Apps → Coach → Notifications,
          then come back here.
        </p>
      ) : null}

      {state.kind === 'off' ? (
        <button
          type="button"
          onClick={() => void act('on')}
          disabled={busy !== null}
          className="mt-4 h-12 w-full rounded-[14px] bg-raised font-semibold disabled:text-muted"
        >
          {busy === 'on' ? 'Turning on…' : 'Turn on notifications'}
        </button>
      ) : null}

      {state.kind === 'on' ? (
        <>
          <p role="status" className="mt-3 flex gap-2">
            <CheckCircle2 aria-hidden className="mt-0.5 size-5 shrink-0 text-done" />
            On for this phone.
          </p>
          <div className="mt-4 grid grid-cols-[1fr_auto] gap-2">
            <button
              type="button"
              onClick={() => void act('test')}
              disabled={busy !== null}
              className="h-12 rounded-[14px] bg-raised font-semibold disabled:text-muted"
            >
              {busy === 'test' ? 'Sending…' : 'Send a test'}
            </button>
            <button
              type="button"
              onClick={() => void act('off')}
              disabled={busy !== null}
              className="h-12 rounded-[14px] px-4 font-semibold text-muted"
            >
              {busy === 'off' ? 'Turning off…' : 'Turn off'}
            </button>
          </div>
        </>
      ) : null}

      {note ? (
        <p role={note.tone === 'warn' ? 'alert' : 'status'} className={`mt-3 ${note.tone === 'warn' ? 'text-caution' : ''}`}>
          {note.text}
        </p>
      ) : null}
    </Card>
  )
}
