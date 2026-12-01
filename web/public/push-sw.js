// Phone notifications (v2-4): imported into the generated service worker (vite.config.ts →
// workbox.importScripts). The server sends JSON {title, body, url, tag}, encrypted for this
// phone. It is treated as untrusted: only plain text is shown, and only same-app links open.

const APP_NAME = 'Adaptive Coach'

function safeUrl(url) {
  return typeof url === 'string' && url.startsWith('/') && !url.startsWith('//') ? url : '/'
}

self.addEventListener('push', (event) => {
  let data
  try {
    data = event.data ? event.data.json() : {}
  } catch {
    data = {}
  }
  if (!data || typeof data !== 'object') data = {}
  const title = typeof data.title === 'string' && data.title ? data.title.slice(0, 80) : APP_NAME
  const body = typeof data.body === 'string' ? data.body.slice(0, 240) : ''
  const tag = typeof data.tag === 'string' && data.tag ? data.tag.slice(0, 32) : 'coach'
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      tag, // a newer notification with the same tag replaces the older one
      icon: '/icon-192.png',
      data: { url: safeUrl(data.url) },
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = new URL(safeUrl(event.notification.data && event.notification.data.url), self.location.origin)
  event.waitUntil(
    (async () => {
      const windows = await self.clients.matchAll({ type: 'window', includeUncontrolled: true })
      for (const client of windows) {
        if (new URL(client.url).origin === target.origin) {
          await client.focus()
          return 'navigate' in client ? client.navigate(target.href) : undefined
        }
      }
      return self.clients.openWindow(target.href)
    })(),
  )
})
