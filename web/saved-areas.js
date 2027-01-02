// Areas kept on this device to use without signal: the trees, their details and comparisons in the browser's database, the page itself and the leaves
// and roads of the map in its caches. web/sw.js serves those; api.js asks savedAnswer() when the server does not answer.
const LIST = 'saved-areas', TILES = 'leaf-tiles', BACKGROUND = 'background-map', EDGE = 1.5;   // km beyond the circle that its outermost points still tell about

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
  const workers = await Promise.allSettled(Array.from({ length: at }, async () => {
    try { while (waiting.length) await act(waiting.shift()); } catch (error) { waiting.length = 0; throw error; }   // the others stop too
  }));
  // Let any writes already in progress finish before the caller cleans up.
  const failure = workers.find(worker => worker.status === 'rejected');
  if (failure) throw failure.reason;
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

async function dropTiles(list) {   // those that no area needs
  for (const [name, first] of [[TILES, area => area.from], [BACKGROUND, () => 0]]) {
    const wanted = new Set(list.flatMap(area => tilesOf(area, first(area)))), cache = await caches.open(name);
    for (const { url } of await cache.keys()) {
      const tile = url.match(/\/(\d+\/\d+\/\d+)(\.mvt)?$/)?.[1];
      if (tile && !wanted.has(tile)) await cache.delete(url);
    }
  }
}

// The background map of an area, for all its themes. OpenFreeMap allows it: at most 3,000 pieces and 50 MB each time, 4 at once, started by the person
// (https://openfreemap.org/tos/, read on 2027-01-01). We count them unpacked, which is more than what is sent. In a large city there is no room for all:
// the coarse pieces come first, then the finest around the centre, and elsewhere the map shows the coarse ones. Gives its size in bytes.
const MAP = 'https://tiles.openfreemap.org', MOST_BYTES = 47e6, MOST_PIECES = 3000, AT_ONCE = 4;
export function fromTheCentre({ lat, lon }, tiles) {   // z/x/y, the coarse ones first
  return tiles.map(tile => {
    const [z, x, y] = tile.split('/').map(Number), n = 2 ** z;
    return { tile, z, away: Math.hypot(x + 0.5 - (lon + 180) / 360 * n, y + 0.5 - (1 - Math.asinh(Math.tan(lat * Math.PI / 180)) / Math.PI) / 2 * n) };
  }).sort((a, b) => a.z - b.z || a.away - b.away).map(({ tile }) => tile);
}
const LETTERS = ['0-255', '256-511', '768-1023', '1024-1279', '7680-7935', '8192-8447'];   // Latin, Greek, Cyrillic and punctuation
async function keepBackground(area, styles, progress) {
  const cache = await caches.open(BACKGROUND);
  const { tiles: [address] } = await check(await fetch(`${MAP}/planet`)).json();
  const files = new Map([`${MAP}/planet`, ...styles.map(name => `${MAP}/styles/${name}`), ...['.json', '.png', '@2x.json', '@2x.png'].map(end => `${MAP}/sprites/ofm_f384/ofm${end}`),
    ...['Regular', 'Bold', 'Italic'].flatMap(face => LETTERS.map(range => `${MAP}/fonts/Noto%20Sans%20${face}/${range}.pbf`))].map(url => [url, url]));
  for (const tile of fromTheCentre(area, tilesOf(area, 0))) files.set(`${MAP}/planet/${tile}`, address.replace('{z}/{x}/{y}', tile));   // kept as sw.js looks for them
  if (files.size > MOST_PIECES) throw Error('too large');
  let size = 0, done = 0;
  await inTurns(files, async ([key, url]) => {
    if (size > MOST_BYTES) return;
    const reply = check(await fetch(url)), body = await reply.arrayBuffer();
    size += body.byteLength;
    await cache.put(key, new Response(body, { headers: { 'Content-Type': reply.headers.get('Content-Type') ?? 'application/octet-stream' } }));
    progress(++done / files.size);
  }, AT_ONCE);
  return size;
}

// `styles`: the themes of the background map. `id`: of an area to replace. Gives the area; its `map` tells whether the background map could be kept too. `progress` gets 0 to 1.
export async function saveArea(api, { lat, lon, lang, name, styles, id = `${lat.toFixed(4)},${lon.toFixed(4)}` }, progress = () => {}) {
  try {
    await turnOn();
    progress(0.05);
    const pack = await api('area?' + new URLSearchParams({ lat: lat.toFixed(4), lon: lon.toFixed(4), lang }));
    progress(0.25);
    await keepPage();
    progress(0.3);
    const area = { id, name, lat: pack.lat, lon: pack.lon, radius_km: pack.radius_km, from: pack.leaves.minzoom, date: new Date().toISOString().slice(0, 10) };
    const cache = await caches.open(TILES), tiles = tilesOf(area, area.from);
    let done = 0, size = JSON.stringify(pack).length;
    await inTurns(tiles, async tile => {
      const path = pack.leaves.tiles.replace('{z}/{x}/{y}', tile), body = await check(await fetch(path)).arrayBuffer();
      size += body.byteLength;
      await cache.put(path.split('?')[0], new Response(body, { headers: { 'Content-Type': 'application/vnd.mapbox-vector-tile' } }));
      progress(0.3 + 0.2 * ++done / tiles.length);
    });
    let map = true;
    try { size += await keepBackground(area, styles, part => progress(0.5 + 0.5 * part)); } catch (error) {
      if (error.name === 'QuotaExceededError') throw error;
      map = false;   // the trees are worth keeping without it
    }
    await inStore('readwrite', store => store.put(pack, id));
    keepList([{ ...area, size, map }, ...savedAreas().filter(a => a.id !== id)]);
    packs.delete(id);
    navigator.storage?.persist?.().catch(() => {});   // asks the browser not to clear it when space runs short
    return { ...area, size, map };
  } catch (error) {
    await tidy().catch(() => {});
    throw error;
  }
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
  if (window.caches) for (const name of await caches.keys()) if ([TILES, BACKGROUND].includes(name) || name.startsWith('app-')) await caches.delete(name);
  await (await navigator.serviceWorker?.getRegistration('/'))?.unregister();
}
