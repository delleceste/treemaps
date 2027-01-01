// Opens the page without signal, once an area has been saved (web/saved-areas.js fills the caches and turns this on and off).
// With signal everything still comes from the server, and the background map from OpenFreeMap. The records of an area are not handled here: see api.js.
const PATIENCE = 4000;   // ms to wait for a weak signal, where there is a saved copy
const MAP = 'https://tiles.openfreemap.org';
let weakUntil = 0;   // pieces of map do not wait one after the other: once one was late, the saved ones are used at once for a while
// Under which address a file of the background map is kept: without the version of its data, which changes every week. As in saved-areas.js.
const mapKey = url => url.origin + url.pathname.replace(/^\/planet\/[^/]+\/(\d+\/\d+\/\d+)\.pbf$/, '/planet/$1');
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
    weakUntil = Date.now() + 15000;
  } catch { weakUntil = Date.now() + 15000; } finally { clearTimeout(timer); }   // no signal, or too little
  copied();
  return saved;
}

// Tells the page that it is the saved copy, so that it does not wait long for the server either.
async function marked(reply) {
  return new Response((await reply.text()).replace('<html ', '<html data-copy '), { headers: { 'Content-Type': 'text/html; charset=utf-8' } });
}

// `key`: of the cache `cacheName`.
async function pieceOfMap(event, key, cacheName) {
  const saved = await caches.match(key, { cacheName });
  if (saved && (fromCopy.has(event.clientId) || Date.now() < weakUntil)) return saved;
  return answer(event.request, saved).catch(error => {
    if (cacheName === 'leaf-tiles') return new Response(null, { status: 204 });   // an empty one
    if (/\/\d+\/\d+\/\d+(\.png)?$/.test(key)) return new Response(null, { status: 404 });   // the map then shows a coarser one
    throw error;
  });
}

async function respond(event, path, page) {
  const saved = await savedFile(path);
  if (saved && fromCopy.has(event.clientId)) return saved;
  const reply = await answer(event.request, saved, () => { if (page) fromCopy.add(event.resultingClientId); });
  return page && reply === saved ? marked(reply) : reply;
}

self.addEventListener('fetch', event => {
  const { request } = event, url = new URL(request.url);
  if (request.method !== 'GET') return;
  if (url.origin === MAP) return void event.respondWith(pieceOfMap(event, mapKey(url), 'background-map'));
  if (url.origin !== location.origin) return;
  const page = request.mode === 'navigate';
  if (!page && url.pathname.startsWith('/api/v1/leaves/') && !url.searchParams.has('genus')) return void event.respondWith(pieceOfMap(event, url.pathname, 'leaf-tiles'));
  if (page ? url.pathname !== '/' : url.pathname.startsWith('/api/')) return;
  event.respondWith(respond(event, url.pathname, page));
});
