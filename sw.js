/* 李三秋的记录 — Service Worker
   只缓存外壳，API 请求永远走网络（避免数据不同步）
*/
const CACHE = 'sancho-shell-v1';
const SHELL = [
  '/books.html',
  '/admin.html',
  '/manifest.json',
  '/icons/icon-192.png',
  '/icons/icon-512.png'
];

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys().then((keys) =>
      Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k)))
    ).then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);

  // API 请求：永远走网络，不缓存
  if (url.pathname.startsWith('/api/')) {
    e.respondWith(fetch(e.request));
    return;
  }

  // 其他请求：网络优先，失败时回退到缓存
  if (e.request.method !== 'GET') return;

  e.respondWith(
    fetch(e.request)
      .then((resp) => {
        // 成功则更新缓存
        if (resp.ok && url.origin === location.origin) {
          const copy = resp.clone();
          caches.open(CACHE).then((c) => c.put(e.request, copy));
        }
        return resp;
      })
      .catch(() => caches.match(e.request).then((r) => r || caches.match('/admin.html')))
  );
});
