/* 李三秋的记录 — Service Worker
   策略：
   - /api/      → 只走网络（保证数据最新）
   - 页面(HTML)  → 网络优先，4 秒超时则用缓存（服务器休眠也能进）
   - 其他静态    → 缓存优先 + 后台更新（图标等秒开）
*/
const CACHE = 'sancho-shell-v5';
const SHELL = [
  '/books.html',
  '/films.html',
  '/tv.html',
  '/photos.html',
  '/index.html',
  '/admin.html',
  '/manifest.json',
  '/icons/icon-192.png',
  '/icons/icon-512.png',
  '/icons/apple-touch-icon.png'
];

function timeout(ms) {
  return new Promise((_, reject) => setTimeout(() => reject(new Error('timeout')), ms));
}

self.addEventListener('install', (e) => {
  e.waitUntil(
    caches.open(CACHE)
      .then((c) => Promise.allSettled(SHELL.map((u) => c.add(u))))
      .then(() => self.skipWaiting())
  );
});

self.addEventListener('activate', (e) => {
  e.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener('fetch', (e) => {
  const url = new URL(e.request.url);

  // 1. API：只走网络，绝不缓存
  if (url.pathname.startsWith('/api/')) {
    e.respondWith(fetch(e.request));
    return;
  }

  // 1.5 检索索引：网络优先（内容会变），断网时用缓存
  if (url.pathname === '/search-index.json') {
    e.respondWith(
      fetch(e.request)
        .then((resp) => {
          if (resp && resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE).then((c) => c.put(e.request, copy));
          }
          return resp;
        })
        .catch(() =>
          caches.match(e.request).then(
            (r) => r || new Response('[]', { headers: { 'Content-Type': 'application/json' } })
          )
        )
    );
    return;
  }

  if (e.request.method !== 'GET') return;

  // 2. 页面导航：网络优先，超时或失败回退缓存
  if (e.request.mode === 'navigate') {
    e.respondWith(
      Promise.race([fetch(e.request), timeout(4000)])
        .then((resp) => {
          if (resp && resp.ok) {
            const copy = resp.clone();
            caches.open(CACHE).then((c) => c.put(e.request, copy));
          }
          return resp;
        })
        .catch(() =>
          caches.match(e.request, { ignoreSearch: true })
            .then((r) => r || caches.match('/books.html'))
            .then((r) => r || new Response(
              '<meta charset="utf-8"><p style="font:16px system-ui;padding:2rem">服务器正在唤醒，请稍后刷新。</p>',
              { headers: { 'Content-Type': 'text/html; charset=utf-8' } }
            ))
        )
    );
    return;
  }

  // 3. 其他静态资源：缓存优先 + 后台更新
  e.respondWith(
    caches.match(e.request).then((cached) => {
      const fresh = fetch(e.request)
        .then((resp) => {
          if (resp && resp.ok && url.origin === location.origin) {
            const copy = resp.clone();
            caches.open(CACHE).then((c) => c.put(e.request, copy));
          }
          return resp;
        })
        .catch(() => cached);
      return cached || fresh;
    })
  );
});
