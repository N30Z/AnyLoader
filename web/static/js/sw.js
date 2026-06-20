// AnyLoader Service Worker — app-shell caching strategy

const CACHE = 'anyloader-shell-v4';

const SHELL = [
  '/',
  '/offline',
  '/static/css/style.css',
  '/static/js/app.js',
  '/static/manifest.json',
  '/favicon.ico',
];

// --- Install: pre-cache app shell ---
self.addEventListener('install', event => {
  event.waitUntil(
    caches.open(CACHE).then(cache => cache.addAll(SHELL))
  );
  self.skipWaiting();
});

// --- Activate: purge old caches ---
self.addEventListener('activate', event => {
  event.waitUntil(
    caches.keys().then(keys =>
      Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k)))
    )
  );
  self.clients.claim();
});

// --- Push notifications ---
self.addEventListener('push', event => {
    let data = { title: 'AnyLoader', body: 'New activity' };
    try { if (event.data) data = event.data.json(); } catch (e) {}
    event.waitUntil(
        self.registration.showNotification(data.title || 'AnyLoader', {
            body: data.body || '',
            icon: '/favicon.ico',
            badge: '/favicon.ico',
            tag: data.tag || 'anyloader-notification',
            data: { url: data.url || '/' }
        })
    );
});

self.addEventListener('notificationclick', event => {
    event.notification.close();
    const url = (event.notification.data && event.notification.data.url) || '/';
    event.waitUntil(
        clients.matchAll({ type: 'window', includeUncontrolled: true }).then(clientList => {
            for (const client of clientList) {
                if (client.url.includes(self.location.origin) && 'focus' in client) return client.focus();
            }
            if (clients.openWindow) return clients.openWindow(url);
        })
    );
});

// --- Fetch ---
self.addEventListener('fetch', event => {
  const { request } = event;
  const url = new URL(request.url);

  // Never intercept API calls — always live data
  if (url.pathname.startsWith('/api/')) return;

  // Never intercept cross-origin requests
  if (url.origin !== self.location.origin) return;

  // Navigation requests (HTML pages): network-first, fall back to /offline page.
  // A reverse proxy (e.g. Cloudflare) in front of a downed origin still resolves
  // this fetch with a real response (its own 502/521/523 error page) instead of
  // throwing, so treat any 5xx the same as a network failure.
  if (request.mode === 'navigate') {
    const fallback = () => caches.match(request).then(cached => cached || caches.match('/offline'));
    event.respondWith(
      fetch(request)
        .then(response => {
          if (response.status >= 500) return fallback();
          if (response.ok) {
            const clone = response.clone();
            caches.open(CACHE).then(cache => cache.put(request, clone));
          }
          return response;
        })
        .catch(fallback)
    );
    return;
  }

  // Static assets: cache-first, fall back to network and cache the result
  event.respondWith(
    caches.match(request).then(cached => {
      if (cached) return cached;
      return fetch(request).then(response => {
        if (response.ok) {
          const clone = response.clone();
          caches.open(CACHE).then(cache => cache.put(request, clone));
        }
        return response;
      });
    })
  );
});
