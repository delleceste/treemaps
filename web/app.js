import * as maplibregl from './vendor/maplibre-gl.mjs';

const $ = id => document.getElementById(id);
const dark = matchMedia('(prefers-color-scheme: dark)').matches;
const wide = matchMedia('(min-width: 800px)');
// Fixed, colour-blind-checked order. Species beyond these are grey, never a reused hue.
const HUES = dark
  ? ['#338ced', '#e76624', '#00a888', '#d28e05', '#e24d8b', '#0aac23', '#9887ef', '#eb6263']
  : ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647'];
const GREY = dark ? '#9c9c9c' : '#777777';
const HALO = dark ? '#191919' : '#ffffff';
const EUROPE = [-32, 27, 50, 72];
const LANGS = ['it', 'en', 'de', 'fr', 'es'];
const lang = LANGS.find(l => navigator.language.toLowerCase().startsWith(l)) ?? 'en';
const fmt = new Intl.NumberFormat(navigator.language);

const params = new URLSearchParams(location.search);
const state = {
  genus: params.get('genus') || 'Quercus',
  area: (params.get('area') || 'IT').toUpperCase(),
  areas: [], genera: [], data: null,
  hue: new Map(),      // species name -> index in HUES; kept while the species stays listed
  chosen: new Map(),   // species name -> on/off, when the user decided
  solo: null,
  mode: 'genus',       // or 'place': every tree around a point
  place: null,         // the last answer about a point
  pinned: false,       // the genus map was opened from that point, and still shows it
};
let request = 0;
const savedShare = recall('panel-share');
// On a phone the panel is a sheet: `share` of the screen's height, or `compact` while the map matters more.
const sheet = { share: savedShare > 0 && savedShare < 1 ? savedShare : 0.46, compact: false };

const map = new maplibregl.Map({
  container: 'map',
  style: `https://tiles.openfreemap.org/styles/${dark ? 'dark' : 'positron'}`,
  bounds: [6.6, 36.6, 18.6, 47.1],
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
map.addControl(new maplibregl.ScaleControl(), 'bottom-left');
showHeight();
map.setPadding(framing());   // keeps the centre of the map clear of the panel
const mapReady = new Promise(done => map.once('load', done));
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

function message(text) {
  $('message').textContent = text ?? '';
  $('message').hidden = !text;
}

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

// A picture for small, middling and large leaves, as one that is scaled down a lot looks ragged.
const leafImage = ['step', ['get', 'size'], 28, 29, 44, 45, 68];
const STATUS_COLOURS = dark ? { native: '#7fd095', introduced: '#f0ae70' } : { native: '#17703a', introduced: '#a04a00' };

// Leaves for one genus in the colours of its species, or for every tree around in those of the tag cloud. The server gives each a
// size and a place where it touches no other (treemaps/scatter.py), so all are drawn, and place names give way to them.
function syncLeaves(shown) {
  const place = state.mode === 'place';
  const layer = leaves && (place ? state.place : state.data)?.layers?.leaves, wanted = layer && (place || (shown.length > 0 && $('show-records').checked));
  const url = layer && location.origin + layer.tiles;
  if (map.getSource('leaves') && (!wanted || sourceUrls.leaves !== url)) { map.removeLayer('leaves'); map.removeLayer('leaf-names'); map.removeSource('leaves'); }
  if (!wanted) return;
  if (!map.getSource('leaves')) {
    map.addSource('leaves', { type: 'vector', tiles: [url], minzoom: layer.minzoom, maxzoom: 14 });
    map.addLayer({
      id: 'leaves', source: 'leaves', 'source-layer': layer.source_layer, type: 'symbol', minzoom: layer.minzoom,
      layout: {
        'icon-size': ['/', ['get', 'size'], leafImage], 'icon-padding': 0, 'icon-allow-overlap': true,
      },
    });
    // The names have a layer of their own, below: the map places it after all the leaves, so no name runs across a leaf.
    map.addLayer({
      id: 'leaf-names', source: 'leaves', 'source-layer': layer.source_layer, type: 'symbol', minzoom: 13,
      layout: {
        'symbol-sort-key': ['-', 0, ['get', 'size']],
        'text-font': ['Noto Sans Italic'], 'text-size': 12, 'text-anchor': 'left', 'text-offset': ['interpolate', ['linear'], ['get', 'size'], 20, ['literal', [1.2, 0]], 64, ['literal', [3.1, 0]]], 'text-max-width': 7, 'text-justify': 'left',
      },
      paint: { 'text-halo-color': HALO, 'text-halo-width': 1.5 },
    });
    sourceUrls.leaves = url;
  }
  const colours = place ? ['match', ['get', 'status'], ...Object.entries(STATUS_COLOURS).flat(), GREY]
    : ['match', ['get', 'species'], ...shown.flatMap(s => [s.name, colour(s.name)]), GREY];
  const filter = !place ? ['in', ['get', 'species'], ['literal', shown.map(s => s.name)]] : $('native-only').checked ? ['==', ['get', 'status'], 'native'] : null;
  for (const id of ['leaf-names', 'leaves']) { map.setFilter(id, filter); map.moveLayer(id); }
  map.setLayoutProperty('leaves', 'icon-image', ['concat', 'leaf|', ['get', 'leaf'], '|', colours, '|', ['to-string', leafImage]]);
  const known = place && $('common').checked ? state.place.species.filter(s => s.common_name).flatMap(s => [s.name, s.common_name]) : [];
  const name = known.length ? ['match', ['get', 'species'], ...known, ['get', 'species']] : ['get', 'species'];
  map.setLayoutProperty('leaf-names', 'text-field', name);
  map.setPaintProperty('leaf-names', 'text-color', colours);
}

// ---- data ----------------------------------------------------------------

async function load({ frame = false, solo = null } = {}) {
  const mine = ++request;
  const query = new URLSearchParams({ area: state.area, lang });
  const inView = $('in-view').checked;
  if (inView) query.set('bbox', visibleBox());
  if (solo) query.set('include', solo);   // it may be a rare one
  history.replaceState(null, '', '?' + new URLSearchParams({ genus: state.genus, area: state.area }));
  $('panel').classList.add('busy');
  if (frame) $('summary').textContent = `Loading ${state.genus}…`;
  try {
    const data = await api(`genera/${encodeURIComponent(state.genus)}/species?${query}`);
    if (mine !== request) return;
    if (data.genus !== state.data?.genus) { state.hue.clear(); state.chosen.clear(); state.solo = null; }
    state.data = data;
    state.genus = data.genus;
    if (solo) state.solo = solo;
    if (!data.species.some(s => s.name === state.solo)) state.solo = null;
    assignHues(data.species, inView);
    if (state.solo && !state.hue.has(state.solo)) {   // the only species on the map should not be grey
      const [last, hue] = [...state.hue].at(-1);
      state.hue.delete(last);
      state.hue.set(state.solo, hue);
    }
    message(data.species.length ? null : `No ${data.genus} recorded here.`);
    renderList();
    if (frame) map.fitBounds(data.area.bbox, { duration: 600 });
    await mapReady;
    if (mine === request) syncMap();
    await leavesReady;
    if (mine === request) { renderList(); syncMap(); }
  } catch (e) {
    if (mine !== request) return;
    message(e.message);
    if (frame) {
      state.data = null;
      $('summary').textContent = state.genus;
      $('species').replaceChildren();
      $('others').textContent = '';
      await mapReady;
      syncMap();
    }
  } finally {
    if (mine === request) $('panel').classList.remove('busy');
  }
}

// The most recorded species get the hues, and those that already have one keep it.
// While panning nothing is released, so a species has its colour when it comes back into view.
function assignHues(species, keep) {
  const names = new Set(species.slice(0, HUES.length).map(s => s.name));
  if (!keep) for (const name of state.hue.keys()) if (!names.has(name)) state.hue.delete(name);
  const free = HUES.map((_, i) => i).filter(i => ![...state.hue.values()].includes(i));
  for (const s of species) if (free.length && !state.hue.has(s.name)) state.hue.set(s.name, free.shift());
}

const colour = name => HUES[state.hue.get(name)] ?? GREY;
const visible = name => state.solo ? state.solo === name : state.chosen.get(name) ?? state.hue.has(name);

// ---- list ----------------------------------------------------------------

function statusText(s) {
  const where = state.data.area.name;
  const text = {
    native: null,
    introduced: 'introduced',
    unlisted: `⚠ not listed for ${where}`,
    unknown: '⚠ name not in the checklist',
  }[s.status];
  const synonym = s.accepted_name && s.accepted_name !== s.name ? `= ${s.accepted_name}` : null;
  return [s.common_name, synonym, text].filter(Boolean).join(' · ');
}

function renderList() {
  const d = state.data;
  if (state.mode !== 'genus') return;
  const scope = $('in-view').checked ? 'this view' : d.area.name;
  $('summary').replaceChildren(el('b', {}, el('em', { textContent: d.genus })), d.source === 'own'
    ? ` in ${scope} · ${fmt.format(d.squares)} squares of 1 km, ${fmt.format(d.surveyed)} surveyed`
    : ` in ${scope} · ${fmt.format(d.records)} observations · ${fmt.format(d.inventory)} plots`);
  $('species').replaceChildren(...d.species.map(s => {
    const box = el('input', { type: 'checkbox', checked: visible(s.name), ariaLabel: `Show ${s.name}` });
    box.onchange = () => {
      if (state.solo) {   // leaving solo: keep what is on screen, plus this change
        for (const o of d.species) state.chosen.set(o.name, o.name === state.solo);
        state.solo = null;
      }
      state.chosen.set(s.name, box.checked);
      renderList(); syncMap();
    };
    const pick = el('button', { type: 'button', className: 'pick', title: 'Show only this species', ariaPressed: String(state.solo === s.name) },
      el('em', { textContent: s.name }), el('small', { textContent: statusText(s) }));
    pick.prepend(leafIcon(s.name));
    pick.onclick = () => { state.solo = state.solo === s.name ? null : s.name; renderList(); syncMap(); };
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
  $('sources').replaceChildren(...d.attribution.map(a =>
    el('li', {}, el('a', { href: a.url, target: '_blank', rel: 'noopener', textContent: a.name }), `: ${a.what}`)));
}

// ---- map -----------------------------------------------------------------

// `scale` is a number or an expression.
const radius = scale => ['interpolate', ['linear'], ['zoom'], ...[[3, 1.1], [6, 2], [10, 5], [14, 8]].flatMap(([z, r]) => [z, ['*', r, scale]])];
// GBIF sends one dot per cell, so a dot grows with the number of records in it: 1 -> 1x, 100 -> 2x, 10,000 -> 3x.
const perCell = ['+', 1, ['*', 0.5, ['log10', ['max', 1, ['get', 'total']]]]];

const sourceUrls = {};

function syncMap() {
  const d = state.mode === 'genus' ? state.data : null;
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
      map.addSource(id, { type: 'vector', tiles: [d.layers.records.tiles.replace('{key}', key)], bounds: EUROPE, maxzoom: 14 });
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
  if (state.mode === 'place') { const { lng, lat } = e.lngLat.wrap(); remember('last-tap', [lng, lat]); lookAround(lng, lat); return; }
  if (!state.data) return;
  const { lng, lat } = e.lngLat.wrap();
  const kmPerPixel = 156.543 * Math.cos(lat * Math.PI / 180) / 2 ** (map.getZoom() + 1);
  const km = Math.max(1, Math.min(50, Math.round(kmPerPixel * 24)));
  const box = el('div', { textContent: 'Looking…' });
  const popup = new maplibregl.Popup({ maxWidth: '280px', padding: framing() }).setLngLat(e.lngLat).setDOMContent(box).addTo(map);
  try {
    const d = await api('near?' + new URLSearchParams({ genus: state.genus, lat: lat.toFixed(3), lon: lng.toFixed(3), radius_km: km, area: state.area, lang }));
    box.replaceChildren(el('b', {}, el('em', { textContent: d.genus }), ` within ${d.radius_km} km`),
      d.species.length
        ? el('ul', {}, ...d.species.slice(0, 8).map(s => el('li', {}, el('em', { textContent: s.name }),
            d.source === 'own'
              ? `: ${fmt.format(s.squares)} square${s.squares === 1 ? '' : 's'}${s.surveyed ? `, ${fmt.format(s.surveyed)} surveyed` : ''}`
              : `: ${fmt.format(s.records)}${s.inventory ? ` + ${fmt.format(s.inventory)} plots` : ''}`)))
        : el('p', { textContent: 'No records. That does not prove it is absent.' }));
  } catch (err) {
    box.textContent = err.message;
  }
  popup.setLngLat(e.lngLat);   // re-anchor now that the size is known
});

let settle;
map.on('moveend', () => {
  if (!$('in-view').checked || state.mode !== 'genus') return;
  clearTimeout(settle);
  settle = setTimeout(load, 500);
});

// ---- trees here ----------------------------------------------------------

const CLOUD = 60;   // more names than this are only in the list
const marker = new maplibregl.Marker({ color: dark ? '#84b9f3' : '#1b64be' });
let placeRequest = 0, point = null;   // point: [lon, lat] last asked about

function setMode(mode) {
  if (mode === state.mode) return;
  state.mode = mode;
  for (const m of ['genus', 'place']) {
    $(`mode-${m}`).ariaPressed = String(m === mode);
    $(`by-${m}`).hidden = m !== mode;
  }
  if (mode === 'place' && sheet.compact) { setPanel({ compact: false }); map.easeTo({ padding: framing(), duration: 200 }); }
  message(null);
  document.querySelectorAll('.maplibregl-popup-close-button').forEach(b => b.click());
  mapReady.then(() => { syncMap(); drawPlace(); });
}

function unpin() { state.pinned = false; setPanel({ compact: false }); map.setPadding(framing()); mapReady.then(drawPlace); }

function circle([lon, lat], km) {
  const ring = Array.from({ length: 65 }, (_, i) => {
    const a = i / 32 * Math.PI, dy = km / 111.2;
    return [lon + dy * Math.cos(a) / Math.cos(lat * Math.PI / 180), lat + dy * Math.sin(a)];
  });
  return { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [ring] } };
}

function drawPlace() {
  const on = point && (state.mode === 'place' || state.pinned);
  if (on) marker.setLngLat(point).addTo(map); else marker.remove();
  const data = { type: 'FeatureCollection', features: on && state.place ? [circle([state.place.lon, state.place.lat], state.place.radius_km)] : [] };
  if (map.getSource('place')) { map.getSource('place').setData(data); return; }
  map.addSource('place', { type: 'geojson', data });
  const color = dark ? '#84b9f3' : '#1b64be';
  map.addLayer({ id: 'place-fill', source: 'place', type: 'fill', paint: { 'fill-color': color, 'fill-opacity': 0.08 } });
  map.addLayer({ id: 'place-line', source: 'place', type: 'line', paint: { 'line-color': color, 'line-width': 2 } });
}

async function lookAround(lon, lat, { frame = false } = {}) {
  const mine = ++placeRequest;
  point = [lon, lat];
  $('panel').classList.add('busy');
  $('summary').textContent = 'Looking for trees…';
  message(null);
  try {
    const query = new URLSearchParams({ lat: lat.toFixed(4), lon: lon.toFixed(4), lang });
    if ($('radius').value) query.set('radius_km', $('radius').value);
    const place = await api(`trees?${query}`);
    if (mine !== placeRequest) return;
    state.place = place;
  } catch (e) {
    if (mine !== placeRequest) return;
    state.place = null;
    message(e.message);
  } finally {
    if (mine === placeRequest) $('panel').classList.remove('busy');
  }
  if (state.mode !== 'place') return;
  await leavesReady;
  renderPlace();
  await mapReady;
  drawPlace();
  syncMap();
  if (frame && state.place) framePlace();
}

function framePlace() {
  const [ring] = circle(point, state.place.radius_km).geometry.coordinates, lons = ring.map(p => p[0]), lats = ring.map(p => p[1]);
  map.fitBounds([Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)], { duration: 600 });
}

const foundIn = (s, d) => `found in ${fmt.format(s.squares)} of ${fmt.format(d.squares)} squares${s.surveyed ? `, ${fmt.format(s.surveyed)} surveyed` : ''}`;

// The mapped wood that the pin is in, if any.
function renderWood(wood) {
  $('wood').hidden = !wood;
  if (wood) $('wood').replaceChildren(`The pin is in a wood on the forest map of ${wood.region}: `, el('b', { textContent: wood.type }),
    ...(wood.species.length ? ['. Main trees: ', el('em', { textContent: wood.species.join(', ') })] : []));
}

function renderPlace() {
  const d = state.place, asList = $('as-list').checked;
  $('cloud').hidden = $('common-label').hidden = asList;   // the list always has both names
  $('place-list').hidden = !asList;
  renderWood(d?.wood);
  if (!d) {
    $('summary').textContent = 'Trees here';
    for (const id of ['cloud', 'place-list', 'place-help', 'place-note']) $(id).replaceChildren();
    return;
  }
  const listed = d.species.filter(s => !$('native-only').checked || s.status === 'native');
  $('summary').replaceChildren(el('b', { textContent: `${fmt.format(listed.length)} tree species` }), ` recorded within ${d.radius_km} km`);
  $('place-help').replaceChildren(...(listed.length ? [
    asList ? '' : 'Larger: found in more of the 1 km squares around. ',
    el('b', { className: 'native', textContent: 'Native' }), ', ', el('b', { className: 'introduced', textContent: 'introduced' }),
    ` or not listed in ${d.area.name}. Tap a name for its map, or the map to look elsewhere. On the map, a larger leaf means more of the squares around it have the species; zoom in for more.`,
  ] : ['Nothing on record. That does not prove there are no trees: tap the map to look elsewhere, or choose a larger distance.']));

  const top = Math.max(...listed.map(s => s.share));
  const byName = new Intl.Collator(lang).compare;
  // Latin names, unless common ones are asked for. Two species can share a common name: the one found more often gets it.
  const plain = s => $('common').checked && s.common_name && d.species.find(o => o.common_name === s.common_name) === s ? s.common_name : null;
  const label = s => plain(s) ?? s.name;
  $('cloud').replaceChildren(...listed.slice(0, CLOUD).sort((a, b) => byName(label(a), label(b))).map(s => {
    const tag = el('button', { type: 'button', className: s.status, title: `${[s.name, s.common_name].filter(Boolean).join(', ')}: ${foundIn(s, d)}` },
      leafIcon(s.name), plain(s) ?? el('em', { textContent: s.name }));
    tag.style.fontSize = `${(13 + 21 * s.share / top).toFixed(1)}px`;
    tag.onclick = () => showSpecies(s);
    return el('li', {}, tag);
  }));
  $('place-list').replaceChildren(...listed.map(s => {
    const status = { native: 'native', introduced: 'introduced', unlisted: `not listed for ${d.area.name}`, unknown: 'name not in the checklist' }[s.status];
    const pick = el('button', { type: 'button', className: 'pick', title: 'Show its map' },
      el('em', { textContent: s.name }), el('small', { textContent: [s.common_name, status].filter(Boolean).join(' · ') }));
    pick.prepend(leafIcon(s.name));
    pick.className += ` ${s.status}`;
    pick.onclick = () => showSpecies(s);
    return el('li', {}, pick, el('span', { className: 'counts' }, el('b', { textContent: `${fmt.format(s.squares)} of ${fmt.format(d.squares)}` }),
      s.surveyed ? `${fmt.format(s.surveyed)} surveyed` : null));
  }));
  const notes = [];
  if (!asList && listed.length > CLOUD) notes.push(`${fmt.format(listed.length - CLOUD)} rarer species are only in the list.`);
  if (d.checklist_note) notes.push(`Native status is for ${d.checklist_note} as a whole.`);
  $('place-note').textContent = notes.join(' ');
  $('sources').replaceChildren(...d.attribution.map(a =>
    el('li', {}, el('a', { href: a.url, target: '_blank', rel: 'noopener', textContent: a.name }), `: ${a.what}`)));
}

// The map of one species, still around the point, so that what the list counted can be seen.
async function showSpecies(s) {
  const d = state.place;
  state.genus = s.genus;
  state.area = s.countries.every(c => c === d.area.code) ? d.area.code : 'EUROPE';   // near a border, show both sides
  state.pinned = true;
  $('area').value = state.area;
  $('in-view').checked = false;
  input.value = s.genus;
  $('content').scrollTop = 0;
  setMode('genus');
  $('show-records').checked = $('show-inventory').checked = true;
  loadGenera();
  if (!wide.matches) setPanel({ compact: true });
  map.setPadding(framing());
  mapReady.then(framePlace);
  await load({ solo: s.name });
  if (state.mode === 'genus' && state.solo === s.name && state.pinned) {
    message(`${s.name}: ${foundIn(s, d)} within ${d.radius_km} km of the pin. Each mark is the middle of a 1 km square, not a tree.`);
  }
}

// [lon, lat] of the device. Fails with an error that says what the user can do about it.
function whereAmI() {
  return new Promise((found, fail) => {
    if (!window.isSecureContext) return fail(Error('Browsers give your location only to HTTPS pages, and this page is not one.'));
    if (!navigator.geolocation) return fail(Error('This browser cannot tell your location.'));
    navigator.geolocation.getCurrentPosition(
      p => found([p.coords.longitude, p.coords.latitude]),
      e => fail(Error(e.code === 1 ? 'Your location is blocked: allow it for this page in the settings of the browser or phone.' : 'Your location could not be found just now.')),
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 });
  });
}

// Trees around the device or, if that fails, around the point tapped last, or else the middle of the map.
// `asked`: the user wants the device's location, so say why there is none.
async function locate(asked = true) {
  $('summary').textContent = 'Finding you…';
  let here, why;
  try { here = await whereAmI(); } catch (e) { why = e.message; }
  if (state.mode !== 'place') return;
  const last = recall('last-tap');
  await lookAround(...(here ?? last ?? map.getCenter().wrap().toArray()), { frame: true });
  if (!why || !state.place || state.mode !== 'place') return;   // without an answer, lookAround has said what went wrong
  if (last) message(`${asked ? `${why} ` : ''}Showing the place you tapped last.`);
  else message(`${why} Showing the middle of the map: tap it to choose a place.`);
}

// The button on the map. MapLibre's own one goes dead, without a word, once the location is refused.
const me = new maplibregl.Marker({ element: el('div', { className: 'me' }) });
async function findMe() {
  $('find-me').classList.add('busy');
  try {
    if (state.mode === 'place') await locate();
    else {
      const here = await whereAmI();
      me.setLngLat(here).addTo(map);
      map.easeTo({ center: here, zoom: Math.max(map.getZoom(), 11) });
      message(null);
    }
  } catch (e) {
    message(`${e.message} You can move the map by hand.`);
  } finally {
    $('find-me').classList.remove('busy');
  }
  if ($('message').hidden) return;
  if ($('panel').classList.contains('closed')) { setPanel(); map.easeTo({ padding: framing(), duration: 200 }); }
  $('content').scrollTop = 0;
}

$('mode-genus').onclick = () => { setMode('genus'); if (state.data) renderList(); else load({ frame: true }); };
$('mode-place').onclick = () => { setMode('place'); if (state.place) renderPlace(); else locate(false); };
$('locate').onclick = () => locate();
$('radius').onchange = () => { if (point) lookAround(...point, { frame: true }); };
$('native-only').onchange = () => { renderPlace(); mapReady.then(syncMap); };
$('as-list').onchange = renderPlace;
$('common').checked = Boolean(recall('common-names'));
$('common').onchange = () => { remember('common-names', $('common').checked); renderPlace(); mapReady.then(syncMap); };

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
  list.hidden = $('backdrop').hidden = $('genus-close').hidden = !on;
  input.ariaExpanded = String(on);
}
function dismiss() { open(false); input.value = state.genus; input.blur(); }
function choose(genus) {
  open(false);
  input.value = genus;
  input.blur();
  state.genus = genus;
  unpin();
  setMode('genus');
  load({ frame: true });
}

input.onfocus = () => { input.select(); const typed = input.value; input.value = ''; suggest(); input.value = typed; input.select(); };
input.oninput = suggest;
input.onblur = () => setTimeout(() => { open(false); input.value = state.genus; }, 150);
// Keep the focus, so that blur does not close the list before the tap is complete.
list.onpointerdown = $('backdrop').onpointerdown = $('genus-close').onpointerdown = e => e.preventDefault();
// The backdrop catches taps outside the list: the map would neither close it nor ignore them.
$('backdrop').onclick = $('genus-close').onclick = dismiss;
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
    if (pick) choose(pick);
  } else if (e.key === 'Escape') input.blur();
};

async function loadGenera() {
  try { state.genera = await api(`genera?area=${state.area}`); } catch { state.genera = []; }
}
$('area').onchange = () => { state.area = $('area').value; $('in-view').checked = false; unpin(); setMode('genus'); loadGenera(); load({ frame: true }); };
$('in-view').onchange = () => load();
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
  $('restore').textContent = state.mode === 'genus' && state.solo ? state.solo : $('summary').textContent;
}).observe($('summary'), { childList: true, characterData: true, subtree: true });

wide.onchange = window.onresize = () => { showHeight(); map.setPadding(framing()); };
$('about-open').onclick = () => { $('about').showModal(); listDatasets(); };

async function listDatasets() {
  const box = $('datasets'), url = state.data?.sources;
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

input.value = state.genus;
try {
  state.areas = await api('areas');
  const [europe, ...countries] = state.areas;
  countries.sort((a, b) => a.name.localeCompare(b.name));
  $('area').replaceChildren(...[europe, ...countries].map(a => el('option', { value: a.code, textContent: a.name })));
  if (!state.areas.some(a => a.code === state.area)) state.area = 'IT';
  $('area').value = state.area;
  loadGenera();
  await load({ frame: true });
  input.value = state.genus;
} catch (e) {
  $('summary').textContent = 'Treemaps';
  message(`Cannot reach the server: ${e.message}`);
}
