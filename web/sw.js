// Opens the page without signal, once an area has been saved (web/saved-areas.js fills both caches and turns this on and off).
// With signal everything still comes from the server. The records of an area are not handled here: see api.js.
const PATIENCE = 4000;   // ms to wait for a weak signal, where there is a saved copy
const fromCopy = new Set();   // pages that were opened from the saved copy: they get all their files from it, as files of two versions may not fit together

self.addEventListener('install', () => self.skipWaiting());
self.addEventListener('activate', event => event.waitUntil(self.clients.claim()));

async function savedFile(path) {
  for (const name of (await caches.keys()).filter(name => name.startsWith('app-')).reverse()) {
    const cache = await caches.open(name);
    if (await cache.match('/complete')) return cache.match(path);
  }
}

// The server's answer, or else the saved one. `copied` is called if it was the saved one.
async function answer(request, saved, copied = () => {}) {
  const asking = fetch(request);
  if (!saved) return asking;
  let timer;
  const late = new Promise((_, fail) => { timer = setTimeout(() => fail(Error('late')), PATIENCE); });
  try {
    const reply = await Promise.race([asking, late]);
    if (reply.status < 500) return reply;
  } catch { /* no signal, or too little */ } finally { clearTimeout(timer); }
  copied();
  return saved;
}

// Tells the page that it is the saved copy, so that it does not wait long for the server either.
async function marked(reply) {
  return new Response((await reply.text()).replace('<html ', '<html data-copy '), { headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}

async function respond(event, path, page) {
  if (path.startsWith('/api/')) {
    const saved = await caches.match(path, { cacheName: 'leaf-tiles' });
    if (saved && fromCopy.has(event.clientId)) return saved;
    return answer(event.request, saved).catch(() => new Response(null, { status: 204 }));   // an empty piece of map
  }
  const saved = await savedFile(path);
  if (saved && fromCopy.has(event.clientId)) return saved;
  const reply = await answer(event.request, saved, () => { if (page) fromCopy.add(event.resultingClientId); });
  return page && reply === saved ? marked(reply) : reply;
}

self.addEventListener('fetch', event => {
  const { request } = event, url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== location.origin) return;
  const page = request.mode === 'navigate';
  if (page ? url.pathname !== '/' : url.pathname.startsWith('/api/') && (!url.pathname.startsWith('/api/v1/leaves/') || url.searchParams.has('genus'))) return;
  event.respondWith(respond(event, url.pathname, page));
});
