/* SIPNU sw.js — network-first CSS/JS, cache-first gambar, skip admin */
const CACHE_VERSION = 'sipnu-v5';
const STATIC_CACHE  = CACHE_VERSION + '-static';
const RUNTIME_CACHE = CACHE_VERSION + '-runtime';
const OFFLINE_URL   = '/offline';

const STATIC_ASSETS = [
  '/static/css/style.css',
  '/static/css/tailwind.css',
  '/static/js/app.js',
  '/static/manifest.json',
  '/static/img/ipnu.png',
  '/static/img/icon-192.png',
  '/static/img/icon-512.png',
  '/static/fonts/bricolage-grotesque-latin-wght-normal.woff2',
  '/offline',
];

// Path yang tidak boleh di-cache (privasi / authenticated)
const NO_CACHE_PREFIXES = ['/admin', '/akun', '/developer', '/logout'];

function isNoCache(pathname) {
  return NO_CACHE_PREFIXES.some(function (p) {
    return pathname === p || pathname.indexOf(p + '/') === 0;
  });
}

self.addEventListener('install', function (event) {
  event.waitUntil(
    caches.open(STATIC_CACHE)
      .then(function (cache) {
        return Promise.all(
          STATIC_ASSETS.map(function (url) {
            return cache.add(url).catch(function () {});
          })
        );
      })
      .then(function () { return self.skipWaiting(); })
  );
});

self.addEventListener('activate', function (event) {
  event.waitUntil(
    caches.keys().then(function (keys) {
      return Promise.all(
        keys
          .filter(function (k) { return k !== STATIC_CACHE && k !== RUNTIME_CACHE; })
          .map(function (k) { return caches.delete(k); })
      );
    }).then(function () { return self.clients.claim(); })
  );
});

self.addEventListener('fetch', function (event) {
  var request = event.request;
  if (request.method !== 'GET') return;
  if (!request.url.startsWith(self.location.origin)) return;

  var url = new URL(request.url);

  // Halaman admin/akun — network only, tidak di-cache
  if (request.mode === 'navigate' && isNoCache(url.pathname)) {
    event.respondWith(fetch(request));
    return;
  }

  // Navigasi HTML biasa — network-first + fallback
  if (request.mode === 'navigate') {
    event.respondWith(
      fetch(request)
        .then(function (response) {
          if (response && response.status === 200) {
            var copy = response.clone();
            caches.open(RUNTIME_CACHE).then(function (c) { c.put(request, copy); });
          }
          return response;
        })
        .catch(function () {
          return caches.match(request).then(function (cached) {
            if (cached) return cached;
            return caches.match(OFFLINE_URL).then(function (off) {
              return off || new Response(
                '<!doctype html><html lang="id"><meta charset="utf-8"><title>Offline</title>' +
                '<body style="font-family:sans-serif;text-align:center;padding:40px">' +
                '<h1>Offline</h1><p>Silakan coba lagi saat koneksi tersedia.</p></body></html>',
                { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
              );
            });
          });
        })
    );
    return;
  }

  // Aset statis
  var dest = request.destination;
  if (dest === 'style' || dest === 'script' || dest === 'image' || dest === 'font') {
    event.respondWith(
      caches.match(request).then(function (cached) {
        var network = fetch(request)
          .then(function (response) {
            if (response && response.status === 200) {
              var copy = response.clone();
              caches.open(STATIC_CACHE).then(function (c) { c.put(request, copy); });
            }
            return response;
          })
          .catch(function () { return cached; });

        // CSS & JS: network-first
        if (dest === 'style' || dest === 'script') {
          return network;
        }
        // Gambar & font: cache-first
        return cached || network;
      })
    );
    return;
  }
});