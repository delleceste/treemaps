// Areas kept on this device to use without signal: the trees, their details and comparisons in the browser's database, the page itself and the leaves
// of the map in its caches. web/sw.js serves those two; api.js asks savedAnswer() when the server does not answer.
const LIST = 'saved-areas', TILES = 'leaf-tiles', EDGE = 1.5;   // km beyond the circle that its outermost points still tell about

export const km = (a, b) => 111.2 * Math.hypot(a.lat - b.lat, (((a.lon - b.lon + 540) % 360) - 180) * Math.cos((a.lat + b.lat) / 360 * Math.PI));

// The pieces of the map that a circle touches, as z/x/y.
export function tilesOf({ lat, lon, radius_km }, from, to = 14) {
  const out = [], dLat = radius_km / 111.2, dLon = dLat / Math.cos(lat * Math.PI / 180);
  const column = (l, n) => Math.floor((l + 180) / 360 * n), row = (l, n) => Math.floor((1 - Math.asinh(Math.tan(l * Math.PI / 180)) / Math.PI) / 2 * n);
  for (let z = from; z <= to; z++) {
    const n = 2 ** z;
    for (let x = column(lon - dLon, n); x <= column(lon + dLon, n); x++) {
      for (let y = Math.max(0, row(lat + dLat, n)); y <= Math.min(n - 1, row(lat - dLat, n)); y++) out.push(`${z}/${(x + n) % n}/${y}`);
    }
  }
  return out;
}

// What the packages of saved areas have to say to a request, or undefined. `packs`: as the server's /area gives them.
export function answerFrom(packs, path) {
  const [what, query] = path.split('?'), q = new URLSearchParams(query), name = q.get('name');
  const at = { lat: Number(q.get('lat')), lon: Number(q.get('lon')) };
  if (what === 'areas') return packs[0]?.areas;
  if (what === 'trees') {
    const pack = packs.filter(p => km(p, at) <= p.radius_km + EDGE).sort((a, b) => km(a, at) - km(b, at))[0];
    if (!pack) return undefined;
    const place = pack.places.reduce((best, p) => km(p, at) < km(best, at) ? p : best);
    return { ...place, saved: { name: pack.name, date: pack.date, km: km(place, at) } };
  }
  if (what === 'species/profile') {
    for (const { profiles } of packs) if (Object.hasOwn(profiles, name)) return profiles[name];
  }
  if (what === 'similar') {
    for (const { similar } of [...packs].sort((a, b) => km(a, at) - km(b, at))) if (Object.hasOwn(similar, name)) return similar[name];
  }
  return undefined;
}

export function savedAreas() {
  try { const list = JSON.parse(localStorage.getItem(LIST)); return Array.isArray(list) ? list : []; } catch { return []; }
}
const keepList = list => list.length ? localStorage.setItem(LIST, JSON.stringify(list)) : localStorage.removeItem(LIST);

const STORE = 'areas';
let database;
const packs = new Map();   // those read so far
function open() {
  database ??= new Promise((done, fail) => {
    const request = indexedDB.open('treemaps-areas', 1);
    request.onupgradeneeded = () => request.result.createObjectStore(STORE);
    request.onsuccess = () => done(request.result);
    request.onerror = request.onblocked = () => fail(request.error ?? Error('database'));
  }).catch(error => { database = null; throw error; });
  return database;
}
async function inStore(mode, act) {
  const db = await open();
  return new Promise((done, fail) => {
    const change = db.transaction(STORE, mode), asked = act(change.objectStore(STORE));
    change.oncomplete = () => done(asked.result);
    change.onerror = change.onabort = () => fail(change.error ?? Error('database'));
  });
}

export async function savedAnswer(path) {
  const list = savedAreas();
  if (!list.length || !/^(areas$|(trees|similar|species\/profile)\?)/.test(path)) return undefined;
  for (const { id } of list) if (!packs.has(id)) packs.set(id, await inStore('readonly', store => store.get(id)));
  const answer = answerFrom(list.map(({ id, name, date }) => packs.get(id) && { ...packs.get(id), name, date }).filter(Boolean), path);
  return answer && structuredClone(answer);   // the page changes what it gets
}

// ---- saving --------------------------------------------------------------

// Whether this browser can open the page without signal: it wants HTTPS, with a certificate it trusts.
async function turnOn() {
  if (!window.isSecureContext || !navigator.serviceWorker || !window.caches) throw Object.assign(Error('insecure'), { insecure: true });
  try { await navigator.serviceWorker.register('/sw.js', { updateViaCache: 'none' }); } catch (error) { throw Object.assign(error, { insecure: error.name === 'SecurityError' }); }
  await navigator.serviceWorker.ready;
}

const check = reply => { if (!reply.ok) throw Error(`The server answered ${reply.status}`); return reply; };

async function inTurns(items, act, at = 6) {
  const waiting = [...items];
  await Promise.all(Array.from({ length: at }, async () => { while (waiting.length) await act(waiting.shift()); }));
}

// Keeps the files of the page, if they have changed since. The old copy stays until the new one is complete.
export async function keepPage(tries = 2) {
  const ask = async () => check(await fetch('/api/v1/app', { cache: 'no-store' })).json();
  const { version, files } = await ask(), name = `app-${version}`, cache = await caches.open(name);
  if (!await cache.match('/complete')) {
    await inTurns(files, async path => cache.put(path, check(await fetch(path, { cache: 'no-cache' }))));
    if ((await ask()).version !== version) {   // changed while we copied
      await caches.delete(name);
      if (tries > 1) return keepPage(tries - 1);
      throw Error('The page is being updated');
    }
    await cache.put('/complete', new Response('yes'));
  }
  for (const old of await caches.keys()) if (old.startsWith('app-') && old !== name) await caches.delete(old);
}

const wantedTiles = list => new Set(list.flatMap(area => tilesOf(area, area.from)));
async function dropTiles(list) {   // those that no area needs
  const wanted = wantedTiles(list), cache = await caches.open(TILES);
  for (const { url } of await cache.keys()) if (!wanted.has(url.match(/leaves\/(.+)\.mvt$/)?.[1])) await cache.delete(url);
}

// `id`: of an area to replace. `progress` gets 0 to 1.
export async function saveArea(api, { lat, lon, lang, name, id = `${lat.toFixed(4)},${lon.toFixed(4)}` }, progress = () => {}) {
  try {
    await turnOn();
    progress(0.05);
    const pack = await api('area?' + new URLSearchParams({ lat: lat.toFixed(4), lon: lon.toFixed(4), lang }));
    progress(0.4);
    await keepPage();
    progress(0.5);
    const area = { id, name, lat: pack.lat, lon: pack.lon, radius_km: pack.radius_km, from: pack.leaves.minzoom, date: new Date().toISOString().slice(0, 10) };
    const cache = await caches.open(TILES), tiles = tilesOf(area, area.from);
    let done = 0, size = JSON.stringify(pack).length;
    await inTurns(tiles, async tile => {
      const path = pack.leaves.tiles.replace('{z}/{x}/{y}', tile), body = await check(await fetch(path)).arrayBuffer();
      size += body.byteLength;
      await cache.put(path.split('?')[0], new Response(body, { headers: { 'Content-Type': 'application/vnd.mapbox-vector-tile' } }));
      progress(0.5 + 0.5 * ++done / tiles.length);
    });
    await inStore('readwrite', store => store.put(pack, id));
    keepList([{ ...area, size }, ...savedAreas().filter(a => a.id !== id)]);
    packs.delete(id);
  } catch (error) {
    await tidy().catch(() => {});
    throw error;
  }
  navigator.storage?.persist?.().catch(() => {});   // asks the browser not to clear it when space runs short
}

export async function removeArea(id) {
  const left = savedAreas().filter(a => a.id !== id);
  await inStore('readwrite', store => store.delete(id));
  packs.delete(id);
  keepList(left);
  return tidy();
}

// Leaves only what the saved areas need; without any, nothing.
async function tidy() {
  const left = savedAreas();
  if (left.length) return dropTiles(left);
  if (window.caches) for (const name of await caches.keys()) if (name === TILES || name.startsWith('app-')) await caches.delete(name);
  await (await navigator.serviceWorker?.getRegistration('/'))?.unregister();
}
