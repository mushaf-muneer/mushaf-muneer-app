/* قرآن كريم — service worker
   بيخزّن صفحات الموقع العامة عشان تشتغل من غير إنترنت.
   مبيلمسش /dashboard ولا /stats (صفحات أدمن) ولا /download/ (ملفات APK) ولا /version.json. */

var CACHE = 'mushaf-site-v12';
var PRECACHE = [
  '/',
  '/sources',
  '/install',
  '/manifest.webmanifest',
  '/assets/apple-touch-icon.png',
  '/assets/site.css?v=11',
  '/assets/site.js?v=18',
  '/assets/favicon.svg',
  '/assets/icon-192.png',
  '/assets/icon-512.png',
  '/assets/fonts/kufi-400.woff2',
  '/assets/fonts/naskh-400.woff2'
];

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(CACHE).then(function (cache) {
      return Promise.all(PRECACHE.map(function (url) {
        return cache.add(new Request(url, { cache: 'reload' })).catch(function () { /* واحد فشل ميكسرش التثبيت */ });
      }));
    }).then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(keys.map(function (k) { if (k !== CACHE) return caches.delete(k); }));
    }).then(function () { return self.clients.claim(); })
  );
});

function isPrivate(path) {
  return path === '/version.json' ||
         path.indexOf('/download/') === 0 ||
         path === '/dashboard' || path === '/stats' ||
         path.indexOf('/dashboard') === 0 || path.indexOf('/stats') === 0;
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;
  var url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;
  if (isPrivate(url.pathname)) return;              /* شبكة بس، من غير كاش */

  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
        return res;
      }).catch(function () {
        return caches.match(req).then(function (hit) {
          return hit || caches.match('/');
        });
      })
    );
    return;
  }

  /* الملفات الثابتة: من الكاش فورًا وتحديث في الخلفية */
  event.respondWith(
    caches.match(req).then(function (hit) {
      var network = fetch(req).then(function (res) {
        if (res && res.ok) {
          var copy = res.clone();
          caches.open(CACHE).then(function (c) { c.put(req, copy); });
        }
        return res;
      }).catch(function () { return hit; });
      return hit || network;
    })
  );
});

/* إشعارات محلية من الصفحة */
self.addEventListener('notificationclick', function (event) {
  event.notification.close();
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then(function (list) {
      for (var i = 0; i < list.length; i++) {
        if ('focus' in list[i]) { list[i].navigate('/install'); return list[i].focus(); }
      }
      if (self.clients.openWindow) return self.clients.openWindow('/install');
    })
  );
});
