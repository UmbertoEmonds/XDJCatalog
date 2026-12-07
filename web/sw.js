// Cache hors ligne : page et données en « réseau d'abord » (sinon le téléphone garde une ancienne version
// après publication), icônes en « cache d'abord ».
var VERSION = '__VERSION__';
var CACHE = 'xdj-' + VERSION;
var STATIC = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png'];

self.addEventListener('install', function (e) {
  e.waitUntil(caches.open(CACHE).then(function (c) { return c.addAll(STATIC.concat(['data.json']).map(function (u) { return new Request(u, { cache: 'reload' }); })); })
    .then(function () { return self.skipWaiting(); }));
});

self.addEventListener('activate', function (e) {
  e.waitUntil(caches.keys().then(function (keys) {
    return Promise.all(keys.filter(function (k) { return k !== CACHE; }).map(function (k) { return caches.delete(k); }));
  }).then(function () { return self.clients.claim(); }));
});

self.addEventListener('fetch', function (e) {
  var url = new URL(e.request.url);
  if (e.request.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.endsWith('/data.json')) {
    e.respondWith(fetch(e.request, { cache: 'no-store' }).then(function (res) {
      // une page de connexion ou une erreur ne doit jamais remplacer le catalogue en cache
      var type = res.headers.get('Content-Type') || '';
      if (!res.ok || type.indexOf('json') < 0) throw new Error('réponse invalide');
      var copy = res.clone();
      caches.open(CACHE).then(function (c) { c.put('data.json', copy); });
      return res;
    }).catch(function () {
      return caches.match('data.json').then(function (res) {
        if (!res) throw new Error('aucune donnée en cache');
        return res.text().then(function (body) {
          return new Response(body, { headers: { 'Content-Type': 'application/json', 'X-Offline': '1' } });
        });
      });
    }));
    return;
  }
  if (e.request.mode === 'navigate' || /\/(index\.html|manifest\.webmanifest)?$/.test(url.pathname)) {
    e.respondWith(fresh(e.request));
    return;
  }
  e.respondWith(caches.match(e.request, { ignoreSearch: true }).then(function (hit) {
    return hit || fetch(e.request);
  }));
});

// Réseau d'abord avec repli sur le cache si hors ligne ou si le réseau traîne plus de 3 s.
function fresh(req) {
  var cached = function () {
    return caches.match(req, { ignoreSearch: true }).then(function (hit) { return hit || caches.match('./'); });
  };
  var net = fetch(req, { cache: 'no-store' }).then(function (res) {
    if (!res.ok) throw new Error('réponse invalide');
    var copy = res.clone();
    caches.open(CACHE).then(function (c) { c.put(req, copy); });
    return res;
  });
  var slow = new Promise(function (ok) { setTimeout(ok, 3000); }).then(cached).then(function (hit) {
    return hit || net;
  });
  return Promise.race([net, slow]).catch(function () {
    return cached().then(function (hit) { return hit || net; });
  });
}
