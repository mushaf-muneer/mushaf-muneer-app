/* قرآن كريم — service worker نسخة الويب (app-beta)
   بيخزّن الواجهة والنص والتفسير والتايلز عشان التطبيق يفتح أوفلاين.
   الصوت (12 ميجا) مش بيتخزّن مسبقًا: بيتخزّن أول مرة المستخدم يشغّله بس. */

var CACHE = 'mushaf-app-beta-v1';

var PRECACHE = [
  '/app-beta/',
  '/app-beta/mushaf',
  '/app-beta/manifest.webmanifest',
  '/app-beta/data/tafsir.js',
  '/app-beta/data/trans.js',
  '/assets/icon-192.png',
  '/assets/icon-512.png',
  '/assets/icon-512-maskable.png',
  '/assets/favicon.svg',
  '/app-beta/tiles/mushaf.png',
  '/app-beta/tiles/adhkar.png',
  '/app-beta/tiles/adhan.png',
  '/app-beta/tiles/listen.png',
  '/app-beta/tiles/mawaqit.png',
  '/app-beta/tiles/qibla.png',
  '/app-beta/tiles/radio.png',
  '/app-beta/tiles/ramadan.png',
  '/app-beta/tiles/salawat.png',
  '/app-beta/tiles/tafsir.png',
  '/app-beta/tiles/tasbih.png',
  '/app-beta/tiles/hadith.png'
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

function underApp(path) {
  return path === '/app-beta' || path.indexOf('/app-beta/') === 0;
}

self.addEventListener('fetch', function (event) {
  var req = event.request;
  if (req.method !== 'GET') return;
  var url;
  try { url = new URL(req.url); } catch (e) { return; }
  if (url.origin !== self.location.origin) return;      /* Firestore وأي API: شبكة بس */
  if (!underApp(url.pathname)) return;

  /* التنقل: شبكة الأول، ولو مفيش إنترنت نرجع للغلاف أو للتطبيق من الكاش */
  if (req.mode === 'navigate') {
    event.respondWith(
      fetch(req).then(function (res) {
        var copy = res.clone();
        caches.open(CACHE).then(function (c) { c.put(req, copy); });
        return res;
      }).catch(function () {
        return caches.match(req).then(function (hit) {
          return hit || caches.match('/app-beta/mushaf') || caches.match('/app-beta/');
        });
      })
    );
    return;
  }

  /* الصوت: كاش لو موجود، وإلا شبكة وبيتخزّن بعد أول تشغيل.
     بنتجاهل طلبات الـRange عشان مايتخزّنش جزء ناقص من الملف. */
  if (url.pathname.indexOf('/app-beta/audio/') === 0) {
    if (req.headers.get('range')) return;
    event.respondWith(
      caches.match(req).then(function (hit) {
        if (hit) return hit;
        return fetch(req).then(function (res) {
          if (res && res.status === 200) {
            var copy = res.clone();
            caches.open(CACHE).then(function (c) { c.put(req, copy); });
          }
          return res;
        });
      })
    );
    return;
  }

  /* الباقي (نص، تايلز، صفحات، خطوط): كاش فورًا وتحديث في الخلفية */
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
