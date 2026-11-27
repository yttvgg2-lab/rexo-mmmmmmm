/* Mobicus service worker: visible Web Push notifications and click-to-open. */
self.addEventListener('push', event => {
  let payload = {};
  const raw = event.data ? event.data.text() : '';
  try { payload = raw ? JSON.parse(raw) : {}; } catch (e) {
    payload = {body: raw};
  }
  const title = String(payload.title || 'Mobicus').slice(0, 100);
  const options = {
    body: String(payload.body || '你有一則新提醒。').slice(0, 240),
    tag: String(payload.tag || 'mobicus-notification').slice(0, 100),
    icon: '/icon-192.png',
    badge: '/icon-192.png',
    data: {url: String(payload.url || '/').slice(0, 500)}
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener('notificationclick', event => {
  event.notification.close();
  const rawTarget = (event.notification.data || {}).url || '/';
  const parsedTarget = new URL(rawTarget, self.location.origin);
  const target = parsedTarget.origin === self.location.origin ? parsedTarget.href : self.location.origin + '/';
  event.waitUntil((async () => {
    const windows = await self.clients.matchAll({type: 'window', includeUncontrolled: true});
    for (const client of windows) {
      if (client.url === target && 'focus' in client) return client.focus();
    }
    for (const client of windows) {
      if ('navigate' in client && 'focus' in client) {
        await client.navigate(target);
        return client.focus();
      }
    }
    if (self.clients.openWindow) return self.clients.openWindow(target);
  })());
});
