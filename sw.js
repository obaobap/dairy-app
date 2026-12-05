// オフラインでも開けるようにするためのファイル
// アプリを更新したときは、下の CACHE の数字を1つ増やしてください（例：diary-v2）
const CACHE = 'diary-v8';
const ASSETS = ['./', './index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png', './apple-touch-icon.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(ASSETS)).then(() => self.skipWaiting()));
});

self.addEventListener('activate', e => {
  e.waitUntil(
    caches.keys().then(keys => Promise.all(keys.filter(k => k !== CACHE).map(k => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

// ネットにつながっていれば最新版を取得し、つながっていなければ保存済みのものを使う
self.addEventListener('fetch', e => {
  const req = e.request;
  if (req.method !== 'GET' || new URL(req.url).origin !== location.origin) return;
  const nav = req.mode === 'navigate';
  // ページを開くときだけ、なければ index.html を代わりに返す
  const fromCache = () => caches.match(req, { ignoreSearch: true }).then(r => r || (nav ? caches.match('./index.html') : undefined));
  const net = fetch(req);
  e.waitUntil(net.then(res => { if (res.ok) { const copy = res.clone(); return caches.open(CACHE).then(c => c.put(req, copy)); } }).catch(() => {}));
  // 電波が弱いときは3秒待ってキャッシュを表示（その間も裏で最新版を取りにいく）
  const timeout = new Promise(r => setTimeout(r, 3000)).then(fromCache);
  e.respondWith(Promise.race([net.catch(fromCache), timeout]).then(r => r || net.catch(fromCache)).then(r => r || Response.error()));
});
