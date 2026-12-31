import * as maplibregl from './vendor/maplibre-gl.mjs';

const $ = id => document.getElementById(id);
const wide = matchMedia('(min-width: 800px)');

// The background maps of OpenFreeMap: [name, is it dark, a colour for the list]. `auto` follows the device.
const THEMES = {
  auto: ['Like the device'], positron: ['Light', false, '#f2f3f0'], bright: ['Streets', false, '#fbe3a3'], liberty: ['Nature', false, '#cfe3b4'],
  fiord: ['Blue', true, '#45516e'], dark: ['Black', true, '#0c0c0c'],
};
const darkDevice = matchMedia('(prefers-color-scheme: dark)');
let theme = recall('map-theme');
if (!Object.hasOwn(THEMES, theme)) theme = 'auto';
const styleName = () => theme !== 'auto' ? theme : darkDevice.matches ? 'dark' : 'positron';
const styleUrl = () => `https://tiles.openfreemap.org/styles/${styleName()}`;
let dark, HUES, GREY, HALO, STATUS_COLOURS, ACCENT;
let shownStyle, themeRequest = 0;
function setColours() {   // of what is drawn on the map; the panel takes its own from style.css
  shownStyle = styleName();
  dark = THEMES[shownStyle][1];
  // Fixed, colour-blind-checked order. Species beyond these are grey, never a reused hue.
  HUES = dark
    ? ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263']
    : ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
  GREY = dark ? '#9c9c9c' : '#777777';
  HALO = dark ? '#191919' : '#ffffff';
  STATUS_COLOURS = dark ? { native: '#7fd095', introduced: '#f0ae70' } : { native: '#17703a', introduced: '#a04a00' };
  ACCENT = dark ? '#84b9f3' : '#1b64be';
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
}
setColours();
const EUROPE = [-32, 27, 50, 72];
const LANGS = ['it', 'en', 'de', 'fr', 'es'];
const lang = LANGS.find(l => navigator.language.toLowerCase().startsWith(l)) ?? 'en';
const fmt = new Intl.NumberFormat(navigator.language), percent = new Intl.NumberFormat(navigator.language, { style: 'percent' });

const params = new URLSearchParams(location.search);
// What the map showed last time in this browser. A link to an area starts there instead.
let last = recall('view');
if (![last?.lon, last?.lat, last?.zoom].every(Number.isFinite) || Math.abs(last.lat) > 90 || params.has('area')) last = null;
const state = {
  genus: params.get('genus') || last?.genus || null,   // the only one shown; null: every tree
  area: 'EUROPE',      // what the list at the top right says: where the map is
  goal: null,          // the area chosen there, until the map is moved by hand
  areas: [], genera: [],
  view: null,          // the last answer about every tree on the map
  data: null,          // the last answer about one genus on the map
  around: null,        // the last answer about a point, for the simple view
  hue: new Map(),      // species name -> index in HUES; kept while the species stays listed
  chosen: new Map(),   // species name -> on/off, when the user decided
  solo: null,
};
if (!params.get('genus') || params.get('genus') === last?.genus) state.solo = last?.solo ?? null;
let request = 0;
const savedShare = recall('panel-share');
// On a phone the panel is a sheet: `share` of the screen's height, or `compact` while the map matters more.
const sheet = { share: savedShare > 0 && savedShare < 1 ? savedShare : 0.46, compact: false };

const map = new maplibregl.Map({
  container: 'map',
  style: styleUrl(),
  ...(last ? { center: [last.lon, last.lat], zoom: last.zoom } : { bounds: [6.6, 36.6, 18.6, 47.1] }),
  attributionControl: { compact: true, customAttribution: '<a href="https://www.gbif.org">GBIF.org</a> · EU-Forest · WCVP Kew' },
  dragRotate: false, pitchWithRotate: false, touchPitch: false,
});
map.touchZoomRotate.disableRotation();
map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
map.addControl({
  onAdd() {
    const button = el('button', { id: 'find-me', type: 'button', title: 'Find my location', ariaLabel: 'Find my location', onclick: () => findMe() });
    button.innerHTML = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="6"/><path d="M12 1v5M12 18v5M1 12h5M18 12h5"/></svg>';
    return this.box = el('div', { className: 'maplibregl-ctrl maplibregl-ctrl-group' }, button);
  },
  onRemove() { this.box.remove(); },
}, 'top-right');
map.addControl({
  onAdd() {
    const button = el('button', { id: 'theme-open', type: 'button', title: 'Map theme', ariaLabel: 'Map theme', ariaExpanded: 'false', onclick: () => showThemes($('themes').hidden) });
    button.innerHTML = '<svg viewBox="0 0 24 24"><path d="M12 3 2.5 8 12 13l9.5-5zM2.5 12 12 17l9.5-5M2.5 16 12 21l9.5-5"/></svg>';
    return this.box = el('div', { className: 'maplibregl-ctrl maplibregl-ctrl-group' }, button);
  },
  onRemove() { this.box.remove(); },
}, 'top-right');
map.addControl(new maplibregl.ScaleControl(), 'bottom-left');
showHeight();
map.setPadding(framing());   // keeps the centre of the map clear of the panel
let mapReady = new Promise(done => map.once('load', done)), changing = 0;   // `changing`: a new theme is on its way, and nothing can be drawn
mapReady.then(lightenNames);
// On a phone the open attribution box hides popups; it stays one tap away.
if (!wide.matches) mapReady.then(() => document.querySelector('.maplibregl-ctrl-attrib-button')?.click());

function panelHeight() { return Math.round(Math.max(120, Math.min(0.85, sheet.compact ? 200 / innerHeight : sheet.share) * innerHeight)); }
function showHeight() { document.documentElement.style.setProperty('--panel-h', `${panelHeight()}px`); }
function setPanel({ open = true, compact = sheet.compact } = {}) {
  sheet.compact = compact;
  $('panel').classList.toggle('closed', !open);
  $('handle').ariaExpanded = String(open);
  showHeight();
}

function framing() {
  const covered = $('panel').classList.contains('closed') ? 60 : panelHeight() + 8;
  return wide.matches ? { top: 20, bottom: 20, left: 410, right: 60 } : { top: 64, bottom: covered, left: 8, right: 8 };
}

// The part of the map not covered by the header and the panel, as west,south,east,north.
function visibleBox() {
  const f = framing(), { clientWidth: w, clientHeight: h } = map.getContainer();
  const a = map.unproject([f.left, h - f.bottom]), b = map.unproject([w - f.right, f.top]);
  const clamp = (v, m) => Math.max(-m, Math.min(m, v)).toFixed(2);
  return [clamp(a.lng, 180), clamp(a.lat, 90), clamp(b.lng, 180), clamp(b.lat, 90)].join();
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
}

async function api(path) {
  const r = await fetch('/api/v1/' + path);
  const body = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(typeof body.detail === 'string' ? body.detail : `The server answered ${r.status}`);
  return body;
}

// Kept in this browser only. Browsers that block storage throw, and then nothing is remembered.
function remember(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch { /* not remembered */ } }
function recall(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } }

// Shown in the panel and in the simple view, whichever is open.
function message(...parts) {
  for (const id of ['message', 'simple-message']) {
    $(id).replaceChildren(...parts.filter(Boolean).map(p => p.cloneNode?.(true) ?? p));
    $(id).hidden = !$(id).hasChildNodes();
  }
}
function busy(on) { for (const id of ['panel', 'simple']) $(id).classList.toggle('busy', on); }

// ---- leaves --------------------------------------------------------------

let leaves = null;   // web/leaves.json: the shapes, and which one each genus or species has
const leavesReady = fetch('leaves.json').then(r => r.json()).then(d => {
  leaves = Object.assign(d, { paths: new Map() });
}).catch(() => {});   // without them the map has dots only

const leafOf = name => leaves?.species[name] ?? leaves?.genera[name.split(' ')[0]];

function leafIcon(name) {
  const icon = el('span', { className: 'leaf', ariaHidden: 'true' }), shape = leafOf(name);
  if (shape) icon.innerHTML = `<svg viewBox="0 0 ${leaves.box} ${leaves.box}"><path d="${leaves.shapes[shape]}"/></svg>`;
  return icon;
}

// The map asks for each picture when it first needs it: "leaf|shape|colour|pixels", and waits for it to be added.
map.setMissingStyleImageResolver(async id => {
  const [kind, shape, colour, across] = id.split('|');
  if (kind !== 'leaf' || !leaves || map.hasImage(id)) return;
  const ratio = Math.max(1, devicePixelRatio), size = Math.round(across * ratio), edge = Math.max(1.5, size / 16);
  const canvas = Object.assign(document.createElement('canvas'), { width: size, height: size }), c = canvas.getContext('2d');
  const path = new Path2D(leaves.shapes[shape] ?? leaves.shapes.egg), scale = (size - 2 * edge) / leaves.box;
  c.setTransform(scale, 0, 0, scale, edge, edge);
  Object.assign(c, { strokeStyle: HALO, lineWidth: 2 * edge / scale * 0.8, lineJoin: 'round', fillStyle: colour });
  c.stroke(path);
  c.fill(path);
  map.addImage(id, c.getImageData(0, 0, size, size), { pixelRatio: size / across });
});

// How large a leaf is drawn: its `size`, 20 to 64, tells how dense the species is, and `room` how large it can be without touching another
// at the `zoom` of its tile. Where there is room it grows, more so on a large screen; as one zooms in on a tile, the room grows with it.
let leafRange;   // the sizes for the least and the most dense, given room
function measureLeaves() {
  const { width, height } = map.getContainer().getBoundingClientRect(), large = Math.max(0, Math.min(1, (Math.min(width, height) - 400) / 500));
  const range = [40 + 36 * large, 80 + 40 * large].map(Math.round), changed = String(range) !== String(leafRange);
  leafRange = range;
  return changed;
}
const dense = ['interpolate', ['linear'], ['get', 'size'], 20, 0, 64, 1];
const drawn = times => ['min', ['*', times, ['get', 'room']], ['+', leafRange[0], ['*', leafRange[1] - leafRange[0], dense]]];
const drawnSize = ({ size, room, zoom }) => Math.min(room * 2 ** Math.max(0, map.getZoom() - zoom),
  leafRange[0] + (Math.max(20, Math.min(64, size)) - 20) / 44 * (leafRange[1] - leafRange[0]));
const byZoom = make => ['interpolate', ['exponential', 2], ['zoom'], ...[5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17].flatMap(z => [z, make(['^', 2, ['-', z, ['get', 'zoom']]])])];
// Pictures of several sizes, as one that is scaled down a lot looks ragged. A leaf keeps its picture while it grows. Tiles end at zoom 14, so those
// leaves grow for longer.
const leafImage = () => ['step', drawn(['case', ['<', ['get', 'zoom'], 14], 2, 4]), 28, 29, 44, 45, 80, 81, 120];

// Leaves for one genus in the colours of its species, or for every tree around in those of the tag cloud. The server gives each a
// size and a place where it touches no other (treemaps/scatter.py), so all are drawn, and place names give way to them, but for the main towns.
function syncLeaves(shown) {
  const place = !state.genus;
  const layer = leaves && (place ? state.view : state.data)?.layers?.leaves, wanted = layer && (place || (shown.length > 0 && $('show-records').checked));
  const url = layer && location.origin + layer.tiles;
  if (map.getSource('leaves') && (!wanted || sourceUrls.leaves !== url)) { for (const id of ['leaves', 'leaf-names', 'towns']) if (map.getLayer(id)) map.removeLayer(id); map.removeSource('leaves'); }
  if (!wanted) return;
  if (!map.getSource('leaves')) {
    map.addSource('leaves', { type: 'vector', tiles: [url], minzoom: layer.minzoom, maxzoom: 14 });
    map.addLayer({
      id: 'leaves', source: 'leaves', 'source-layer': layer.source_layer, type: 'symbol', minzoom: layer.minzoom,
      layout: {
        'icon-padding': 0, 'icon-allow-overlap': true,
      },
    });
    // The names have a layer of their own, below: the map places it after all the leaves, so no name runs across a leaf.
    map.addLayer({
      id: 'leaf-names', source: 'leaves', 'source-layer': layer.source_layer, type: 'symbol', minzoom: 13,
      layout: {
        'symbol-sort-key': ['-', 0, ['get', 'size']],
        'text-font': ['Noto Sans Italic'], 'text-size': 12, 'text-anchor': 'left', 'text-max-width': 7, 'text-justify': 'left',
      },
      paint: { 'text-halo-color': HALO, 'text-halo-width': 1.5 },
    });
    addTowns(layer.minzoom);
    sourceUrls.leaves = url;
  }
  const colours = place ? ['match', ['get', 'status'], ...Object.entries(STATUS_COLOURS).flat(), GREY]
    : ['match', ['get', 'species'], ...shown.flatMap(s => [s.name, colour(s.name)]), GREY];
  const filter = !place ? ['in', ['get', 'species'], ['literal', shown.map(s => s.name)]] : $('native-only').checked ? ['==', ['get', 'status'], 'native'] : null;
  for (const id of ['leaf-names', 'leaves']) { map.setFilter(id, filter); map.moveLayer(id); }
  if (map.getLayer('towns')) map.moveLayer('towns');
  measureLeaves();
  map.setLayoutProperty('leaves', 'icon-image', ['concat', 'leaf|', ['get', 'leaf'], '|', colours, '|', ['to-string', leafImage()]]);
  map.setLayoutProperty('leaves', 'icon-size', byZoom(times => ['/', drawn(times), leafImage()]));
  map.setLayoutProperty('leaf-names', 'text-offset', byZoom(times => ['interpolate', ['linear'], drawn(['*', 2, times]), 20, ['literal', [1.2, 0]], 128, ['literal', [5.7, 0]]]));
  const known = place && $('common').checked ? state.view.species.filter(s => s.common_name).flatMap(s => [s.name, s.common_name]) : [];
  const name = known.length ? ['match', ['get', 'species'], ...known, ['get', 'species']] : ['get', 'species'];
  map.setLayoutProperty('leaf-names', 'text-field', name);
  map.setPaintProperty('leaf-names', 'text-color', colours);
}

// Further out than the first leaves the map says so: for good where there is nothing else to see, for a moment where the dots remain.
const leavesFrom = () => state.view?.layers.leaves.minzoom ?? 5;
let hadLeaves = false;
function noteLeaves() {
  const place = !state.genus, first = place ? leavesFrom() : leaves && state.data?.layers?.leaves?.minzoom;
  const far = first != null && map.getZoom() < first;
  $('too-far').hidden = !(place && far);
  if (!place && far && hadLeaves && $('show-records').checked) hint('Zoom in to see the leaves', 4000);
  hadLeaves = first != null && !far;
}
map.on('zoom', noteLeaves);
$('too-far').onclick = () => map.easeTo({ zoom: leavesFrom() + 0.5 });

// The main towns, written over the leaves. The map places the names of the top layer first, so its own name of the same town then finds no room.
function addTowns(minzoom) {
  const own = map.getStyle().layers.find(l => l.type === 'symbol' && l['source-layer'] === 'place' && /city/.test(l.id));
  if (!own) return;   // the background map did not load, or has changed
  const city = ['==', ['get', 'class'], 'city'];
  map.addLayer({
    id: 'towns', source: own.source, 'source-layer': 'place', type: 'symbol', minzoom,
    filter: ['any', city, ['all', ['==', ['get', 'class'], 'town'], ['>=', ['zoom'], 9]]],
    layout: {
      'text-field': own.layout['text-field'], 'text-font': ['Noto Sans Bold'], 'text-size': ['case', city, 14, 12], 'text-max-width': 8,
      'text-padding': ['interpolate', ['linear'], ['zoom'], 5, 30, 10, 12], 'symbol-sort-key': ['+', ['case', city, 0, 100], ['coalesce', ['get', 'rank'], 50]],
    },
    paint: { 'text-color': dark ? '#f2f2f2' : '#111111', 'text-halo-color': dark ? '#000000' : '#ffffff', 'text-halo-width': 2 },
  });
}

// ---- themes --------------------------------------------------------------

// The dark maps write their place names in a grey that is hard to read.
function lightenNames() {
  if (dark) for (const l of map.getStyle().layers) {
    if (l.type !== 'symbol' || l['source-layer'] !== 'place') continue;
    map.setPaintProperty(l.id, 'text-color', '#c9c9c9');
    map.setPaintProperty(l.id, 'text-halo-color', '#000000');
  }
}

async function setTheme(name) {
  const mine = ++themeRequest;
  theme = name;
  showThemes(!$('themes').hidden);
  if (styleName() === shownStyle) { remember('map-theme', theme); return; }
  let style;
  try {
    const answer = await fetch(styleUrl());
    if (!answer.ok) throw Error();
    style = await answer.json();
  } catch {
    if (mine === themeRequest) { theme = recall('map-theme') ?? 'auto'; showThemes(!$('themes').hidden); hint('That map theme cannot be loaded now'); }
    return;
  }
  if (mine !== themeRequest) return;
  await mapReady;
  if (mine !== themeRequest) return;
  remember('map-theme', theme);
  setColours();
  changing++;
  mapReady = new Promise(done => map.once('style.load', done));
  map.setStyle(style, { diff: false });   // takes our layers away too
  await mapReady;
  changing--;
  sourceUrls = {};
  lightenNames();
  renderList();
  syncMap();
}
darkDevice.onchange = () => { if (theme === 'auto') setTheme('auto'); };

function showThemes(on) {
  $('themes').hidden = !on;
  $('theme-open').ariaExpanded = String(on);
  if (!on) return;
  $('themes').replaceChildren(el('legend', { textContent: 'Map theme' }), ...Object.entries(THEMES).map(([key, [name, , sample]]) => {
    const swatch = el('i', { className: 'sample' });
    if (sample) swatch.style.background = sample;
    return el('label', {}, el('input', { type: 'radio', name: 'theme', value: key, checked: key === theme, onchange: () => setTheme(key) }), swatch, name);
  }));
  $('themes').querySelector(':checked')?.focus({ preventScroll: true });
}
addEventListener('pointerdown', e => { if (!$('themes').hidden && !e.target.closest('#themes, #theme-open')) showThemes(false); });
addEventListener('keydown', e => { if (e.key === 'Escape' && !$('themes').hidden) { showThemes(false); $('theme-open').focus(); } });

// ---- data ----------------------------------------------------------------

// Asks again about what is on the screen. The list always describes that.
let asked = null, settle;   // asked: what the last question was about
function refresh({ again = false } = {}) {
  clearTimeout(settle);
  const about = [state.genus, state.solo, state.goal, visibleBox()].join();
  if (!again && about === asked) return;
  asked = about;
  return state.genus ? load() : loadTrees();
}
map.on('movestart', e => { if (e.originalEvent) state.goal = null; });
map.on('moveend', () => {
  keepView();
  clearTimeout(settle);
  settle = setTimeout(refresh, state.genus && state.data?.source === 'live' ? 900 : 350);   // GBIF should not be asked at every step
});

function question(more = {}) {
  const query = new URLSearchParams({ bbox: visibleBox(), lang, ...more });
  if (state.areas.some(a => a.code === state.goal && !['WORLD', 'EUROPE'].includes(a.code))) query.set('country', state.goal);
  return query;
}

function setPlace(code) {   // where the map is
  if (state.goal) code = state.goal;
  const changed = code !== state.area;
  state.area = $('area').value = code;
  if (changed || !state.genera.length) loadGenera();
}

function setAddress() { if ($('simple').hidden) history.replaceState(history.state, '', state.genus ? '?' + new URLSearchParams({ genus: state.genus }) : location.pathname); }

// More than the server counts (WIDEST_VIEW in app.py).
function tooWide() { const [w, s, e, n] = visibleBox().split(',').map(Number); return (e - w) * (n - s) > 4000 || e <= w; }

// Every tree on the map.
async function loadTrees() {
  const mine = ++request;
  setAddress();
  if (tooWide()) { busy(false); message(null); setPlace(state.area); renderView(); await mapReady; if (mine === request) syncMap(); return; }
  busy(true);
  if (!state.view) $('summary').textContent = 'Looking for trees…';
  try {
    const view = await api(`trees?${question()}`);
    if (mine !== request) return;
    state.view = view;
    message(null);
    setPlace(view.area.code);
    await leavesReady;
    if (mine !== request) return;
    renderView();
    await mapReady;
    if (mine === request) syncMap();
  } catch (e) {
    if (mine !== request) return;
    asked = null;
    if (!state.view) $('summary').textContent = 'Treemaps';
    message(e.message);
  } finally {
    if (mine === request) busy(false);
  }
}

// One genus on the map.
async function load() {
  const mine = ++request;
  setAddress();
  busy(true);
  const changed = state.data?.genus !== state.genus;
  if (changed) $('summary').textContent = `Loading ${state.genus}…`;
  try {
    const data = await api(`genera/${encodeURIComponent(state.genus)}/species?${question({ area: 'HERE', ...(state.solo && { include: state.solo }) })}`);   // it may be a rare one
    if (mine !== request) return;
    if (changed) { state.hue.clear(); state.chosen.clear(); }
    state.data = data;
    state.genus = input.value = data.genus;
    setAddress();
    assignHues(data.species);
    if (state.solo && !state.hue.has(state.solo) && state.hue.size) {   // the only species on the map should not be grey
      const [last, hue] = [...state.hue].at(-1);
      state.hue.delete(last);
      state.hue.set(state.solo, hue);
    }
    message(data.species.length ? null : `No ${data.genus} on record in this view. Move the map or zoom out.`);
    setPlace(data.place.code);
    renderList();
    keepView();
    await Promise.all([mapReady, leavesReady]);
    if (mine === request) { renderList(); syncMap(); }
  } catch (e) {
    if (mine !== request) return;
    asked = null;
    message(e.message);
    if (changed) {
      state.data = null;
      $('summary').textContent = state.genus;
      $('species').replaceChildren();
      $('others').textContent = '';
      await mapReady;
      syncMap();
    }
  } finally {
    if (mine === request) busy(false);
  }
}

// Shows one genus, or one species of it, or with null every tree.
function show(genus, species = null) {
  Object.assign(state, { genus, solo: species });
  card?.remove();
  hint(null);
  message(null);
  document.querySelectorAll('.maplibregl-popup-close-button').forEach(b => b.click());
  input.value = genus ?? '';
  $('genus-close').hidden = !genus;
  $('by-genus').hidden = !genus;
  $('by-place').hidden = Boolean(genus);
  $('content').scrollTop = 0;
  if (genus) $('show-records').checked = $('show-inventory').checked = true;
  if (!genus && state.view) renderView();
  if (genus && state.data?.genus === genus) renderList();
  if (!wide.matches) setPanel({ open: !$('panel').classList.contains('closed'), compact: Boolean(species) });
  map.setPadding(framing());
  keepView();
  mapReady.then(syncMap);
  return refresh({ again: true });
}

// The most recorded species get the hues, and those that already have one keep it.
// Nothing is released while the genus is shown, so a species has its colour when it comes back into view.
function assignHues(species) {
  const free = HUES.map((_, i) => i).filter(i => ![...state.hue.values()].includes(i));
  for (const s of species) if (free.length && !state.hue.has(s.name)) state.hue.set(s.name, free.shift());
}

const colour = name => HUES[state.hue.get(name)] ?? GREY;
const visible = name => state.solo ? state.solo === name : state.chosen.get(name) ?? state.hue.has(name);

// ---- list ----------------------------------------------------------------

function statusText(s) {
  const where = state.data.place.name;
  const text = {
    native: null,
    introduced: 'introduced',
    unlisted: `⚠ not listed for ${where}`,
    unknown: '⚠ name not in the checklist',
  }[s.status];
  const synonym = s.accepted_name && s.accepted_name !== s.name ? `= ${s.accepted_name}` : null;
  return [s.common_name, synonym, text].filter(Boolean).join(' · ');
}

// Whom the data in view comes from and on what terms: a line that always stays at the bottom of the panel, and all of it at the end of the list.
function showCredits(d) {
  const where = (d.place ?? d.area).name;
  const link = (text, href) => el('a', { href, target: '_blank', rel: 'noopener', textContent: text });
  $('credits-line').replaceChildren(el('span', { textContent: `${where}: ${[...new Set(d.attribution.map(a => a.short))].join(', ')}` }), el('u', { textContent: 'Credits and terms' }));
  $('credits-area').textContent = where;
  $('sources').replaceChildren(...d.attribution.map(a => el('li', {}, link(a.name, a.url), `: ${a.what}. ${a.licences.join(' or ')}.${a.changes ? ` Changed here: ${a.changes}.` : ''}`)));
  $('terms').replaceChildren(...d.terms.flatMap(t => [el('dt', {}, link(t.licence, t.url)), el('dd', {}, el('q', { lang: t.lang, textContent: t.terms }))]));
}

function renderList() {
  const d = state.data;
  if (!state.genus || d?.genus !== state.genus) return;
  $('summary').replaceChildren(el('b', {}, el('em', { textContent: d.genus })), d.source === 'own'
    ? ` in this view · ${fmt.format(d.squares)} squares of 1 km, ${fmt.format(d.surveyed)} surveyed`
    : ` in this view · ${fmt.format(d.records)} observations · ${fmt.format(d.inventory)} plots`);
  $('species').replaceChildren(...d.species.map(s => {
    const box = el('input', { type: 'checkbox', checked: visible(s.name), ariaLabel: `Show ${s.name}` });
    box.onchange = () => {
      if (state.solo) {   // leaving solo: keep what is on screen, plus this change
        for (const o of d.species) state.chosen.set(o.name, o.name === state.solo);
        state.solo = null;
        keepView();
      }
      state.chosen.set(s.name, box.checked);
      renderList(); syncMap();
    };
    const pick = el('button', { type: 'button', className: 'pick', title: 'Show only this species', ariaPressed: String(state.solo === s.name) },
      el('em', { textContent: s.name }), el('small', { textContent: statusText(s) }));
    pick.prepend(leafIcon(s.name));
    pick.onclick = () => { state.solo = state.solo === s.name ? null : s.name; keepView(); renderList(); syncMap(); };
    const swatch = el('span', { className: 'swatch' });
    const row = el('li', { className: state.solo === s.name ? 'solo' : '' },
      el('label', {}, box, swatch), pick,
      el('span', { className: 'counts' }, el('b', { textContent: fmt.format(s.squares ?? s.records) }),
        s.surveyed ? `${fmt.format(s.surveyed)} surveyed` : s.inventory ? `${fmt.format(s.inventory)} plots` : null));
    row.style.setProperty('--c', colour(s.name));
    return row;
  }));
  const notes = [];
  if (d.others.species) notes.push(`${d.others.species} more species, with ${d.source === 'own' ? `${fmt.format(d.others.squares)} squares` : `${fmt.format(d.others.records)} observations`} in total, are not shown.`);
  if (d.checklist_note) notes.push(`Native status is for ${d.checklist_note} as a whole.`);
  if (woodsNote(d)) notes.unshift(woodsNote(d));
  $('others').textContent = notes.join(' ');
  showCredits(d);
}

// ---- map -----------------------------------------------------------------

// `scale` is a number or an expression.
const radius = scale => ['interpolate', ['linear'], ['zoom'], ...[[3, 1.1], [6, 2], [10, 5], [14, 8]].flatMap(([z, r]) => [z, ['*', r, scale]])];
// GBIF sends one dot per cell, so a dot grows with the number of records in it: 1 -> 1x, 100 -> 2x, 10,000 -> 3x.
const perCell = ['+', 1, ['*', 0.5, ['log10', ['max', 1, ['get', 'total']]]]];

let sourceUrls = {};

function syncMap() {
  if (changing) return;
  noteLeaves();
  const d = state.genus && state.data?.genus === state.genus ? state.data : null;
  const shown = d ? d.species.filter(s => visible(s.name)) : [];
  const live = d?.source === 'live' ? d.layers : {}, own = d?.source === 'own' ? d.layers.squares : null;
  const sightings = $('show-records').checked, surveys = $('show-inventory').checked;
  const wanted = new Map();
  if (live.records && sightings) {
    for (const s of shown) if (s.records) for (const key of s.gbif_keys) wanted.set(`records-${d.area.code}-${key}`, [s, key]);
  }
  for (const layer of map.getStyle().layers.map(l => l.id)) {
    if (layer.startsWith('records-') && !wanted.has(layer)) { map.removeLayer(layer); map.removeSource(layer); }
  }
  const names = shown.map(s => [s.name, colour(s.name)]);
  const ring = { 'circle-color': 'transparent', 'circle-radius': radius(1.4), 'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 4, 0.8, 10, 2] };
  const dot = { 'circle-radius': radius(['*', 0.9, perCell]), 'circle-opacity': 0.8, 'circle-stroke-color': HALO, 'circle-stroke-width': ['step', ['zoom'], 0, 9, 1] };
  // The large rings of the forest inventories go below the small dots.
  syncPoints('inventory', live.inventory, surveys, shown.flatMap(s => (s.inventory_names ?? []).map(n => [n, colour(s.name)])), 'circle-stroke-color', ring);
  // In our own copy a square with an inventory is a ring; its other sightings show only when the inventories are off.
  syncPoints('own-surveys', own, surveys, names, 'circle-stroke-color', ring, ['survey', 'both']);
  syncPoints('own-sightings', own, sightings, names, 'circle-color', dot, surveys ? ['sighting'] : ['sighting', 'both']);
  syncWoods(d?.layers.woods, shown, surveys);
  // Commonest first, so rarer species end up on top.
  for (const [id, [s, key]] of wanted) {
    if (!map.getSource(id)) {
      map.addSource(id, { type: 'vector', tiles: [d.layers.records.tiles.replace('{key}', key)], ...(d.area.in_europe && { bounds: EUROPE }), maxzoom: 14 });
      map.addLayer({
        id, source: id, 'source-layer': d.layers.records.source_layer, type: 'circle',
        paint: { 'circle-radius': radius(perCell), 'circle-opacity': 0.75, 'circle-stroke-color': HALO, 'circle-stroke-width': ['step', ['zoom'], 0, 8, 1] },
      });
    }
    map.setPaintProperty(id, 'circle-color', colour(s.name));
    map.moveLayer(id);
  }
  syncLeaves(shown);
}

// Woods with the species among their main trees, as pale areas under the dots; only for a single species, as several would mix.
function syncWoods(layer, shown, on) {
  const s = on && layer && shown.length === 1 && shown[0].woods_ha ? shown[0] : null;
  const url = s && location.origin + layer.tiles.replace('{species}', encodeURIComponent(s.name));
  if (map.getSource('woods') && sourceUrls.woods !== url) {
    map.removeLayer('woods-edge'); map.removeLayer('woods'); map.removeSource('woods');
  }
  if (!s) return;
  if (!map.getSource('woods')) {
    map.addSource('woods', { type: 'vector', tiles: [url], minzoom: layer.minzoom, maxzoom: layer.maxzoom,
      attribution: 'Woods: ' + layer.regions.filter(r => s.woods_in.includes(r.name)).map(r => `<a href="${r.url}">${r.name}</a>`).join(', ') });
    const names = map.getStyle().layers.find(l => l.type === 'symbol')?.id;   // place names stay readable on top
    map.addLayer({ id: 'woods', source: 'woods', 'source-layer': layer.source_layer, type: 'fill', paint: { 'fill-opacity': 0.3 } }, names);
    map.addLayer({ id: 'woods-edge', source: 'woods', 'source-layer': layer.source_layer, type: 'line',
      paint: { 'line-opacity': 0.7, 'line-width': ['interpolate', ['linear'], ['zoom'], 9, 0, 12, 0.8] } }, names);
    sourceUrls.woods = url;
  }
  map.setPaintProperty('woods', 'fill-color', colour(s.name));
  map.setPaintProperty('woods-edge', 'line-color', colour(s.name));
}

const inWords = names => new Intl.ListFormat('en').format(names);

function woodsNote(d) {
  const [s, ...more] = d.species.filter(s => visible(s.name));
  if (!s?.woods_ha || more.length) return null;
  const others = d.layers.woods.regions.map(r => r.name).filter(name => !s.woods_in.includes(name));
  return `Pale areas are woods with ${s.name} among the main trees: ${fmt.format(s.woods_ha)} hectares in ${inWords(s.woods_in)}. `
    + (others.length ? `The forest ${others.length > 1 ? 'maps' : 'map'} of ${inWords(others)} ${others.length > 1 ? 'name' : 'names'} none. ` : '')
    + (s.woods_in.includes('France') ? 'In France only pure stands are named, not mixed woods. ' : '')
    + 'Woods elsewhere are not mapped here.';
}

// A layer whose tiles hold all species of the genus, told apart by the property `species`.
function syncPoints(id, layer, on, names, colourProperty, paint, kinds) {
  const url = layer && location.origin + layer.tiles;
  const wanted = on && url && names.length > 0;
  if (map.getSource(id) && (!wanted || sourceUrls[id] !== url)) { map.removeLayer(id); map.removeSource(id); }
  if (!wanted) return;
  if (!map.getSource(id)) {
    map.addSource(id, { type: 'vector', tiles: [url], maxzoom: 12 });
    map.addLayer({ id, source: id, 'source-layer': layer.source_layer, type: 'circle', paint });
    sourceUrls[id] = url;
  }
  const listed = ['in', ['get', 'species'], ['literal', names.map(n => n[0])]];
  map.setFilter(id, kinds ? ['all', listed, ['in', ['get', 'kind'], ['literal', kinds]]] : listed);
  map.setPaintProperty(id, colourProperty, ['match', ['get', 'species'], ...names.flat(), GREY]);
  // Commonest first, so rarer species end up on top.
  map.setLayoutProperty(id, 'circle-sort-key', ['match', ['get', 'species'], ...names.flatMap(([n], i) => [n, i]), 0]);
  map.moveLayer(id);
}

map.on('click', async e => {
  const leaf = leafAt(e.point);
  if (leaf) { showTree(leaf); return; }
  if (!state.genus || state.data?.genus !== state.genus) return;
  const { lng, lat } = e.lngLat.wrap();
  const kmPerPixel = 156.543 * Math.cos(lat * Math.PI / 180) / 2 ** (map.getZoom() + 1);
  const km = Math.max(1, Math.min(50, Math.round(kmPerPixel * 24)));
  const box = el('div', { className: 'near', textContent: 'Looking…' });
  const popup = new maplibregl.Popup({ maxWidth: '280px', padding: framing() }).setLngLat(e.lngLat).setDOMContent(box).addTo(map);
  try {
    const d = await api('near?' + new URLSearchParams({ genus: state.genus, lat: lat.toFixed(3), lon: lng.toFixed(3), radius_km: km, area: state.data.area.code, lang }));
    box.replaceChildren(el('b', {}, el('em', { textContent: d.genus }), ` within ${d.radius_km} km`),
      d.species.length
        ? el('ul', {}, ...d.species.slice(0, 8).map(s => el('li', {}, el('button', { type: 'button', textContent: s.name, title: 'About this tree',
            onclick: () => { popup.remove(); showTree({ name: s.name, size: 0, at: [lng, lat] }); } }),
            d.source === 'own'
              ? `: ${fmt.format(s.squares)} square${s.squares === 1 ? '' : 's'}${s.surveyed ? `, ${fmt.format(s.surveyed)} surveyed` : ''}`
              : `: ${fmt.format(s.records)}${s.inventory ? ` + ${fmt.format(s.inventory)} plots` : ''}`)))
        : el('p', { textContent: 'No records. That does not prove it is absent.' }));
  } catch (err) {
    box.textContent = err.message;
  }
  popup.setLngLat(e.lngLat);   // re-anchor now that the size is known
});

// ---- one tree ------------------------------------------------------------

let card = null;   // the popup about a tapped leaf

// The leaf, or name of one, at a point of the screen, as { name, size, at }. A finger may miss it a little.
function leafAt({ x, y }) {
  const layers = ['leaves', 'leaf-names'].filter(id => map.getLayer(id));
  if (!layers.length) return null;
  const off = at => { const p = map.project(at); return Math.hypot(p.x - x, p.y - y); };
  // Leaves of one species and size in a tile come as a single feature with several points: the nearest is meant.
  const nearest = found => found.flatMap(({ properties: { species: name, ...sizes }, geometry: { type, coordinates } }) =>
    (type === 'Point' ? [coordinates] : coordinates).map(at => ({ name, size: drawnSize(sizes), at }))).sort((a, b) => off(a.at) - off(b.at))[0];
  const reach = 12;
  return nearest(map.queryRenderedFeatures([x, y], { layers }).slice(0, 1))
    ?? nearest(map.queryRenderedFeatures([[x - reach, y - reach], [x + reach, y + reach]], { layers })) ?? null;
}

// `densest`: what the server said about the place, when the map went there to show the species.
async function showTree({ name, size, at: [lon, lat], densest = null }) {
  const box = el('div', { className: 'tree' }, el('h3', { textContent: name }), el('p', { textContent: 'Looking…' }));
  const popup = card = new maplibregl.Popup({ maxWidth: '300px', offset: size / 2 + 2, padding: framing(), className: 'tree-card' })
    .setLngLat([lon, lat]).setDOMContent(box).addTo(map);
  let d;
  try {
    d = await api('tree?' + new URLSearchParams({ name, lat: lat.toFixed(4), lon: lon.toFixed(4) }));
  } catch (e) {
    box.lastChild.textContent = e.message;
    return;
  }
  const near = !state.genus && state.view?.species.find(s => s.name === name), n = d.here?.records ?? 0;
  const squares = c => `${fmt.format(c)} square${c === 1 ? '' : 's'}`;
  const status = { native: `Native in ${d.area.name}`, introduced: `Introduced in ${d.area.name}`, unlisted: `Not listed for ${d.area.name}`, unknown: 'Name not in the checklist' }[d.status];
  const facts = [
    ['In the checklist', d.accepted_name && d.accepted_name !== name ? d.accepted_name : null],
    ['In this 1 km square', d.here && [n && `${fmt.format(n)} observation${n === 1 ? '' : 's'}`, d.here.surveyed && 'forest survey'].filter(Boolean).join(', ')],
    ['In this view', near && near.squares > 0 && `${fmt.format(near.squares)} of ${squares(state.view.squares)}${state.view.square_km > 1 ? ` of ${state.view.square_km} km` : ''}`],
    [d.area.name, d.area.code !== 'EUROPE' && d.countries[d.area.code] > 0 && squares(d.countries[d.area.code])],
    ['Europe', d.europe > 0 && squares(d.europe)],
    ['World', densest && `${fmt.format(densest.records)} observations, densest here`],
  ].filter(([, value]) => value);
  const link = (text, href) => el('a', { textContent: text, href, target: '_blank', rel: 'noopener' }), query = encodeURIComponent(name);
  const only = el('button', { type: 'button', textContent: 'Show only this tree' });
  const others = el('div', { className: 'relatives', hidden: true });
  only.onclick = () => show(d.genus, name);
  const alike = el('button', { type: 'button', className: 'main', textContent: 'Similar trees: tell them apart' });
  alike.onclick = () => openSimilar(name, lon, lat);
  const plain = d.common_names[lang] ?? d.common_names.en, kind = [d.family, d.lifeform].filter(Boolean).join(', ');
  box.classList.add(d.status);
  box.replaceChildren(el('header', {}, leafIcon(name), el('div', {}, el('h3', { textContent: name }),
    plain ? el('p', { textContent: plain }) : null, kind ? el('p', { className: 'kind', textContent: kind }) : null,
    el('p', { className: 'status', textContent: status }))),
    alike, others,
    d.native_in.length ? el('p', { className: 'range', textContent: `Native to ${some(d.native_in, 3)}` }) : '',
    el('dl', {}, ...facts.flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', { textContent: v })])),
    el('footer', {}, state.genus && state.solo === name ? null : only, link('Wikipedia', `https://${lang}.wikipedia.org/w/index.php?search=${query}`), link('GBIF', `https://www.gbif.org/species/search?q=${query}`)));
  const settle = () => {   // now that the size is known
    if (!popup.isOpen()) return;
    // Above or below the leaf, wherever the map has to move less to show all of the card.
    const f = framing(), { x, y } = map.project([lon, lat]), { offsetWidth: w, offsetHeight: h } = popup.getElement(), gap = size / 2 + 2;
    const above = Math.max(0, h + gap + f.top - y), below = Math.max(0, y + gap + h - (innerHeight - f.bottom));
    popup.options.anchor = (above <= below ? 'bottom' : 'top') + (x - w / 2 < f.left ? '-left' : x + w / 2 > innerWidth - f.right ? '-right' : '');
    popup.setLngLat([lon, lat]);
    uncover(popup.getElement().getBoundingClientRect());
  };
  settle();
  try {
    const { species } = await api(`genera/${encodeURIComponent(d.genus)}/relatives?${new URLSearchParams({ of: name, lang })}`);
    if (!species.length || !popup.isOpen()) return;
    others.append(el('h4', {}, 'Others of the genus ', el('em', { textContent: d.genus }), ': tap to go there'), el('ul', {}, ...species.map(s =>
      el('li', {}, el('button', { type: 'button', title: [s.common_name, s.native_in.join(', ')].filter(Boolean).join(': '), onclick: () => visit(s.name) },
        leafIcon(s.name), el('span', {}, el('em', { textContent: s.name }), el('small', { textContent: some(s.native_in, 1) })))))));
    others.hidden = false;
    settle();
  } catch { /* the card is useful without them */ }
}

const some = (names, n) => names.slice(0, n).join(', ') + (names.length > n ? '…' : '');

// Goes to where in the world a species is most recorded within its native range, and shows its map there.
let visiting = 0;
async function visit(name) {
  const mine = ++visiting;
  card?.remove();
  hint(`Looking for where ${name} grows…`, 15_000);
  try {
    const d = await api('densest?' + new URLSearchParams({ name }));
    if (mine !== visiting) return;
    hint(null);
    Object.assign(state, { genus: d.genus, solo: name, goal: null });
    const arrived = new Promise(done => map.once('moveend', done));
    map.flyTo({ center: d.at, zoom: d.area.code === 'EUROPE' ? 10 : 7, maxDuration: 4000 });
    await arrived;
    await show(d.genus, name);
    if (mine !== visiting || state.genus !== d.genus || !map.getBounds().contains(d.at)) return;   // the user went elsewhere
    showTree({ name, size: 12, at: d.at, densest: d });
  } catch (e) {
    if (mine === visiting) hint(e.message);
  }
}

// Moves the map a little if the header or the panel would cover part of a card.
function uncover(r) {
  const f = framing(), low = Math.max(0, r.bottom - (innerHeight - f.bottom)), high = Math.max(0, f.top - r.top);
  const right = Math.max(0, r.right - (innerWidth - f.right)), left = Math.max(0, f.left - r.left);
  if (low || high || left || right) map.panBy([right - left, high ? -high : low], { duration: 250 });
}

function keepView() {
  const { lng, lat } = map.getCenter().wrap();
  remember('view', { genus: state.genus, solo: state.solo, lon: lng, lat, zoom: map.getZoom() });
}

// ---- every tree ----------------------------------------------------------

const CLOUD = 60, ROWS = 300;   // more names than this are only in the list, and more than that are nowhere
let hinting;

// A line on the map itself for a moment, as the panel may be hidden.
function hint(text, time = 3000) {
  clearTimeout(hinting);
  $('hint').textContent = text ?? '';
  $('hint').hidden = !text;
  if (text) hinting = setTimeout(() => hint(null), time);
}

if (matchMedia('(hover: hover)').matches) {
  for (const id of ['leaves', 'leaf-names']) {
    map.on('mouseenter', id, () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', id, () => { map.getCanvas().style.cursor = ''; });
  }
}

const inWoods = s => `${percent.format(Math.max(s.woods_share, 0.01))} in woods`;
const foundIn = (s, d) => [s.squares && `found in ${fmt.format(s.squares)} of ${fmt.format(d.squares)} squares${s.surveyed ? `, ${fmt.format(s.surveyed)} surveyed` : ''}`,
  s.woods_share && `a main tree in woods on ${percent.format(Math.max(s.woods_share, 0.01))} of the area`].filter(Boolean).join('; ');

// Latin names, unless common ones are asked for. Two trees can share a common name: the one found more often gets it.
const commonName = (s, all) => $('common').checked && s.common_name && all.find(o => o.common_name === s.common_name) === s ? s.common_name : null;

function renderView() {
  if (state.genus) return;
  const d = tooWide() ? null : state.view, asList = $('as-list').checked;
  $('cloud').hidden = $('common-label').hidden = asList;   // the list always has both names
  $('place-list').hidden = !asList;
  if (!d) {
    $('summary').textContent = 'Zoom in to see the trees';
    for (const id of ['cloud', 'place-list', 'place-help', 'place-note']) $(id).replaceChildren();
    return;
  }
  const listed = d.species.filter(s => !$('native-only').checked || s.status === 'native');
  $('summary').replaceChildren(el('b', { textContent: `${fmt.format(listed.length)} tree species` }), ' in this view');
  $('place-help').replaceChildren(...(listed.length ? [
    asList ? '' : `Larger: found in more of the ${d.square_km} km squares, or a main tree in more of the woods. `,
    el('b', { className: 'native', textContent: 'Native' }), ', ', el('b', { className: 'introduced', textContent: 'introduced' }),
    ` or not listed in ${d.area.name}. Tap a name to see only that tree, or a leaf on the map for its details and similar trees.`,
  ] : [`Nothing on record in this view. That does not prove there are no trees.${d.covers.length ? ` Our records cover only ${d.covers.join(' and ')} so far, and forest maps only some countries: elsewhere, type a genus.` : ''}`]));

  const top = Math.max(...listed.map(s => s.likely));
  const byName = new Intl.Collator(lang).compare;
  const plain = s => commonName(s, d.species), label = s => plain(s) ?? s.name;
  $('cloud').replaceChildren(...listed.slice(0, CLOUD).sort((a, b) => byName(label(a), label(b))).map(s => {
    const tag = el('button', { type: 'button', className: s.status, title: `${[s.name, s.common_name].filter(Boolean).join(', ')}: ${foundIn(s, d)}` },
      leafIcon(s.name), plain(s) ?? el('em', { textContent: s.name }));
    tag.style.fontSize = `${(13 + 21 * s.likely / top).toFixed(1)}px`;
    tag.onclick = () => show(s.genus, s.name);
    return el('li', {}, tag);
  }));
  $('place-list').replaceChildren(...listed.slice(0, ROWS).map(s => {
    const status = { native: 'native', introduced: 'introduced', unlisted: `not listed for ${d.area.name}`, unknown: 'name not in the checklist' }[s.status];
    const pick = el('button', { type: 'button', className: 'pick', title: 'Show its map' },
      el('em', { textContent: s.name }), el('small', { textContent: [s.common_name, status].filter(Boolean).join(' · ') }));
    pick.prepend(leafIcon(s.name));
    pick.className += ` ${s.status}`;
    pick.onclick = () => show(s.genus, s.name);
    return el('li', {}, pick, el('span', { className: 'counts' }, el('b', { textContent: s.squares ? `${fmt.format(s.squares)} of ${fmt.format(d.squares)}` : inWoods(s) }),
      s.squares && s.woods_share ? inWoods(s) : ''));
  }));
  const notes = [];
  if (!asList && listed.length > CLOUD) notes.push(`${fmt.format(listed.length - CLOUD)} rarer species are left out: tick “As a list”${listed.length > ROWS ? ', and zoom in,' : ''} to see them.`);
  if (asList && listed.length > ROWS) notes.push(`${fmt.format(listed.length - ROWS)} rarer species are left out: zoom in to see them.`);
  if (d.checklist_note) notes.push(`Native status is for ${d.checklist_note} as a whole.`);
  $('place-note').textContent = notes.join(' ');
  showCredits(d);
}

// [lon, lat] of the device. Fails with an error that says what the user can do about it.
// On a page without HTTPS the error has a `link` to the same page with it, if the server has one.
async function whereAmI() {
  if (!window.isSecureContext) {
    const { https_port: port } = await api('health').catch(() => ({}));
    throw Object.assign(Error('Browsers give your location only to HTTPS pages, and this page is not one.'), {
      link: port && el('a', { href: `https://${location.hostname}:${port}/?${$('simple').hidden ? 'here' : 'simple'}=1`, textContent: 'Open the HTTPS page' }) });
  }
  return new Promise((found, fail) => {
    if (!navigator.geolocation) return fail(Error('This browser cannot tell your location.'));
    navigator.geolocation.getCurrentPosition(
      p => found([p.coords.longitude, p.coords.latitude]),
      e => fail(Error(e.code === 1 ? 'Your location is blocked: allow it for this page in the settings of the browser or phone.' : 'Your location could not be found just now.')),
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 });
  });
}

// The button on the map. MapLibre's own one goes dead, without a word, once the location is refused.
const me = new maplibregl.Marker({ element: el('div', { className: 'me' }) });
async function findMe() {
  $('find-me').classList.add('busy');
  try {
    const here = await whereAmI();
    state.goal = null;
    me.setLngLat(here).addTo(map);
    map.easeTo({ center: here, zoom: Math.max(map.getZoom(), 11) });
    message(null);
  } catch (e) {
    message(`${e.message} You can move the map by hand. `, e.link);
  } finally {
    $('find-me').classList.remove('busy');
  }
  if ($('message').hidden) return;
  if ($('panel').classList.contains('closed')) { setPanel(); map.easeTo({ padding: framing(), duration: 200 }); }
  $('content').scrollTop = 0;
}

$('all-trees').onclick = () => show(null);
$('native-only').onchange = () => { renderView(); mapReady.then(syncMap); };
$('as-list').onchange = renderView;
$('common').checked = Boolean(recall('common-names'));
$('common').onchange = () => { remember('common-names', $('common').checked); renderView(); renderSimple(); mapReady.then(syncMap); };

// ---- similar trees -------------------------------------------------------

const MAIN_PARTS = ['shape', 'edge', 'stalk', 'detail', 'fruit', 'flower', 'bark', 'other'];
const PART_NAMES = { shape: 'Leaf', edge: 'Lobes, edge', stalk: 'Leaf stalk', detail: 'Peculiar', fruit: 'Fruit', flower: 'Flower', bark: 'Bark', twig: 'Twig', bud: 'Bud', habit: 'Shape', place: 'Where', other: 'Also' };
const alike = { answer: null, steps: false, path: [] };   // path: the choices made so far, 0 or 1 each
let alikeRequest = 0;

async function openSimilar(name, lon, lat) {
  const mine = ++alikeRequest;
  Object.assign(alike, { answer: null, steps: false, path: [] });
  $('similar-title').textContent = name;
  $('similar-leaf').replaceChildren(leafIcon(name));
  $('similar-common').textContent = '';
  $('similar-content').replaceChildren(el('p', { textContent: 'Looking…' }));
  if (!$('similar').open) $('similar').showModal();
  try {
    const answer = await api('similar?' + new URLSearchParams({ name, lat: lat.toFixed(4), lon: lon.toFixed(4), lang }));
    if (mine !== alikeRequest) return;
    alike.answer = answer;
    $('similar-title').textContent = answer.name;
    $('similar-common').textContent = answer.this.common_name ?? '';
    $('similar-planted').checked = answer.this.status !== 'native';   // where one planted tree is, there may be others
    renderSimilar();
  } catch (e) {
    if (mine === alikeRequest) $('similar-content').replaceChildren(el('p', { textContent: e.message }));
  }
}

function renderSimilar() {
  const a = alike.answer;
  $('similar-compare').ariaPressed = String(!alike.steps);
  $('similar-steps').ariaPressed = String(alike.steps);
  if (!a) return;
  $('similar-content').replaceChildren(...(alike.steps ? stepByStep(a) : comparisons(a)), ...sourcesOf(a));
}

const whereabouts = (a, o) => !a.recorded ? `${{ native: 'Native in', introduced: 'Introduced in' }[o.status] ?? 'Not listed for'} ${a.place}` : ({
  near: `On record in ${fmt.format(o.squares)} square${o.squares === 1 ? '' : 's'} within ${a.radius_km} km${o.status === 'native' ? '' : ', planted or introduced'}`,
  planted: `Planted or introduced in ${a.place}, not on record nearby`,
  country: `Native in ${a.place}, not on record nearby`,
  elsewhere: `Not on record in ${a.place}`,
})[o.where];

const unchecked = o => o.checked ? null : el('p', { className: 'unchecked', textContent: 'From general knowledge: no source was checked.' });
const describeTree = o => el('dl', {}, ...MAIN_PARTS.filter(p => o[p]).flatMap(p => [el('dt', { textContent: PART_NAMES[p] }), el('dd', { textContent: o[p] })]));

function versus(a, o) {
  const title = el('h3', {}, leafIcon(o.name), el('span', {}, el('em', { textContent: o.name }), o.common_name ? ` ${o.common_name}` : ''));
  const where = el('p', { className: `where ${o.status}`, textContent: whereabouts(a, o) });
  if (!o.differences) return el('li', {}, title, where, el('details', {}, el('summary', { textContent: 'What it looks like' }), describeTree(o)), unchecked(o) ?? '');
  return el('li', {}, title, where, el('table', {},
    el('thead', {}, el('tr', {}, el('td'), el('th', { scope: 'col', textContent: short(a.name) }), el('th', { scope: 'col', textContent: short(o.name) }))),
    el('tbody', {}, ...o.differences.map(([part, one, other]) => el('tr', {}, el('th', { scope: 'row', textContent: PART_NAMES[part] }), el('td', { textContent: one }), el('td', { textContent: other }))))));
}
const short = name => name.replace(/^(\S)\S+/, '$1.');

function comparisons(a) {
  const planted = $('similar-planted').checked, here = o => o.where === 'near' || (planted && o.where === 'planted');
  const alikeHere = a.others.filter(o => o.differences && here(o)), rest = a.others.filter(o => !o.differences && here(o)), away = a.others.filter(o => o.differences && !here(o));
  const list = rows => el('ul', { className: 'versus' }, ...rows.map(o => versus(a, o)));
  return [
    el('section', { className: 'self' }, describeTree(a.this), unchecked(a.this)),
    a.note && el('p', { className: 'note', textContent: a.note }),
    el('h4', { textContent: alikeHere.length ? 'Easily confused with, around here' : 'No tree on record around here is easily confused with it' }), list(alikeHere),
    ...(rest.length ? [el('h4', {}, 'Other ', el('em', { textContent: a.genus }), ' around here'), list(rest)] : []),
    a.undescribed.length ? el('p', { className: 'note', textContent: `Also on record nearby, but without a description: ${a.undescribed.join(', ')}.` }) : null,
    away.length ? el('details', {}, el('summary', { textContent: `${away.length} more that ${away.length === 1 ? 'is' : 'are'} similar, but not expected here` }), list(away)) : null,
  ].filter(Boolean);
}

function stepByStep(a) {
  let at = a.keys[$('similar-planted').checked ? 'planted' : 'near'];
  if (!at) return [el('p', { textContent: `There is nothing to choose between: no other ${a.genus} that we can describe is on record around here.${$('similar-planted').checked ? '' : ' Tick the box above to add planted trees.'} Similar trees of other genera are under “Compare”.` })];
  const trail = [];
  alike.path.forEach((choice, i) => {
    const { part, text, next } = at.choices[choice];
    trail.push(el('li', {}, el('button', { type: 'button', title: 'Change this answer', onclick: () => { alike.path.length = i; renderSimilar(); } }, el('b', { textContent: PART_NAMES[part] }), ` ${text}`)));
    at = next;
  });
  const past = trail.length ? [el('ol', { className: 'trail' }, ...trail)] : [el('p', { className: 'note' }, 'Look at the tree and choose what fits. The questions only tell apart the ', el('em', { textContent: a.genus }), ` ${!a.recorded ? `native in ${a.place}${$('similar-planted').checked ? ' or introduced there' : ''}` : 'on record '}${!a.recorded ? '' : $('similar-planted').checked ? `within ${a.radius_km} km or planted in ${a.place}` : `within ${a.radius_km} km`}.`)];
  if (at.choices) return [...past, el('div', { className: 'choices' }, ...at.choices.map(({ part, text }, i) =>
    el('button', { type: 'button', onclick: () => { alike.path.push(i); renderSimilar(); } }, el('b', { textContent: PART_NAMES[part] }), text)))];
  const found = at.species.map(name => name === a.name ? a.this : a.others.find(o => o.name === name) ?? { name, checked: true });
  const same = at.species.includes(a.name);
  return [...past, el('p', { className: 'verdict', textContent: found.length > 1 ? 'One of these, which the questions cannot tell apart:' : same ? 'It fits:' : `It is more likely:` }),
    el('ul', { className: 'versus' }, ...found.map(o => el('li', {}, el('h3', {}, leafIcon(o.name), el('span', {}, el('em', { textContent: o.name }), o.common_name ? ` ${o.common_name}` : '')), describeTree(o), unchecked(o) ?? ''))),
    el('button', { type: 'button', className: 'link', textContent: 'Start again', onclick: () => { alike.path = []; renderSimilar(); } })];
}

const sourcesOf = a => [el('details', { className: 'sources' }, el('summary', { textContent: 'Sources' }), el('ul', {}, ...a.sources.map(s => el('li', {}, el('a', { href: s.url, target: '_blank', rel: 'noopener', textContent: s.name }))))),
  el('p', { className: 'note', textContent: 'A help to recognise trees, written with the aid of AI: it can be wrong. Never use it to decide whether something can be eaten.' })];

$('similar-compare').onclick = () => { alike.steps = false; renderSimilar(); };
$('similar-steps').onclick = () => { alike.steps = true; renderSimilar(); };
$('similar-planted').onchange = () => { alike.path = []; renderSimilar(); };
$('similar').onclick = e => { if (e.target === $('similar')) $('similar').close(); };   // the dark part around it

// ---- simple view ---------------------------------------------------------

// Only names over the whole screen: the genera or species around, the most widespread first. There is no map to say where, so it goes by distance.
const NAMES = 40, simple = { kind: recall('simple-kind') === 'species' ? 'species' : 'genera', genus: null };   // `genus`: only its species

function showSimple(on) {
  $('simple').hidden = !on;
  for (const part of [$('map'), $('panel'), document.querySelector('header')]) part.inert = on;
  $(on ? 'simple-content' : 'content').append($('credits'));
  $(on ? 'simple' : 'panel').append($('credits-line'));
}

function openSimple({ genus = null } = {}) {
  showSimple(true);
  remember('simple', true);
  simple.genus = genus;
  history.replaceState({ simple: true, genus }, '', location.pathname);   // no genus in the address, or a reload would ask for its map
  card?.remove();
  if (state.around) { renderSimple(); showCredits(state.around); } else locate();
}

// Trees around the device or, if that fails, around the middle of the map.
let aroundRequest = 0;
async function locate() {
  const mine = ++aroundRequest;
  $('simple-where').textContent = 'Finding you…';
  message(null);
  busy(true);
  let here, failed;
  try { here = await whereAmI(); } catch (e) { failed = e; }
  if (mine !== aroundRequest) return;
  $('simple-where').textContent = 'Looking for trees…';
  try {
    const [lon, lat] = here ?? map.getCenter().wrap().toArray();
    const found = await api(`trees?${new URLSearchParams({ lat: lat.toFixed(4), lon: lon.toFixed(4), lang })}`);
    if (mine !== aroundRequest) return;
    state.around = Object.assign(found, { whose: here ? 'you' : 'the middle of the map' });
    if (failed) message(`${failed.message} Showing the middle of the map. `, failed.link);
    await leavesReady;
    renderSimple();
    if (!$('simple').hidden) showCredits(found);
  } catch (e) {
    if (mine === aroundRequest) { state.around = null; renderSimple(); message(e.message); }
  } finally {
    if (mine === aroundRequest) busy(false);
  }
}

// The map around the same point.
function frameAround() {
  const { lon, lat, radius_km: km } = state.around, dy = km / 111.2, dx = dy / Math.cos(lat * Math.PI / 180);
  state.goal = null;
  map.fitBounds([lon - dx, lat - dy, lon + dx, lat + dy], { duration: 0 });
}

// The map, with a step back to the names for the browser's back button.
function leaveSimple() {
  showSimple(false);
  history.pushState(null, '');
  map.resize();
  map.setPadding(framing());
  if (state.around) frameAround();
  const shown = state.genus ? state.data : state.view;
  if (shown) showCredits(shown);
  message(null);
}

function pickName(s) {
  if (s.genus) { leaveSimple(); show(s.genus, s.name); return; }
  const species = state.around.species.filter(o => o.genus === s.name);
  if (species.length === 1) { pickName(species[0]); return; }
  simple.genus = s.name;
  history.pushState({ simple: true, genus: s.name }, '');
  renderSimple();
  $('simple-content').scrollTop = 0;
}

function renderSimple() {
  if ($('simple').hidden) return;
  const d = state.around, genera = simple.kind === 'genera' && !simple.genus;
  $('simple-genera').ariaPressed = String(genera);
  $('simple-species').ariaPressed = String(!genera);
  $('simple-common').checked = $('common').checked;
  $('simple-back').hidden = !simple.genus;
  $('simple-back').replaceChildren('‹ All names · only ', el('em', { textContent: simple.genus ?? '' }), ' shown');
  $('simple-where').textContent = d ? `Within ${d.radius_km} km of ${d.whose}` : '';
  const all = !d ? [] : genera ? d.genera : d.species, rows = all.filter(s => !simple.genus || s.genus === simple.genus), shown = rows.slice(0, NAMES);
  $('simple-cloud').replaceChildren(...shown.map(s => {
    const plain = commonName(s, all);
    const tag = el('button', { type: 'button', className: s.status, title: [s.name, s.common_name].filter(Boolean).join(', ') }, leafIcon(s.name), plain ?? el('em', { textContent: s.name }));
    tag.style.fontSize = `${(14 + 28 * Math.sqrt(s.likely / shown[0].likely)).toFixed(1)}px`;
    tag.onclick = () => pickName(s);
    return el('li', {}, tag);
  }));
  $('simple-note').replaceChildren(...(shown.length ? [
    d.wood ? `The forest map of ${d.wood.region} has a wood right here: ${d.wood.type}. ` : '',
    'The larger a name, the more widespread it is around here, as far as records and forest maps tell. ',
    el('b', { className: 'native', textContent: 'Native' }), ', ', el('b', { className: 'introduced', textContent: 'introduced' }), ` or not listed in ${d.area.name}. `,
    rows.length > shown.length ? `${fmt.format(rows.length - shown.length)} rarer ones are on the map.` : '',
  ] : d ? ['Nothing on record. That does not prove there are no trees: choose another place on the map.'] : []));
}

for (const kind of ['genera', 'species']) {
  $(`simple-${kind}`).onclick = () => {
    Object.assign(simple, { kind, genus: null });
    remember('simple-kind', kind);
    history.replaceState({ simple: true }, '');
    renderSimple();
  };
}
$('simple-back').onclick = () => history.back();
$('simple-common').onchange = () => { $('common').checked = $('simple-common').checked; $('common').onchange(); };
$('simple-locate').onclick = () => { simple.genus = null; locate(); };
$('simple-map').onclick = () => { remember('simple', false); leaveSimple(); show(null); };
$('simple-open').onclick = () => { history.pushState({ simple: true }, ''); openSimple(); };
window.onpopstate = e => {
  if (e.state?.simple) openSimple({ genus: e.state.genus });
  else if (!$('simple').hidden) { showSimple(false); refresh({ again: true }); }
};

// ---- controls ------------------------------------------------------------

const input = $('genus'), list = $('suggestions');
let active = -1;

function suggest() {
  const q = input.value.trim().toLowerCase();
  const own = g => (lang === 'it' ? g.name_it : g.name_en) ?? '';
  const starts = g => [g.genus, g.name_it, g.name_en].filter(Boolean).some(name => ` ${name.toLowerCase()}`.includes(` ${q}`));
  const hits = state.genera.filter(starts);
  active = -1;
  list.replaceChildren(...hits.slice(0, 60).map(g => {
    const li = el('li', { role: 'option' }, leafIcon(g.genus), el('em', { textContent: g.genus }), el('small', { textContent: own(g) }), el('small', { textContent: `${g.tree_species} species` }));
    li.dataset.genus = g.genus;
    return li;
  }));
  open(hits.length > 0);
}
function open(on) {
  list.hidden = $('backdrop').hidden = !on;
  $('genus-close').hidden = !on && !state.genus;
  input.ariaExpanded = String(on);
}
function dismiss() { open(false); input.value = state.genus ?? ''; input.blur(); }
function choose(genus) {
  open(false);
  input.blur();
  show(genus);
}

input.onfocus = () => { input.select(); const typed = input.value; input.value = ''; suggest(); input.value = typed; input.select(); };
input.oninput = suggest;
input.onblur = () => setTimeout(() => { open(false); input.value = state.genus ?? ''; }, 150);
// Keep the focus, so that blur does not close the list before the tap is complete.
list.onpointerdown = $('backdrop').onpointerdown = $('genus-close').onpointerdown = e => e.preventDefault();
// The backdrop catches taps outside the list: the map would neither close it nor ignore them.
$('backdrop').onclick = dismiss;
// Empties the box, ready for another name; when the list is closed, or the box is empty already, brings all trees back.
$('genus-close').onclick = () => { if (list.hidden || !input.value) { dismiss(); if (state.genus) show(null); return; } input.value = ''; input.focus(); suggest(); };
input.onclick = () => { if (list.hidden) input.onfocus(); };   // still focused after a phone's keyboard was put away
list.onclick = e => { const li = e.target.closest('li'); if (li) choose(li.dataset.genus); };
input.onkeydown = e => {
  const items = [...list.children];
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!items.length) return;
    active = (active + (e.key === 'ArrowDown' ? 1 : -1) + items.length) % items.length;
    items.forEach((li, i) => { li.ariaSelected = String(i === active); });
    items[active].scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'Enter') {
    const pick = items[active]?.dataset.genus ?? items[0]?.dataset.genus ?? input.value.trim();
    if (!input.value.trim() && active < 0) { dismiss(); if (state.genus) show(null); } else if (pick) choose(pick);
  } else if (e.key === 'Escape') input.blur();
};

async function loadGenera() {
  try { state.genera = await api(`genera?area=${state.area}`); } catch { state.genera = []; }
}
// Goes there. What is shown stays.
$('area').onchange = () => {
  const area = state.areas.find(a => a.code === $('area').value);
  state.goal = state.area = area.code;
  loadGenera();
  map.fitBounds(area.bbox, { duration: 600 });
};
$('show-records').onchange = $('show-inventory').onchange = async () => { await mapReady; syncMap(); };

// Tapping the top of the panel hides or shows it; on a phone, dragging it changes the height, and dragging it right down hides it.
let drag = null;
$('handle').onclick = () => {
  if (drag?.moved) { drag = null; return; }   // the click that ends a drag
  setPanel({ open: $('panel').classList.contains('closed') });
  map.easeTo({ padding: framing(), duration: 200 });
};
$('handle').onpointerdown = e => {
  drag = null;
  if (wide.matches || !e.isPrimary) return;
  drag = { y: e.clientY, height: panelHeight(), moved: false };
  $('handle').setPointerCapture(e.pointerId);
};
$('handle').onpointermove = e => {
  if (!drag || !$('handle').hasPointerCapture(e.pointerId)) return;
  if (!drag.moved && Math.abs(e.clientY - drag.y) < 8) return;
  drag.moved = true;
  drag.now = Math.max(40, Math.min(innerHeight * 0.85, drag.height + drag.y - e.clientY));
  document.documentElement.style.setProperty('--panel-h', `${drag.now}px`);
};
$('handle').onpointerup = $('handle').onpointercancel = () => {
  if (!drag?.moved) return;
  if (drag.now < 110) setPanel({ open: false });   // comes back as high as it was
  else {
    sheet.share = drag.now / innerHeight;
    remember('panel-share', sheet.share);
    setPanel({ compact: false });
  }
  map.easeTo({ padding: framing(), duration: 200 });
};
$('restore').onclick = () => { setPanel(); map.easeTo({ padding: framing(), duration: 200 }); $('handle').focus({ preventScroll: true }); };
// The button that brings the panel back says what the map shows.
new MutationObserver(() => {
  $('restore').textContent = state.solo ? state.solo : $('summary').textContent;
}).observe($('summary'), { childList: true, characterData: true, subtree: true });

wide.onchange = window.onresize = () => { showHeight(); map.setPadding(framing()); if (leafRange && measureLeaves()) syncMap(); };
$('credits-line').onclick = () => $('credits').scrollIntoView({ behavior: 'smooth' });
$('about-open').onclick = () => { $('about').showModal(); listDatasets(); };

async function listDatasets() {
  const box = $('datasets'), url = state.genus && state.data?.sources;
  box.replaceChildren();
  if (!url) return;
  try {
    const { datasets } = await api(url.replace('/api/v1/', ''));
    box.replaceChildren(
      el('summary', { textContent: `${fmt.format(datasets.length)} datasets behind ${state.data.genus} in ${state.data.area.name}` }),
      el('ol', {}, ...datasets.map(d => el('li', {},
        d.doi ? el('a', { href: `https://doi.org/${d.doi}`, target: '_blank', rel: 'noopener', textContent: d.title }) : d.title,
        ` (${fmt.format(d.records)}${d.forest_inventory ? ', forest inventory' : ''})`))));
  } catch (e) { box.replaceChildren(el('summary', { textContent: `Could not load the dataset list: ${e.message}` })); }
}

// The simple view comes back if it was the last one used, unless a link asks for a genus.
const startSimple = params.has('simple') || (recall('simple') === true && (last || !params.get('genus')) && !params.has('here'));
if (startSimple) { history.replaceState({ simple: true }, ''); showSimple(true); $('simple-where').textContent = 'Finding you…'; }
try {
  state.areas = await api('areas');
  const [world, europe, ...countries] = state.areas;
  countries.sort((a, b) => a.name.localeCompare(b.name));
  $('area').replaceChildren(...[world, europe, ...countries].map(a => el('option', { value: a.code, textContent: a.name })));
  const start = !last && (state.areas.find(a => a.code === (params.get('area') ?? 'IT').toUpperCase()) ?? state.areas.find(a => a.code === 'IT'));
  if (start) { state.goal = start.code; map.fitBounds(start.bbox, { duration: 0 }); if (map.getZoom() < leavesFrom()) map.setZoom(leavesFrom() + 0.05); }   // on a phone a whole country is too far out for leaves
  $('area').value = state.area = start?.code ?? state.area;
  if (startSimple) openSimple();
  await show(state.genus, state.solo);
  if (params.has('here')) findMe();
} catch (e) {
  $('summary').textContent = 'Treemaps';
  message(`Cannot reach the server: ${e.message}`);
}
