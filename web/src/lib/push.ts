// Phone notifications (v2-4): turn them on or off for this phone, and send a test.
// The server (src/coach/services/push.py) sends the 05:30 brief and the 17:30 check-in.

import { postJson } from './api'

export type PushState =
  | { kind: 'unsupported' } // this browser can't do Web Push (e.g. not installed / no service worker)
  | { kind: 'unavailable' } // the server has no signing key yet
  | { kind: 'blocked' } // the user said no to Android's permission prompt
  | { kind: 'off'; key: string }
  | { kind: 'on'; key: string; endpoint: string }

type ServerStatus = { available: boolean; key: string | null }

/** The app's public key (base64url) as the bytes PushManager wants. */
export function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const pad = '='.repeat((4 - (base64url.length % 4)) % 4)
  const b64 = (base64url + pad).replace(/-/g, '+').replace(/_/g, '/')
  const raw = atob(b64)
  const out = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

export function supported(): boolean {
  return (
    typeof window !== 'undefined' &&
    'serviceWorker' in navigator &&
    'PushManager' in window &&
    'Notification' in window
  )
}

async function serverStatus(): Promise<ServerStatus | null> {
  try {
    const res = await fetch('/api/push', { headers: { Accept: 'application/json' }, redirect: 'manual' })
    return res.ok ? ((await res.json()) as ServerStatus) : null
  } catch {
    return null
  }
}

export async function pushState(): Promise<PushState> {
  if (!supported()) return { kind: 'unsupported' }
  const status = await serverStatus()
  if (!status?.available || !status.key) return { kind: 'unavailable' }
  if (Notification.permission === 'denied') return { kind: 'blocked' }
  const reg = await navigator.serviceWorker.ready
  const sub = await reg.pushManager.getSubscription()
  return sub ? { kind: 'on', key: status.key, endpoint: sub.endpoint } : { kind: 'off', key: status.key }
}

export type Result = { ok: true } | { ok: false; reason: string }

/** Ask Android for permission (only ever from a tap), subscribe, and tell the server. */
export async function turnOn(key: string): Promise<Result> {
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') {
    return { ok: false, reason: 'Notifications were not allowed. You can allow them in Android settings.' }
  }
  const reg = await navigator.serviceWorker.ready
  let sub = await reg.pushManager.getSubscription()
  // A subscription made with another key (e.g. after the key was replaced) can't be used.
  if (sub && !sameKey(sub, key)) {
    await sub.unsubscribe()
    sub = null
  }
  try {
    sub ??= await reg.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(key) })
  } catch {
    return { ok: false, reason: "This phone couldn't subscribe. Try again in a moment." }
  }
  const r = await postJson<{ ok: true }>('/api/push/subscribe', sub.toJSON())
  if (!r.ok) {
    await sub.unsubscribe()
    return r
  }
  return { ok: true }
}

function sameKey(sub: PushSubscription, key: string): boolean {
  const current = sub.options.applicationServerKey
  if (!current) return true
  const a = new Uint8Array(current)
  const b = keyBytes(key)
  return a.length === b.length && a.every((v, i) => v === b[i])
}

export async function turnOff(): Promise<Result> {
  const reg = await navigator.serviceWorker.ready
  const sub = await reg.pushManager.getSubscription()
  if (!sub) return { ok: true }
  const r = await postJson<{ ok: true }>('/api/push/unsubscribe', { endpoint: sub.endpoint })
  await sub.unsubscribe()
  return r.ok ? { ok: true } : r
}

export const sendTest = () => postJson<{ ok: true; message: string; sent: number }>('/api/push/test', {})
