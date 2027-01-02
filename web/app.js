import { bindParks } from './parks.js';
import { bindWalk } from './walk.js';
import { visualStyles } from './visual-key.js';
import { bindSheet, bindFollow } from './mobile.js';
import { bindExplore } from './explore.js?v=4';
import { bindLegend } from './legend.js?v=2';
import { bindPlaceComparison } from './compare.js';
import { bindObservations } from './observations.js';
import { downloadFieldGuide } from './offline-guide.js';
import { bindSpecies } from './species.js';
import { bindForests } from './forests.js';
import { bindPictures } from './pictures.js';
import { bindSimilar } from './similar.js';
import { api, disconnected } from './api.js';
import { bindOfflineAreas } from './offline-areas.js';
import { km as kmBetween, savedAreas } from './saved-areas.js';
import { detailOf, drawDetail, drawMark } from './leafdetail.js';
import { bindIdentification } from './identification.js';
import { italian, localizeItalian } from './italian.js';
import { placeName } from './places-it.js';
import * as maplibregl from './vendor/maplibre-gl.mjs';

const $ = id => document.getElementById(id);
const wide = matchMedia('(min-width: 800px)');

// The background maps of OpenFreeMap: [name in English and Italian, is it dark, a colour for the list]. `auto` follows the device.
const THEMES = {
  auto: [['Like the device', 'Come il dispositivo']], positron: [['Light', 'Chiaro'], false, '#f2f3f0'], bright: [['Streets', 'Strade'], false, '#fbe3a3'],
  liberty: [['Nature', 'Natura'], false, '#cfe3b4'], fiord: [['Blue', 'Blu'], true, '#45516e'], dark: [['Black', 'Nero'], true, '#0c0c0c'],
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
// The colour of the leaves where every tree is shown: by native status, or one colour, with a mark on introduced trees and grey for those not listed.
const TINTS = {
  status: ['Native and introduced', 'Autoctone e introdotte'], ink: ['One colour', 'Un colore'], soft: ['One soft colour', 'Un colore tenue'],
};
let tint = recall('leaf-tint');
if (!Object.hasOwn(TINTS, tint)) tint = 'status';
const oneColour = (name = tint) => name === 'ink' ? (dark ? '#ececec' : '#262626') : name === 'soft' ? (dark ? '#8fb3d1' : '#41688a') : null;
// How large the leaves are drawn: as large as they have room for, or smaller, to see more of the map.
const LEAF_SIZES = { large: ['Large', 'Grandi'], small: ['Small', 'Piccole'] };
let leafSize = recall('leaf-size');
if (!Object.hasOwn(LEAF_SIZES, leafSize)) leafSize = 'large';
const EUROPE = [-32, 27, 50, 72];
const LANGS = ['it', 'en', 'de', 'fr', 'es'];
const lang = LANGS.find(l => navigator.language.toLowerCase().startsWith(l)) ?? 'en';
const tr = lang === 'it' ? italian : text => text;
const t = (en, it) => lang === 'it' ? it : en;   // for sentences with numbers or names in them
if (lang === 'it') localizeItalian();
const regionNames = new Intl.DisplayNames(lang, { type: 'region' });
const fmt = new Intl.NumberFormat(navigator.language), percent = new Intl.NumberFormat(navigator.language, { style: 'percent' });

const params = new URLSearchParams(location.search);
const initialSpecies = params.get('species');
// What the map showed last time in this browser. A link to another genus or area starts afresh, as the view would not fit it.
let last = recall('view');
if (![last?.lon, last?.lat, last?.zoom].every(Number.isFinite) || Math.abs(last.lat) > 90 || (params.get('genus') || last.genus) !== last.genus
  || (params.get('area') || last.area).toUpperCase() !== last.area) last = null;
const state = {
  genus: params.get('genus') || initialSpecies?.split(' ')[0] || last?.genus || 'Quercus',
  area: (params.get('area') || last?.area || 'IT').toUpperCase(),
  areas: [], genera: [], data: null,
  hue: new Map(),      // species name -> index in HUES; kept while the species stays listed
  chosen: new Map(),   // species name -> on/off, when the user decided
  solo: null,
  mode: 'genus',       // view, genus, place or forest
  view: null,
  place: null,         // the last answer about a point
  square: null,
  pinned: false,       // the genus map was opened from that point, and still shows it
};
let request = 0;
const sheet = { compact: false };

const map = new maplibregl.Map({
  container: 'map',
  style: styleUrl(),
  ...(last ? { center: [last.lon, last.lat], zoom: last.zoom } : { bounds: [6.6, 36.6, 18.6, 47.1] }),
  attributionControl: { compact: true, customAttribution: '<a href="https://www.gbif.org">GBIF.org</a> · EU-Forest · WCVP Kew' },
  dragRotate: false, pitchWithRotate: false, touchPitch: false,
});
map.touchZoomRotate.disableRotation();
bindParks({ map, Marker: maplibregl.Marker, Popup: maplibregl.Popup, el, lang });
{
  const menu = el('details', { id: 'map-menu' });
  const trigger = el('summary', { textContent: '⋮', ariaLabel: lang === 'it' ? 'Menu della mappa' : 'Map menu' });
  const follow = el('button', { id: 'follow-me', type: 'button' });
  const countries = el('details', {},
    el('summary', { textContent: lang === 'it' ? 'Paese' : 'Country' }),
    el('div', { id: 'country-options' }));
  const themes = el('details', {},
    el('summary', { textContent: lang === 'it' ? 'Tema della mappa' : 'Map theme' }),
    el('fieldset', { id: 'themes' }));
  themes.addEventListener('toggle', () => { if (themes.open) renderThemes(); });
  const tints = el('details', {},
    el('summary', { textContent: lang === 'it' ? 'Colore delle foglie' : 'Leaf colour' }),
    el('fieldset', { id: 'tints' }));
  tints.addEventListener('toggle', () => { if (tints.open) renderTints(); });
  const sizes = el('details', {},
    el('summary', { textContent: lang === 'it' ? 'Dimensione delle foglie' : 'Leaf size' }),
    el('fieldset', { id: 'leaf-sizes' }));
  sizes.addEventListener('toggle', () => { if (sizes.open) renderLeafSizes(); });
  const offline = el('button', { type: 'button', textContent: lang === 'it' ? 'Usa senza segnale' : 'Use without signal' });
  offline.addEventListener('click', () => {
    close();
    openOfflineAreas();
  });
  const terms = el('button', { id: 'terms-open', type: 'button', textContent: lang === 'it' ? 'Termini e condizioni' : 'Terms and conditions' });
  const privacy = el('a', { href: '/privacy' + (lang === 'it' ? '#it' : ''), textContent: 'Privacy' });
  menu.append(trigger, el('div', { className: 'map-menu-panel' }, follow, offline, countries, themes, tints, sizes, terms, privacy));
  countries.addEventListener('toggle', () => {
    if (!countries.open) return;
    for (const option of $('country-options').querySelectorAll('button[data-area]')) {
      option.ariaCurrent = option.dataset.area === state.area ? 'true' : null;
    }
  });
  function close() {
    menu.open = false;
    for (const section of menu.querySelectorAll('details[open]')) section.open = false;
  }
  menu.addEventListener('toggle', () => { if (!menu.open) close(); });
  follow.addEventListener('click', () => { close(); trigger.focus(); });
  terms.addEventListener('click', () => { close(); trigger.focus(); $('credits').showModal(); });
  document.addEventListener('pointerdown', event => { if (!menu.contains(event.target)) close(); });
  menu.addEventListener('keydown', event => {
    if (event.key !== 'Escape' || !menu.open) return;
    event.stopPropagation();
    const section = event.target.closest('details[open]');
    if (section && section !== menu) {
      section.open = false;
      section.querySelector('summary').focus();
    } else {
      close();
      trigger.focus();
    }
  });
  document.querySelector('header').append(menu);
}
map.addControl({
  onAdd() {
    const button = el('button', { id: 'find-me', type: 'button', title: t('Find my location', 'Trova la mia posizione'), ariaLabel: t('Find my location', 'Trova la mia posizione'), onclick: () => findMe() });
    button.innerHTML = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="6"/><path d="M12 1v5M12 18v5M1 12h5M18 12h5"/></svg>';
    return this.box = el('div', { className: 'maplibregl-ctrl maplibregl-ctrl-group' }, button);
  },
  onRemove() { this.box.remove(); },
}, 'top-right');
map.addControl(new maplibregl.ScaleControl(), 'bottom-left');
showHeight();
map.setPadding(framing());   // keeps the centre of the map clear of the panel
// Without the background map: a plain sheet, on which our own leaves, woods and pins can still be drawn.
const plainStyle = () => ({ version: 8, sources: {}, layers: [{ id: 'background', type: 'background', paint: { 'background-color': dark ? '#1c1f1d' : '#eef0ea' } }] });
let styled = false, plain = false;
map.once('style.load', () => { styled = true; });
map.on('error', () => { if (!styled && !plain) goPlain(); });   // nothing else is asked for before the style
function goPlain() { plain = true; map.setStyle(plainStyle(), { diff: false }); }
let mapReady = new Promise(done => map.once('load', done)), changing = 0;   // `changing`: a new theme is on its way, and nothing can be drawn
mapReady.then(lightenNames);
// On a phone the open attribution box hides popups; it stays one tap away.
if (!wide.matches) mapReady.then(() => document.querySelector('.maplibregl-ctrl-attrib-button')?.click());

function panelHeight() { return Math.round(Math.max(120, Math.min(innerHeight - $('main-nav').offsetHeight - 108, sheet.compact ? 200 : innerHeight * 0.46))); }
function showHeight() { document.documentElement.style.setProperty('--panel-h', `${panelHeight()}px`); }
function setPanel({ open = true, compact = sheet.compact } = {}) {
  sheet.compact = compact;
  $('panel').classList.toggle('closed', !open);
  $('handle').ariaExpanded = String(open);
  showHeight();
}

function framing() {
  const nav = $('main-nav').offsetHeight;
  const covered = nav + ($('panel').classList.contains('closed') ? 60 : panelHeight() + 8);
  return wide.matches ? { top: 20, bottom: 40, left: 410, right: 60 } : { top: 64, bottom: covered, left: 8, right: 8 };
}

// The part of the map not covered by the header and the panel, as west,south,east,north.
function visibleBox() {
  const f = framing(), { clientWidth: w, clientHeight: h } = map.getContainer();
  const a = map.unproject([f.left, h - f.bottom]), b = map.unproject([w - f.right, f.top]);
  const clamp = (v, m) => Math.max(-m, Math.min(m, v)).toFixed(6);
  return [clamp(a.lng, 180), clamp(a.lat, 90), clamp(b.lng, 180), clamp(b.lat, 90)].join();
}

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children.filter(c => c != null));
  return node;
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
  const [kind, shape, paint, across] = id.split('|'), marked = paint?.endsWith('~'), colour = marked ? paint.slice(0, -1) : paint;
  if (kind !== 'leaf' || !leaves || map.hasImage(id)) return;
  const ratio = Math.max(1, devicePixelRatio), size = Math.round(across * ratio), edge = Math.max(1.5, size / 16);
  const canvas = Object.assign(document.createElement('canvas'), { width: size, height: size }), c = canvas.getContext('2d');
  const detail = size >= 80 && leaves.shapes[shape] && await detailOf(shape);   // large leaves have small veins and shaded fruits
  if (map.hasImage(id)) return;   // added while we waited
  if (detail) drawDetail(c, detail, colour, HALO, size, Math.min(edge, 3 * ratio));
  else {
    const path = new Path2D(leaves.shapes[shape] ?? leaves.shapes.egg), scale = (size - 2 * edge) / leaves.box;
    c.setTransform(scale, 0, 0, scale, edge, edge);
    Object.assign(c, { strokeStyle: HALO, lineWidth: 2 * edge / scale * 0.8, lineJoin: 'round', fillStyle: colour });
    c.stroke(path);
    c.fill(path);
  }
  if (marked) drawMark(c, colour, HALO, size);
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
// Small leaves: their scale, and the size below which none is made smaller, as its shape could not be told. On the map of a genus the leaves are fewer,
// and needles would be lost over woods of their own colour.
const small = () => state.mode === 'genus' ? { scale: 0.7, least: 36 } : { scale: 0.55, least: 24 };
const drawn = times => {
  const full = ['min', ['*', times, ['get', 'room']], ['+', leafRange[0], ['*', leafRange[1] - leafRange[0], dense]]];
  return leafSize === 'small' ? ['let', 'full', full, ['min', ['var', 'full'], ['max', small().least, ['*', small().scale, ['var', 'full']]]]] : full;
};
const drawnSize = ({ size, room, zoom }) => {
  const full = Math.min(room * 2 ** Math.max(0, map.getZoom() - zoom), leafRange[0] + (Math.max(20, Math.min(64, size)) - 20) / 44 * (leafRange[1] - leafRange[0]));
  return leafSize === 'small' ? Math.min(full, Math.max(small().least, small().scale * full)) : full;
};
const byZoom = make => ['interpolate', ['exponential', 2], ['zoom'], ...[5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17].flatMap(z => [z, make(['^', 2, ['-', z, ['get', 'zoom']]])])];
// Pictures of several sizes, as one that is scaled down a lot looks ragged. A leaf keeps its picture while it grows. Tiles end at zoom 14, so those
// leaves grow for longer.
const leafImage = () => ['step', drawn(['case', ['<', ['get', 'zoom'], 14], 2, 4]), 28, 29, 44, 45, 80, 81, 120];

// Leaves for one genus in the colours of its species, or for every tree around in those of the tag cloud. The server gives each a
// size and a place where it touches no other (treemaps/scatter.py), so all are drawn, and place names give way to them, but for the main towns.
function syncLeaves(shown) {
  const place = state.mode === 'place' || state.mode === 'view';
  const layer = leaves && leafData()?.layers?.leaves, wanted = layer && (place || (shown.length > 0 && $('show-records').checked));
  // A species shown alone gets leaves of its own, also where those of the others would have been.
  const url = layer && location.origin + layer.tiles + (!place && shown.length === 1 ? `&species=${encodeURIComponent(shown[0].name)}` : '');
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
  const ink = oneColour(), byStatus = colours => ['match', ['get', 'status'], ...Object.entries(colours).flat(), GREY];
  const colours = place ? byStatus(ink ? { native: ink, introduced: ink } : STATUS_COLOURS)
    : ['match', ['get', 'species'], ...shown.flatMap(s => [s.name, colour(s.name)]), GREY];
  const paint = place && ink ? byStatus({ native: ink, introduced: ink + '~' }) : colours;   // ~ asks for the mark
  const filter = !place ? ['in', ['get', 'species'], ['literal', shown.map(s => s.name)]] : state.mode === 'place' && $('native-only').checked ? ['==', ['get', 'status'], 'native'] : null;
  for (const id of ['leaf-names', 'leaves']) { map.setFilter(id, filter); map.moveLayer(id); }
  if (map.getLayer('towns')) map.moveLayer('towns');
  measureLeaves();
  map.setLayoutProperty('leaves', 'icon-image', ['concat', 'leaf|', ['get', 'leaf'], '|', paint, '|', ['to-string', leafImage()]]);
  map.setLayoutProperty('leaves', 'icon-size', byZoom(times => ['/', drawn(times), leafImage()]));
  map.setLayoutProperty('leaf-names', 'text-offset', byZoom(times => ['interpolate', ['linear'], drawn(['*', 2, times]), 20, ['literal', [1.2, 0]], 128, ['literal', [5.7, 0]]]));
  const known = place && $('common').checked ? leafData().species.filter(s => s.common_name).flatMap(s => [s.name, s.common_name]) : [];
  const name = known.length ? ['match', ['get', 'species'], ...known, ['get', 'species']] : ['get', 'species'];
  map.setLayoutProperty('leaf-names', 'text-field', name);
  map.setPaintProperty('leaf-names', 'text-color', colours);
}

// Further out than the first leaves the map says so: for good where there is nothing else to see, for a moment where the dots remain.
function leafData() {
  if (state.mode === 'view') return state.view;
  return state.mode === 'place' ? state.place : state.data;
}
let hadLeaves = false;
function noteLeaves() {
  const place = state.mode === 'place' || state.mode === 'view', first = leaves && leafData()?.layers?.leaves?.minzoom;
  const far = first != null && map.getZoom() < first;
  $('too-far').hidden = !(place && far);
  if (state.mode === 'genus' && far && hadLeaves && $('show-records').checked) hint(t('Zoom in to see the leaves', 'Ingrandisci per vedere le foglie'), 4000);
  hadLeaves = first != null && !far;
}
map.on('zoom', noteLeaves);
$('too-far').onclick = () => map.easeTo({ zoom: leafData().layers.leaves.minzoom + 0.5 });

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

async function setTheme(name, again = plain) {   // `again`: load it anew, even if it is the one shown
  const mine = ++themeRequest;
  theme = name;
  renderThemes();
  if (styleName() === shownStyle && !again) { remember('map-theme', theme); return; }
  let style;
  try {
    const answer = await fetch(styleUrl());
    if (!answer.ok) throw Error();
    style = await answer.json();
  } catch {
    if (mine === themeRequest) { theme = recall('map-theme') ?? 'auto'; renderThemes(); hint(t('That map theme cannot be loaded now', 'Questo tema non si può caricare ora')); }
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
  plain = false;
  sourceUrls = {};
  marker.remove();
  marker = new maplibregl.Marker({ color: ACCENT });
  lightenNames();
  walk.paint();
  if (state.data) renderList();
  drawPlace();
  syncMap();
}
darkDevice.onchange = () => { if (theme === 'auto') setTheme('auto'); };
addEventListener('online', () => { if (plain || disconnected()) setTheme(theme, true); });   // the background map comes back, and its missing pieces

function renderThemes() {
  const box = $('themes');
  const focused = box.contains(document.activeElement);
  box.replaceChildren(...Object.entries(THEMES).map(([key, [name, , sample]]) => {
    const swatch = el('i', { className: 'sample' });
    if (sample) swatch.style.background = sample;
    return el('label', {}, el('input', { type: 'radio', name: 'theme', value: key, checked: key === theme, onchange: () => setTheme(key) }), swatch, t(...name));
  }));
  if (focused) box.querySelector(':checked')?.focus({ preventScroll: true });
}

function renderTints() {
  const box = $('tints'), it = lang === 'it' ? 1 : 0;
  const focused = box.contains(document.activeElement);
  box.replaceChildren(...Object.entries(TINTS).map(([key, names]) => {
    const swatch = el('i', { className: 'sample' });
    swatch.style.background = oneColour(key) ?? `linear-gradient(135deg, ${STATUS_COLOURS.native} 50%, ${STATUS_COLOURS.introduced} 50%)`;
    const choose = () => { tint = key; remember('leaf-tint', key); syncMap(); };
    return el('label', {}, el('input', { type: 'radio', name: 'tint', value: key, checked: key === tint, onchange: choose }), swatch, names[it]);
  }), el('p', { textContent: it ? 'Sulle mappe di tutti gli alberi. Quelle di un genere hanno un colore per specie.'
    : 'On maps of all trees. Maps of one genus keep a colour for each species.' }));
  if (focused) box.querySelector(':checked')?.focus({ preventScroll: true });
}

function renderLeafSizes() {
  const box = $('leaf-sizes'), it = lang === 'it' ? 1 : 0;
  box.replaceChildren(...Object.entries(LEAF_SIZES).map(([key, names]) => {
    const choose = () => { leafSize = key; remember('leaf-size', key); syncMap(); };
    return el('label', {}, el('input', { type: 'radio', name: 'leaf-size', value: key, checked: key === leafSize, onchange: choose }), names[it]);
  }), el('p', { textContent: it ? 'Con le foglie piccole si vede di più la mappa. Gli alberi mostrati sono gli stessi.' : 'Small leaves leave more of the map in view. The trees shown are the same.' }));
}

// ---- data ----------------------------------------------------------------

function mapAddress(species = null) {
  const query = new URLSearchParams({ genus: state.genus, area: state.area });
  if (species) query.set('species', species);
  history.replaceState(history.state, '', '?' + query);
}

async function load({ frame = false, solo = null } = {}) {
  const mine = ++request;
  const query = new URLSearchParams({ area: state.area, lang });
  const inView = $('in-view').checked;
  if (inView) query.set('bbox', visibleBox());
  if (solo) query.set('include', solo);   // it may be a rare one
  mapAddress(solo || state.solo);
  $('panel').classList.add('busy');
  if (frame) $('summary').textContent = `${state.genus} · ${tr('Loading…')}`;
  try {
    const data = await api(`genera/${encodeURIComponent(state.genus)}/species?${query}`);
    if (mine !== request) return;
    if (data.genus !== state.data?.genus) { state.hue.clear(); state.chosen.clear(); state.solo = null; }
    state.data = data;
    state.genus = data.genus;
    if (solo) state.solo = data.species.find(s => s.name === solo || s.accepted_name === solo)?.name ?? null;
    if (!data.species.some(s => s.name === state.solo)) state.solo = null;
    assignHues(data.species, inView);
    if (state.solo && !state.hue.has(state.solo)) {   // the only species on the map should not be grey
      const [last, hue] = [...state.hue].at(-1);
      state.hue.delete(last);
      state.hue.set(state.solo, hue);
    }
    mapAddress(solo || state.solo);
    message(solo && !state.solo ? `${solo} · ${tr('No records in this area.')}` : data.species.length ? null : t(`No ${data.genus} recorded here.`, `Qui non ci sono segnalazioni di ${data.genus}.`));
    renderList();
    if (frame) map.fitBounds(data.area.bbox, { duration: 600 }); else keepView();
    await mapReady;
    if (mine === request) syncMap();
    await leavesReady;
    if (mine === request) {
      renderList();
      syncMap();
      if (solo && state.mode === 'genus') $('species').querySelector('.solo')?.scrollIntoView({ block: 'nearest' });
    }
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
    introduced: t('introduced', 'introdotta'),
    unlisted: t(`⚠ not listed for ${where}`, `⚠ non in catalogo (${where})`),
    unknown: t('⚠ name not in the checklist', '⚠ nome non in catalogo'),
  }[s.status];
  const synonym = s.accepted_name && s.accepted_name !== s.name ? `= ${s.accepted_name}` : null;
  return [s.common_name, synonym, text].filter(Boolean).join(' · ');
}

// Whom the data in view comes from and on what terms: a line that always stays at the bottom of the panel, and all of it in a window that the line and the menu open.
function showCredits(d) {
  const link = (text, href) => el('a', { href, target: '_blank', rel: 'noopener', textContent: text });
  $('credits-line').replaceChildren(el('span', { textContent: `${d.area.name}: ${[...new Set(d.attribution.map(a => a.short))].join(', ')}` }), el('u', { textContent: tr('Terms and conditions') }));
  $('credits-area').textContent = d.area.name;
  $('sources').replaceChildren(...d.attribution.map(a => el('li', {}, link(a.name, a.url), `: ${tr(a.what)}. ${a.licences.join(t(' or ', ' o '))}.${a.changes ? ` ${t('Changed here', 'Modifiche fatte qui')}: ${tr(a.changes)}.` : ''}`)));
  $('terms').replaceChildren(...d.terms.flatMap(t => [el('dt', {}, link(t.licence, t.url)), el('dd', {}, el('q', { lang: t.lang, textContent: t.terms }))]));
}

// Italian agrees with the squares: "12 rilevati" are those with a forest survey.
const surveyed = n => `${fmt.format(n)} ${t('surveyed', n === 1 ? 'rilevato' : 'rilevati')}`, plots = n => `${fmt.format(n)} ${t('plots', 'aree di rilievo')}`;

function renderList() {
  const d = state.data;
  if (state.mode !== 'genus') return;
  const scope = $('in-view').checked ? t('this view', 'area visibile') : d.area.name, into = t(' in ', ' · ');
  $('summary').replaceChildren(el('b', {}, el('em', { textContent: d.genus })), d.source === 'own'
    ? `${into}${scope} · ${fmt.format(d.squares)} ${t('squares of 1 km', 'quadrati di 1 km')}, ${surveyed(d.surveyed)}`
    : `${into}${scope} · ${fmt.format(d.records)} ${t('observations', 'osservazioni')} · ${plots(d.inventory)}`);
  $('species').replaceChildren(...d.species.map(s => {
    const box = el('input', { type: 'checkbox', checked: visible(s.name), ariaLabel: `${t('Show', 'Mostra')} ${s.name}` });
    box.onchange = () => {
      if (state.solo) {   // leaving solo: keep what is on screen, plus this change
        for (const o of d.species) state.chosen.set(o.name, o.name === state.solo);
        state.solo = null;
      }
      state.chosen.set(s.name, box.checked);
      mapAddress();
      renderList(); syncMap();
    };
    const pick = el('button', { type: 'button', className: 'pick', title: t('Show only this species', 'Mostra solo questa specie'), ariaPressed: String(state.solo === s.name) },
      el('em', { textContent: s.name }), el('small', { textContent: statusText(s) }));
    pick.prepend(leafIcon(s.name));
    pick.onclick = () => { revealMap(); state.solo = state.solo === s.name ? null : s.name; mapAddress(state.solo); renderList(); syncMap(); };
    const swatch = el('span', { className: 'swatch' });
    const row = el('li', { treeName: s.name, className: state.solo === s.name ? 'solo' : '' },
      el('label', {}, box, swatch), pick,
      el('button', { type: 'button', className: 'link species-info', textContent: tr('Details'),
        ariaLabel: `${tr('Species details')} · ${s.name}`, onclick: () => speciesDetails.open(s.accepted_name ?? s.name) }),
      el('span', { className: 'counts' }, el('b', { textContent: fmt.format(s.squares ?? s.records) }),
        s.surveyed ? surveyed(s.surveyed) : s.inventory ? plots(s.inventory) : null));
    row.style.setProperty('--c', colour(s.name));
    return row;
  }));
  const notes = [];
  if (d.others.species) {
    const rest = d.source === 'own' ? `${fmt.format(d.others.squares)} ${t('squares', 'quadrati')}` : `${fmt.format(d.others.records)} ${t('observations', 'osservazioni')}`;
    notes.push(t(`${d.others.species} more species, with ${rest} in total, are not shown.`, `Altre ${d.others.species} specie, con ${rest} in tutto, non sono mostrate.`));
  }
  if (d.checklist_note) notes.push(t(`Native status is for ${d.checklist_note} as a whole.`, `Lo stato di autoctonia vale per tutta la regione: ${d.checklist_note}.`));
  if (woodsNote(d)) notes.unshift(woodsNote(d));
  $('others').textContent = notes.join(' ');
  showCredits(d);
}

// ---- map -----------------------------------------------------------------

// `scale` is a number or an expression.
const radius = scale => ['interpolate', ['linear'], ['zoom'], ...[[3, 1.1], [6, 2], [10, 5], [14, 8]].flatMap(([z, r]) => [z, ['*', r, scale]])];
// GBIF sends one dot per cell, so a dot grows with the number of records in it: 1 -> 1x, 100 -> 2x, 10,000 -> 3x.
const perCell = ['+', 1, ['*', 0.5, ['log10', ['max', 1, ['get', 'total']]]]];

const coverage = { layer: 'record-coverage', sightings: '#257de0', survey: '#ee9b19' };
const legend = bindLegend({
  $, el, map, lang,
  context: () => ({
    mode: state.mode, source: state.data?.source, accent: ACCENT, statusColours: STATUS_COLOURS, leafColour: oneColour(),
    grey: GREY, nativeOnly: $('native-only').checked, nearby: Boolean(state.place), coverage,
    species: (state.data?.species ?? []).filter(s => visible(s.name)).map(s => ({ name: s.name, colour: colour(s.name) })),
  }),
});

let sourceUrls = {};

function syncMap() {
  if (changing) return;
  noteLeaves();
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
  // Where the leaves begin they stand for these squares, so both end there. Without the sightings there are no leaves, and the rings stay.
  const leavesFrom = leaves && sightings ? d?.layers.leaves?.minzoom : null;
  for (const id of ['own-surveys', 'own-sightings']) if (map.getLayer(id)) map.setLayerZoomRange(id, 0, leavesFrom ?? 24);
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
  forests.sync();
  syncRecordedSquare();
  syncCoverage();
  legend.sync();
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
      attribution: t('Woods: ', 'Boschi: ') + layer.regions.filter(r => s.woods_in.includes(r.name)).map(r => `<a href="${r.url}">${placed(r.name)}</a>`).join(', ') });
    const names = map.getStyle().layers.find(l => l.type === 'symbol')?.id;   // place names stay readable on top
    map.addLayer({ id: 'woods', source: 'woods', 'source-layer': layer.source_layer, type: 'fill', paint: { 'fill-opacity': 0.3 } }, names);
    map.addLayer({ id: 'woods-edge', source: 'woods', 'source-layer': layer.source_layer, type: 'line',
      paint: { 'line-opacity': 0.7, 'line-width': ['interpolate', ['linear'], ['zoom'], 9, 0, 12, 0.8] } }, names);
    sourceUrls.woods = url;
  }
  map.setPaintProperty('woods', 'fill-color', colour(s.name));
  map.setPaintProperty('woods-edge', 'line-color', colour(s.name));
}

const placed = name => lang === 'it' ? placeName(name) : name;
const inWords = names => new Intl.ListFormat(lang === 'it' ? 'it' : 'en').format(names.map(placed));

function woodsNote(d) {
  const [s, ...more] = d.species.filter(s => visible(s.name));
  if (!s?.woods_ha || more.length) return null;
  const others = d.layers.woods.regions.map(r => r.name).filter(name => !s.woods_in.includes(name));
  const hectares = fmt.format(s.woods_ha);
  if (lang === 'it') {
    return `Le aree chiare sono boschi in cui ${s.name} è tra gli alberi principali: ${hectares} ettari. Carte forestali: ${inWords(s.woods_in)}. `
      + (others.length ? `Non compare tra gli alberi principali in queste altre: ${inWords(others)}. ` : '')
      + (s.woods_in.includes('France') ? 'In Francia sono indicati solo i boschi puri, non quelli misti. ' : '')
      + 'Altrove i boschi non sono cartografati qui.';
  }
  return `Pale areas are woods with ${s.name} among the main trees: ${hectares} hectares in ${inWords(s.woods_in)}. `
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

const squaresOf = n => `${fmt.format(n)} ${n === 1 ? t('square', 'quadrato') : t('squares', 'quadrati')}`;
const walk = bindWalk({ map, el, lang, root: $('walk') });
map.on('click', async e => {
  const open = card?.isOpen();   // this tap closes it
  if (press.done) { press.done = false; return; }   // the end of a long press
  if (state.mode === 'place' && walk.add(e.lngLat.wrap().toArray())) return;
  if (state.mode === 'forest') { forests.click(e); return; }
  const leaf = leafAt(e.point);
  if (leaf) { showTree(leaf); return; }
  if (state.mode === 'view') return;
  if (state.mode === 'place') { if (!open) hint(t('Press and hold to move the area here', 'Tieni premuto per spostare qui la zona')); return; }
  if (!state.data) return;
  const { lng, lat } = e.lngLat.wrap();
  const kmPerPixel = 156.543 * Math.cos(lat * Math.PI / 180) / 2 ** (map.getZoom() + 1);
  const km = Math.max(1, Math.min(50, Math.round(kmPerPixel * 24)));
  const box = el('div', { className: 'near', textContent: t('Looking…', 'Ricerca…') });
  const popup = new maplibregl.Popup({ maxWidth: '280px', padding: framing() }).setLngLat(e.lngLat).setDOMContent(box).addTo(map);
  try {
    const d = await api('near?' + new URLSearchParams({ genus: state.genus, lat: lat.toFixed(3), lon: lng.toFixed(3), radius_km: km, area: state.area, lang }));
    box.replaceChildren(el('b', {}, el('em', { textContent: d.genus }), t(` within ${d.radius_km} km`, ` entro ${d.radius_km} km`)),
      d.species.length
        ? el('ul', {}, ...d.species.slice(0, 8).map(s => el('li', {}, el('button', { type: 'button', textContent: s.name, title: t('About this tree', 'Informazioni su questo albero'),
            onclick: () => { popup.remove(); showTree({ name: s.name, size: 0, at: [lng, lat] }); } }),
            d.source === 'own'
              ? `: ${squaresOf(s.squares)}${s.surveyed ? `, ${surveyed(s.surveyed)}` : ''}`
              : `: ${fmt.format(s.records)}${s.inventory ? ` + ${plots(s.inventory)}` : ''}`)))
        : el('p', { textContent: t('No records. That does not prove it is absent.', 'Nessuna segnalazione. Questo non prova che non ci sia.') }));
  } catch (err) {
    box.textContent = err.message;
  }
  popup.setLngLat(e.lngLat);   // re-anchor now that the size is known
});

// ---- one tree ------------------------------------------------------------

function highlightTree(name) {
  if (name && state.mode === 'view') explore.reveal(name);
  for (const row of $('panel').querySelectorAll('li')) {
    if (!row.treeName) continue;
    const selected = row.treeName === name && row.getClientRects().length > 0;
    row.classList.toggle('map-selected', selected);
    if (selected) row.scrollIntoView({ block: 'nearest' });
  }
}

let card = null;   // the popup about a tapped leaf
let lowered = false;   // whether the panel of a phone was made lower to leave it room

// The leaf, or name of one, at a point of the screen, as { name, size, at }. A finger may miss it a little.
function leafAt({ x, y }) {
  const layers = ['leaves', 'leaf-names'].filter(id => map.getLayer(id));
  if (!layers.length) return null;
  const off = at => { const p = map.project(at); return Math.hypot(p.x - x, p.y - y); };
  // Leaves of one species and size in a tile come as a single feature with several points: the nearest is meant.
  const nearest = found => found.flatMap(({ properties: { species: name, ...sizes }, geometry: { type, coordinates } }) =>
    (type === 'Point' ? [coordinates] : coordinates).map(at => ({ name, size: drawnSize(sizes), at }))).sort((a, b) => off(a.at) - off(b.at))[0];
  const reach = leafSize === 'small' ? 18 : 12;
  return nearest(map.queryRenderedFeatures([x, y], { layers }).slice(0, 1))
    ?? nearest(map.queryRenderedFeatures([[x - reach, y - reach], [x + reach, y + reach]], { layers })) ?? null;
}

// `densest`: what the server said about the place, when the map went there to show the species.
async function showTree({ name, size, at: [lon, lat], densest = null }) {
  const box = el('div', { className: 'tree' }, el('h3', { textContent: name }), el('p', { textContent: t('Looking…', 'Ricerca…') }));
  const popup = card = new maplibregl.Popup({ maxWidth: '300px', offset: size / 2 + 2, padding: framing(), className: 'tree-card' })
    .setLngLat([lon, lat]).setDOMContent(box).addTo(map);
  popup.treeName = name;
  highlightTree(name);
  const panelOpen = () => !$('panel').classList.contains('closed');
  if (!wide.matches && panelOpen() && !sheet.compact) { lowered = true; setPanel({ compact: true }); }
  popup.once('close', () => {
    if (card !== popup) return;   // another one has taken its place
    highlightTree(null);
    if (lowered) { lowered = false; setPanel({ open: panelOpen(), compact: false }); }
  });
  let d;
  try {
    d = await api('tree?' + new URLSearchParams({ name, lat: lat.toFixed(4), lon: lon.toFixed(4) }));
  } catch (e) {
    box.lastChild.textContent = e.message;
    return;
  }
  const near = state.mode === 'place' && state.place?.species.find(s => s.name === name), n = d.here?.records ?? 0;
  const where = d.area.name, status = lang === 'it'
    ? { native: `Autoctona · ${where}`, introduced: `Introdotta · ${where}`, unlisted: `Non in catalogo · ${where}`, unknown: 'Nome non in catalogo' }[d.status]
    : { native: `Native in ${where}`, introduced: `Introduced in ${where}`, unlisted: `Not listed for ${where}`, unknown: 'Name not in the checklist' }[d.status];
  const seen = c => `${fmt.format(c)} ${c === 1 ? t('observation', 'osservazione') : t('observations', 'osservazioni')}`;
  const facts = [
    [t('In the checklist', 'In catalogo'), d.accepted_name && d.accepted_name !== name ? d.accepted_name : null],
    [t('In this 1 km square', 'In questo quadrato di 1 km'), d.here && [n && seen(n), d.here.surveyed && t('forest survey', 'rilievo forestale')].filter(Boolean).join(', ')],
    [t('In your area', 'Nella tua zona'), near && t(`${fmt.format(near.squares)} of ${squaresOf(state.place.squares)} within ${state.place.radius_km} km`,
      `${fmt.format(near.squares)} su ${squaresOf(state.place.squares)} entro ${state.place.radius_km} km`)],
    [where, d.area.code !== 'EUROPE' && d.countries[d.area.code] > 0 && squaresOf(d.countries[d.area.code])],
    [t('Europe', 'Europa'), d.europe > 0 && squaresOf(d.europe)],
    [t('World', 'Mondo'), densest && t(`${seen(densest.records)}, densest here`, `${seen(densest.records)}, soprattutto qui`)],
  ].filter(([, value]) => value);
  const link = (text, href) => el('a', { textContent: text, href, target: '_blank', rel: 'noopener' }), query = encodeURIComponent(name);
  const only = el('button', { type: 'button', textContent: t('Show only this tree', 'Mostra solo questo albero') });
  const others = el('div', { className: 'relatives', hidden: true });
  const alike = el('button', { type: 'button', className: 'similar-open', textContent: tr('Similar trees'), onclick: () => openSimilar(name, [lon, lat]) });
  only.onclick = () => {
    popup.remove();
    if (state.mode === 'place') showSpecies(near || { name, genus: d.genus, countries: [d.here?.country ?? 'EUROPE'] }, { frame: Boolean(near) });
    else if (state.mode === 'view') focusTree(name);
    else { state.solo = name; mapAddress(name); renderList(); syncMap(); }
  };
  const plain = d.common_names[lang] ?? d.common_names.en, kind = [d.family, tr(d.lifeform)].filter(Boolean).join(', ');
  box.classList.add(d.status);
  const photos = pictures(name, { changed: () => settle() });
  // The buttons at the foot stay in view; the rest scrolls. On a phone the other trees come before the photos, or they would be out of sight.
  box.replaceChildren(el('div', { className: 'tree-body' }, el('header', {}, leafIcon(name), el('div', {}, el('h3', { textContent: name }),
    plain ? el('p', { textContent: plain }) : null, kind ? el('p', { className: 'kind', textContent: kind }) : null,
    el('p', { className: 'status', textContent: status }))),
    alike, ...(wide.matches ? [photos, others] : [others, photos]),
    d.native_in.length ? el('p', { className: 'range', textContent: `${t('Native to', 'Areale originario:')} ${some(d.native_in, 3)}` }) : '',
    el('dl', {}, ...facts.flatMap(([k, v]) => [el('dt', { textContent: k }), el('dd', { textContent: v })])),
    el('p', { className: 'elsewhere' }, link('Wikipedia', `https://${lang}.wikipedia.org/w/index.php?search=${query}`), link('GBIF', `https://www.gbif.org/species/search?q=${query}`))),
    el('footer', {}, el('button', { type: 'button', textContent: tr('Species details'), onclick: () => speciesDetails.open(d.accepted_name ?? name, { at: [lon, lat], nearby: null }) }), state.mode === 'genus' && state.solo === name ? null : only));
  const settle = () => {   // now that the size is known
    if (!popup.isOpen()) return;
    // Above or below the leaf, wherever the map has to move less to show all of the card.
    const f = framing();
    popup.getElement().style.setProperty('--card-h', `${Math.max(200, innerHeight - f.top - f.bottom - 10)}px`);   // the map left free, less the card's tip
    const { x, y } = map.project([lon, lat]), { offsetWidth: w, offsetHeight: h } = popup.getElement(), gap = size / 2 + 2;
    const above = Math.max(0, h + gap + f.top - y), below = Math.max(0, y + gap + h - (innerHeight - f.bottom));
    popup.options.anchor = (above <= below ? 'bottom' : 'top') + (x - w / 2 < f.left ? '-left' : x + w / 2 > innerWidth - f.right ? '-right' : '');
    popup.setLngLat([lon, lat]);
    uncover(popup.getElement().getBoundingClientRect());
  };
  settle();
  try {
    const { species } = await api(`genera/${encodeURIComponent(d.genus)}/relatives?${new URLSearchParams({ of: name, lang })}`);
    if (!species.length || !popup.isOpen()) return;
    others.append(el('h4', {}, t('Others of the genus ', 'Altre del genere '), el('em', { textContent: d.genus }), t(': tap to go there', ': tocca per andarci')), el('ul', {}, ...species.map(s =>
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
  hint(t(`Looking for where ${name} grows…`, `Cerco dove cresce ${name}…`), 15_000);
  try {
    const d = await api('densest?' + new URLSearchParams({ name }));
    if (mine !== visiting) return;
    hint(null);
    state.genus = d.genus;
    state.area = d.area.code;
    state.pinned = false;   // the point tapped before is far away
    $('in-view').checked = false;
    input.value = d.genus;
    $('content').scrollTop = 0;
    if (state.mode === 'genus') drawPlace(); else setMode('genus');
    $('show-records').checked = $('show-inventory').checked = true;
    loadGenera();
    if (!wide.matches) setPanel({ compact: true });
    map.setPadding(framing());
    const arrived = new Promise(done => map.once('moveend', done));
    map.flyTo({ center: d.at, zoom: state.areas.find(a => a.code === state.area)?.in_europe ? 10 : 7, maxDuration: 4000 });
    await Promise.all([load({ solo: name }), arrived]);
    if (mine !== visiting || state.mode !== 'genus' || state.genus !== d.genus || !map.getBounds().contains(d.at)) return;   // the user went elsewhere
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

// Only a view that goes with the genus and area shown: not while another country is loading.
function keepView() {
  if (state.mode === 'genus' && (state.data?.area.code !== state.area || state.data.genus !== state.genus)) return;
  const { lng, lat } = map.getCenter().wrap();
  remember('view', { genus: state.genus, area: state.area, lon: lng, lat, zoom: map.getZoom(), point: state.mode === 'place' ? point : null });
}
map.on('moveend', keepView);

let settle;
map.on('moveend', () => {
  if (!$('in-view').checked || state.mode !== 'genus') return;
  clearTimeout(settle);
  settle = setTimeout(() => load({ solo: state.solo }), 500);
});

// ---- trees here ----------------------------------------------------------

const CLOUD = 60;   // more names than this are only in the list
let marker = new maplibregl.Marker({ color: ACCENT });
let placeRequest, placeContext, locationRequest = 0, point = null;   // point: [lon, lat] last asked about
let hinting;

// A line on the map itself for a moment, as the panel may be hidden.
function hint(text, time = 3000) {
  clearTimeout(hinting);
  $('hint').textContent = text ?? '';
  $('hint').hidden = !text;
  if (text) hinting = setTimeout(() => hint(null), time);
}

// A long press moves the area, and so does a right click; a tap is for the leaves. Not every browser reports a long press as a
// `contextmenu`, so it is timed here, and whichever comes first counts.
const press = { timer: null, at: null, touch: false, done: false };

function moveArea(x, y) {
  clearTimeout(press.timer);
  if (state.mode !== 'place' || walk.drawing() || press.done) return;
  press.done = true;
  const box = map.getCanvas().getBoundingClientRect(), { lng, lat } = map.unproject([x - box.x, y - box.y]).wrap();
  hint(null);
  card?.remove();
  navigator.vibrate?.(20);
  marker.setLngLat([lng, lat]).addTo(map);   // at once, before the answer is there
  remember('last-tap', [lng, lat]);
  lookAround(lng, lat);
}

const surface = map.getCanvasContainer();
surface.addEventListener('pointerdown', e => {
  clearTimeout(press.timer);
  press.touch = e.pointerType === 'touch';
  if (!e.isPrimary || e.button) return;   // a second finger means zooming
  Object.assign(press, { done: false, at: [e.clientX, e.clientY] });
  if (e.target === map.getCanvas()) press.timer = setTimeout(moveArea, 550, e.clientX, e.clientY);
});
surface.addEventListener('pointermove', e => { if (press.at && Math.hypot(e.clientX - press.at[0], e.clientY - press.at[1]) > 8) clearTimeout(press.timer); });
for (const end of ['pointerup', 'pointercancel']) surface.addEventListener(end, () => clearTimeout(press.timer));
surface.addEventListener('contextmenu', e => {
  if (state.mode !== 'place' || e.target !== map.getCanvas()) return;
  e.preventDefault();
  if (!press.touch) press.done = false;   // a right click is no part of a press
  moveArea(e.clientX, e.clientY);
  if (!press.touch) press.done = false;   // and no click follows it
});

if (matchMedia('(hover: hover)').matches) {
  for (const id of ['leaves', 'leaf-names']) {
    map.on('mouseenter', id, () => { map.getCanvas().style.cursor = 'pointer'; });
    map.on('mouseleave', id, () => { map.getCanvas().style.cursor = ''; });
  }
}

function setMode(mode) {
  if (mode === state.mode) return;
  if (state.mode === 'place') nearbyCamera = { center: map.getCenter(), zoom: map.getZoom(), point };
  if (mode === 'place' || mode === 'forest') rememberExplore();
  stopFollow();
  $('follow-me').hidden = mode === 'place';
  revealMap();
  clearTimeout(settle);
  if (state.mode === 'view') explore.stop();
  if (state.mode === 'forest') forests.leave();
  state.mode = mode;
  if (mode !== 'place') walk.close();
  for (const m of ['genus', 'place', 'forest']) {
    $(`mode-${m}`).ariaPressed = String(m === mode || (mode === 'view' && m === 'genus'));
    $(`by-${m}`).hidden = m !== mode;
  }
  $('by-view').hidden = mode !== 'view';
  if (mode !== 'genus' && sheet.compact) { setPanel({ compact: false }); map.easeTo({ padding: framing(), duration: 200 }); }
  message(null);
  hint(null);
  document.querySelectorAll('.maplibregl-popup-close-button').forEach(b => b.click());
  mapReady.then(() => { syncMap(); drawPlace(); });
  keepView();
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
  const on = point && (state.mode === 'place' || (state.mode === 'genus' && state.pinned));
  if (on) marker.setLngLat(point).addTo(map); else marker.remove();
  if (changing) return;
  const data = { type: 'FeatureCollection', features: on && state.place ? [circle([state.place.lon, state.place.lat], state.place.radius_km)] : [] };
  if (map.getSource('place')) { map.getSource('place').setData(data); return; }
  map.addSource('place', { type: 'geojson', data });
  const color = ACCENT;
  map.addLayer({ id: 'place-fill', source: 'place', type: 'fill', paint: { 'fill-color': color, 'fill-opacity': 0.08 } });
  map.addLayer({ id: 'place-line', source: 'place', type: 'line', paint: { 'line-color': color, 'line-width': 2 } });
}

function setNearbyStatus(text, failed = false) {
  $('nearby-status').textContent = text;
  $('nearby-retry').hidden = !failed;
}

// `whose`: what the point is called in Nearby and the simple view.
async function lookAround(lon, lat, { frame = false, whose = t('the place you tapped last', 'dall’ultimo luogo toccato') } = {}) {
  const location = ++locationRequest;
  placeRequest?.abort();
  const request = new AbortController();
  placeRequest = request;
  placeContext = { frame, whose };
  point = [lon, lat];
  state.place = null;
  keepView();
  message(null);
  renderPlace();
  busy(true);
  setNearbyStatus(tr('Looking for trees…'));
  $('summary').textContent = $('simple-where').textContent = tr('Looking for trees…');
  mapReady.then(() => { drawPlace(); syncMap(); });
  try {
    const query = new URLSearchParams({ lat: lat.toFixed(4), lon: lon.toFixed(4), lang, coverage: true });
    if ($('radius').value) query.set('radius_km', $('radius').value);
    const place = await api(`trees?${query}`, { signal: request.signal });
    await leavesReady;
    if (request !== placeRequest) return false;
    state.place = Object.assign(place, { whose });
    setNearbyStatus('');
  } catch (error) {
    if (request !== placeRequest) return false;
    setNearbyStatus(error.message, true);
    if (!$('simple').hidden) message(error.message);
  } finally {
    if (request === placeRequest) {
      placeRequest = null;
      busy(false);
      if (state.mode === 'place') renderPlace();
    }
  }
  if (state.mode !== 'place' || location !== locationRequest) return false;
  await mapReady;
  if (state.mode !== 'place' || location !== locationRequest) return false;
  drawPlace();
  syncMap();
  if (frame && state.place) framePlace();
  return Boolean(state.place);
}

function syncCoverage() {
  const id = coverage.layer;
  const nearby = state.mode === 'place' && $('show-coverage').checked;
  const exploring = state.mode === 'view' && $('view-coverage').checked;
  const cells = nearby ? state.place?.coverage : exploring ? state.view?.coverage : null;
  const show = Array.isArray(cells);
  const explanation = tr('Blue cells contain sightings. Amber cells include a survey. Blank cells have no matching records.');
  $('coverage-note').hidden = !nearby || !show;
  $('coverage-note').textContent = explanation;
  const viewNote = $('view-coverage-note');
  viewNote.hidden = !exploring;
  if (exploring) {
    if (show) viewNote.textContent = explanation;
    else if (cells === null) viewNote.textContent = lang === 'it' ? 'Ingrandisci per vedere le celle di rilevamento.' : 'Zoom in to see recording cells.';
    else viewNote.hidden = true;
  }
  if (!show) {
    if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(id)) map.removeSource(id);
    return;
  }
  const features = cells.map(([x, y, survey]) => {
    const w = x - 0.005, e = x + 0.005, n = y + 0.005, s = y - 0.005;
    return { type: 'Feature', properties: { survey }, geometry: {
      type: 'Polygon', coordinates: [[[w, s], [e, s], [e, n], [w, n], [w, s]]],
    } };
  });
  const data = { type: 'FeatureCollection', features };
  if (map.getSource(id)) map.getSource(id).setData(data);
  else {
    map.addSource(id, { type: 'geojson', data });
    map.addLayer({ id, source: id, type: 'fill', paint: {
      'fill-color': ['case', ['get', 'survey'], coverage.survey, coverage.sightings],
      'fill-outline-color': '#415265', 'fill-opacity': 0.35,
    } }, map.getLayer('leaves') ? 'leaves' : undefined);
  }
}

$('show-coverage').onchange = () => mapReady.then(syncMap);

function framePlace() {
  const [ring] = circle(point, state.place.radius_km).geometry.coordinates, lons = ring.map(p => p[0]), lats = ring.map(p => p[1]);
  map.fitBounds([Math.min(...lons), Math.min(...lats), Math.max(...lons), Math.max(...lats)], { duration: 600 });
}

const foundIn = (s, d) => [
  s.squares && t(`found in ${fmt.format(s.squares)} of ${squaresOf(d.squares)}`, `presente in ${fmt.format(s.squares)} su ${squaresOf(d.squares)}`) + (s.surveyed ? `, ${surveyed(s.surveyed)}` : ''),
  s.woods_share && t(`a main tree in woods on ${percent.format(Math.max(s.woods_share, 0.01))} of the area`, `tra gli alberi principali dei boschi sul ${percent.format(Math.max(s.woods_share, 0.01))} della zona`),
].filter(Boolean).join('; ');

// The mapped wood that the pin is in, if any.
function renderWood(wood) {
  $('wood').hidden = !wood;
  if (wood) $('wood').replaceChildren(el('summary', {}, t('In a mapped wood: ', 'In un bosco cartografato: '), el('b', { textContent: wood.type })),
    el('p', {}, `${t('Forest map', 'Carta forestale')}: ${wood.region}. `, ...(wood.species.length ? [t('Main trees: ', 'Alberi principali: '), el('em', { textContent: wood.species.join(', ') })] : [])));
}

// Latin names, unless common ones are asked for. Two trees can share a common name: the one found more often gets it.
const commonName = (s, all) => $('common').checked && s.common_name && all.find(o => o.common_name === s.common_name) === s ? s.common_name : null;

const placeComparison = bindPlaceComparison({ $, el, tr, fmt, openSpecies: (name, nearby) => speciesDetails.open(name, { nearby }) });
document.head.append(el('style', { textContent: visualStyles }));
const guideViews = { list: 'place-list', shapes: 'place-shapes', cloud: 'cloud' };
const savedGuideView = recall('field-guide-view');
let guideView = Object.hasOwn(guideViews, savedGuideView) ? savedGuideView : recall('nearby-list') === false ? 'cloud' : 'list';

const offlineAreas = bindOfflineAreas({
  root: $('offline-areas'), save: $('offline-save'), el, lang, t, fmt, styles: Object.keys(THEMES).filter(name => name !== 'auto'),
  where: () => state.place && { lon: state.place.lon, lat: state.place.lat },
  async nameAt(lat, lon) {   // from the background map, if it shows one within 15 km
    if (!map.loaded()) await new Promise(resolve => {
      const done = () => { clearTimeout(timer); map.off('idle', done); resolve(); };
      const timer = setTimeout(done, 3000);
      map.on('idle', done);
    });
    const towns = map.getStyle()?.layers.filter(l => l['source-layer'] === 'place').map(l => l.id) ?? [];
    return (towns.length ? map.queryRenderedFeatures({ layers: towns }) : [])
      .filter(f => /^(city|town|village|suburb|hamlet)$/.test(f.properties.class) && f.geometry.type === 'Point')
      .map(f => ({ name: f.properties[`name:${lang}`] ?? f.properties.name, away: kmBetween({ lat, lon }, { lon: f.geometry.coordinates[0], lat: f.geometry.coordinates[1] }) }))
      .filter(f => f.name && f.away < 15).sort((a, b) => a.away - b.away)[0]?.name ?? null;
  },
  show: showOfflineArea,
});

function openOfflineAreas(area) {
  if (area) showOfflineArea(area);
  else $('mode-place').click();
  setPanel({ compact: false });
  $('offline-areas').open = true;
  $('offline-areas').scrollIntoView({ block: 'start' });
  $('offline-areas').querySelector('summary').focus();
}

function showOfflineArea(area) {
  setMode('place');
  lookAround(area.lon, area.lat, { frame: true, whose: t('the saved area', 'dal centro della zona salvata') });
}

function renderPlace({ guideOnly = false } = {}) {
  const d = state.place;
  $('guide-sight').disabled = $('guide-download').disabled = !d?.species.length;
  if (d) {
    const [lat, lon] = [d.lat, d.lon].map(value => value.toFixed(4));
    setNearbyStatus(t(`Within ${fmt.format(d.radius_km)} km of ${d.whose} · ${lat}, ${lon}`,
      `Entro ${fmt.format(d.radius_km)} km ${d.whose} · ${lat}, ${lon}`));
  }
  $('offline-note').hidden = !d?.saved;
  $('offline-note').textContent = d?.saved ? offlineAreas.about(d.saved) : '';
  offlineAreas.sync();
  if (!guideOnly) {
    placeComparison.update(d);
    renderSimple();
    renderWood(d?.wood);
  }
  $('field-guide').hidden = !d?.species.length;
  $('common-label').hidden = guideView !== 'cloud';
  for (const [view, content] of Object.entries(guideViews)) {
    $(`guide-${view}`).ariaPressed = String(guideView === view);
    $(content).hidden = view !== guideView;
    $(content).replaceChildren();
  }
  if (!d) {
    $('summary').textContent = tr('Trees here');
    $('place-help').textContent = $('place-note').textContent = '';
    return;
  }
  const key = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase();
  const words = key($('guide-search').value.trim()).split(/\s+/).filter(Boolean);
  const listed = d.species.filter(s =>
    (!$('native-only').checked || s.status === 'native') &&
    (!$('guide-woods').checked || s.woods_share > 0) &&
    (!words.length || words.every(word => key([s.name, s.accepted_name, s.common_name].filter(Boolean).join(' ')).includes(word))));
  const total = fmt.format(d.species.length);
  $('summary').replaceChildren(el('b', { textContent: listed.length === d.species.length ? total : `${fmt.format(listed.length)} / ${total}` }),
    ` ${tr('tree species')} · ${fmt.format(d.radius_km)} km`);

  const notes = [];
  if (d.checklist_note) notes.push(`${tr('Native status applies to this whole region')}: ${d.checklist_note}.`);
  if (!listed.length) {
    $('place-help').textContent = d.species.length
      ? tr('No trees match these filters.')
      : tr('No trees are on record here. Try a larger distance or another area.');
    if (!d.species.length && d.covers.length) notes.push(`${tr('Occurrence records cover')}: ${d.covers.join(', ')}.`);
  } else if (guideView === 'cloud') {
    $('place-help').textContent = tr('Larger names have more records across the area or are main trees in more of its mapped woods.');
    const top = Math.max(...listed.map(s => s.likely));
    const byName = new Intl.Collator(lang).compare;
    const common = s => commonName(s, d.species), label = s => common(s) ?? s.name;
    $('cloud').append(...listed.slice(0, CLOUD).sort((a, b) => byName(label(a), label(b))).map(s => {
      const tag = el('button', { type: 'button', className: s.status, title: [s.name, foundIn(s, d)].filter(Boolean).join(' · '), onclick: () => showSpecies(s) },
        leafIcon(s.name), common(s) ?? el('em', { textContent: s.name }));
      tag.style.fontSize = `${(top ? 13 + 21 * s.likely / top : 13).toFixed(1)}px`;
      return el('li', { treeName: s.name }, tag);
    }));
    if (listed.length > CLOUD) notes.push(tr('Open List to see every result.'));
  } else {
    const shapes = guideView === 'shapes';
    $('place-help').textContent = shapes
      ? tr('Leaf illustrations show typical shapes. Some represent the genus as a whole.')
      : tr('Ranked by the greater of recorded-square share or estimated area where each species is a main tree in mapped woods.');
    $(guideViews[guideView]).append(...listed.map(s => {
      const status = tr({ native: 'Native', introduced: 'Introduced', unlisted: 'Unlisted locally', unknown: 'Checklist status unknown' }[s.status] ?? 'Checklist status unknown');
      const pick = el('button', { type: 'button', className: `pick ${s.status ?? ''}`, onclick: () => showSpecies(s) },
        leafIcon(s.name), el(s.common_name ? 'strong' : 'em', { textContent: s.common_name || s.name }),
        el('small', { textContent: [s.common_name && s.name, status].filter(Boolean).join(' · ') }));
      const details = el('button', { type: 'button', className: 'link guide-details', textContent: tr('Details'),
        ariaLabel: `${tr('Details')}: ${s.common_name || s.name}`, onclick: () => speciesDetails.open(s.accepted_name ?? s.name, { nearby: d }) });
      if (shapes) return el('li', { treeName: s.name }, pick, details);
      const evidence = el('small', { className: 'guide-evidence' },
        s.squares ? el('span', { textContent: `${fmt.format(s.squares)} / ${fmt.format(d.squares)} ${tr('recorded squares')}` +
          (s.surveyed ? ` (${fmt.format(s.surveyed)} ${tr('from forest surveys')})` : '') }) : null,
        s.woods_share ? el('span', { textContent: `${s.woods_share < 0.01 ? '<' + percent.format(0.01) : percent.format(s.woods_share)} ${tr('of the area as a main tree in mapped woods')}` }) : null);
      return el('li', { treeName: s.name }, pick, details, evidence);
    }));
  }
  $('place-note').textContent = notes.join(' ');
  if (!guideOnly) showCredits(d);
}

// The map of one species, still around the point, so that what the list counted can be seen.
async function showSpecies(s, { frame = true } = {}) {
  const d = state.place;
  state.genus = s.genus;
  state.area = s.countries.every(c => c === d.area.code) ? d.area.code : 'EUROPE';   // near a border, show both sides
  state.pinned = true;
  $('in-view').checked = false;
  input.value = s.genus;
  $('content').scrollTop = 0;
  setMode('genus');
  $('show-records').checked = $('show-inventory').checked = true;
  loadGenera();
  if (!wide.matches) setPanel({ compact: true });
  map.setPadding(framing());
  if (frame) mapReady.then(framePlace);
  await load({ solo: s.name });
  if (s.squares && state.mode === 'genus' && state.solo === s.name && state.pinned) {
    message(t(`${s.name}: ${foundIn(s, d)}, within ${d.radius_km} km of the pin. Each mark is the middle of a 1 km square, not a tree.`,
      `${s.name}: ${foundIn(s, d)}, entro ${d.radius_km} km dal segnaposto. Ogni segno è il centro di un quadrato di 1 km, non un albero.`));
  }
}

// [lon, lat] of the device. Fails with an error that says what the user can do about it.
// On a page without HTTPS the error has a `link` to the same page with it, if the server has one.
async function whereAmI() {
  if (!window.isSecureContext) {
    const { https_port: port } = await api('health').catch(() => ({}));
    throw Object.assign(Error(t('Browsers give your location only to HTTPS pages, and this page is not one.', 'I browser danno la posizione solo alle pagine HTTPS, e questa non lo è.')), {
      link: port && el('a', { href: `https://${location.hostname}:${port}/?${$('simple').hidden ? 'here' : 'simple'}=1`, textContent: t('Open the HTTPS page', 'Apri la pagina HTTPS') }) });
  }
  return new Promise((found, fail) => {
    if (!navigator.geolocation) return fail(Error(t('This browser cannot tell your location.', 'Questo browser non può indicare la tua posizione.')));
    navigator.geolocation.getCurrentPosition(
      p => found([p.coords.longitude, p.coords.latitude]),
      e => fail(Error(e.code === 1
        ? t('Your location is blocked: allow it for this page in the settings of the browser or phone.', 'La posizione è bloccata: consentila per questa pagina nelle impostazioni del browser o del telefono.')
        : t('Your location could not be found just now.', 'Non è stato possibile trovare la tua posizione.'))),
      { enableHighAccuracy: true, timeout: 10_000, maximumAge: 60_000 });
  });
}

// Trees around the device or, if that fails, around the point tapped last, or else the middle of the map.
// `asked`: the user wants the device's location, so say why there is none.
async function locate(asked = true) {
  const request = ++locationRequest;
  setNearbyStatus(tr('Finding you…'));
  $('summary').textContent = $('simple-where').textContent = tr('Finding you…');
  let here, why, link;
  try { here = await whereAmI(); } catch (e) { why = e.message; link = e.link; }
  if (state.mode !== 'place' || request !== locationRequest) return;
  let last = recall('last-tap'), centre = false;   // `centre`: of a saved area
  if (!here && disconnected()) {   // only a saved area has an answer
    const from = ([lon, lat]) => savedAreas().sort((a, b) => kmBetween(a, { lat, lon }) - kmBetween(b, { lat, lon }))[0];
    const area = from(last ?? map.getCenter().wrap().toArray());
    if (area && !(last && kmBetween(area, { lon: last[0], lat: last[1] }) <= area.radius_km)) { last = [area.lon, area.lat]; centre = true; }
  }
  const found = await lookAround(...(here ?? last ?? map.getCenter().wrap().toArray()), { frame: true, whose: here ? t('you', 'da te') : centre ? t('the middle of the area saved', 'dal centro della zona salvata') : last ? undefined : t('the middle of the map', 'dal centro della mappa') });
  if (!why || !found) return;   // without an answer, lookAround has said what went wrong
  if (last) message(`${asked ? `${why} ` : ''}${centre ? t('Showing the middle of the area saved.', 'Ecco il centro della zona salvata.') : t('Showing the place you tapped last.', 'Ecco l’ultimo luogo toccato.')} `, asked && link);
  else message(`${why} ${t('Showing the middle of the map: press and hold it to choose a place.', 'Ecco il centro della mappa: tienila premuta per scegliere un luogo.')} `, link);
}

// The button on the map. MapLibre's own one goes dead, without a word, once the location is refused.
const me = new maplibregl.Marker({ element: el('div', { className: 'me' }) });
const stopFollow = bindFollow({ map, marker: me, button: $('follow-me'), hint, it: lang === 'it' });
async function findMe() {
  stopFollow();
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
    message(`${e.message} ${t('You can move the map by hand.', 'Puoi spostare la mappa a mano.')} `, e.link);
  } finally {
    $('find-me').classList.remove('busy');
  }
  if ($('message').hidden) return;
  if ($('panel').classList.contains('closed')) { setPanel(); map.easeTo({ padding: framing(), duration: 200 }); }
  $('content').scrollTop = 0;
}

const forests = bindForests({
  $, el, map, tr, fmt, showCredits,
  active: () => state.mode === 'forest',
  updateLegend: legend.sync,
  syncMap: () => mapReady.then(syncMap),
  openSpecies(name, area) {
    if (state.areas.some(item => item.code === area)) {
      state.area = area;
      loadGenera();
    }
    $('show-inventory').checked = true;
    choose(name.split(' ')[0], name);
  },
  nearby(point) {
    setMode('place');
    lookAround(...point, { frame: true, whose: t('the selected forest', 'dal bosco selezionato') });
  },
});
for (const mode of ['genus', 'place', 'forest']) {
  $('mode-' + mode).addEventListener('click', () => {
    if (!$('panel').classList.contains('closed')) return;
    setPanel();
    map.setPadding(framing());
  });
}
$('mode-forest').onclick = () => { setMode('forest'); forests.enter(); };
function focusTree(name) {
  const match = state.view?.species.find(tree => tree.name === name);
  if (match?.country && state.areas.some(area => area.code === match.country)) {
    state.area = match.country;
    loadGenera();
  }
  $('show-records').checked = true;
  choose(name.split(' ')[0], name, false);
}

const explore = bindExplore({
  $, el, lang, fmt, leafIcon, bounds: visibleBox,
  active: () => state.mode === 'view',
  select: focusTree,
  isSaved: name => saved.has(name),
  clearCoverage() {
    if (!state.view || state.view.coverage === undefined) return;
    delete state.view.coverage;
    mapReady.then(syncCoverage);
  },
  details: name => speciesDetails.open(name, { nearby: null }),
  apply(data) {
    state.view = data;
    if (card?.isOpen()) highlightTree(card.treeName);
    showCredits(data);
    Promise.all([mapReady, leavesReady]).then(() => { if (state.mode === 'view') syncMap(); });
  },
});

function allTrees() {
  ++request;
  $('panel').classList.remove('busy');
  state.pinned = false;
  state.solo = null;
  input.value = '';
  $('content').scrollTop = 0;
  setMode('view');
  history.replaceState(null, '', '?' + new URLSearchParams({ area: state.area }));
  explore.refresh();
}
map.on('moveend', explore.refresh);
map.on('resize', explore.refresh);
// Keep the Explore camera independent of a Nearby or Forests excursion.
let previousExplore, nearbyCamera;
function rememberExplore() {
  if (!['view', 'genus'].includes(state.mode)) return;
  previousExplore = { mode: state.mode, center: map.getCenter(), zoom: map.getZoom(),
    genus: state.genus, area: state.area, solo: state.solo, scroll: $('content').scrollTop };
}
$('all-trees').onclick = allTrees;
$('mode-genus').onclick = () => {
  if (['view', 'genus'].includes(state.mode)) return revealMap();
  const saved = previousExplore;
  if (!saved) return allTrees();
  if (state.area !== saved.area) {
    state.area = saved.area;
    loadGenera();
  }
  state.genus = saved.genus;
  map.jumpTo({ center: saved.center, zoom: saved.zoom });
  if (saved.mode === 'view') allTrees();
  else {
    input.value = saved.solo || saved.genus;
    setMode('genus');
    load({ solo: saved.solo });
  }
  $('content').scrollTop = saved.scroll;
};
$('mode-place').onclick = () => {
  const returning = state.mode !== 'place';
  setMode('place');
  if (placeRequest) return;
  if (!state.place) return locate(false);
  renderPlace();
  if (returning && nearbyCamera?.point === point) {
    map.jumpTo({ center: nearbyCamera.center, zoom: nearbyCamera.zoom });
  }
};
$('locate').onclick = () => locate();
$('nearby-center').onclick = () => {
  const { lng, lat } = map.getCenter().wrap();
  lookAround(lng, lat, { whose: t('the centre of the map', 'dal centro della mappa'), frame: true });
};
$('guide-download').onclick = () => {
  if (state.place) downloadFieldGuide(state.place, { leafIcon, lang, tr }).catch(e => message(e.message));
};
$('guide-sight').onclick = () => identification.open({ sight: true, fresh: true });
$('nearby-retry').onclick = () => { if (point) lookAround(...point, placeContext); };
$('radius').onchange = () => { if (point) lookAround(...point, { ...placeContext, frame: true }); };
$('native-only').onchange = () => { renderPlace(); mapReady.then(syncMap); };
for (const view of Object.keys(guideViews)) {
  $(`guide-${view}`).onclick = () => {
    guideView = view;
    remember('field-guide-view', view);
    renderPlace({ guideOnly: true });
  };
}
$('guide-search').oninput = $('guide-woods').onchange = () => renderPlace({ guideOnly: true });
$('common').checked = Boolean(recall('common-names'));
$('common').onchange = () => { remember('common-names', $('common').checked); renderPlace(); mapReady.then(syncMap); };

// ---- simple view ---------------------------------------------------------

// Only names over the whole screen: the genera or species around, the most widespread first. It shows state.place, as "Trees here" does.
const NAMES = 40, simple = { kind: recall('simple-kind') === 'species' ? 'species' : 'genera', genus: null };   // `genus`: only its species

function showSimple(on) {
  $('simple').hidden = !on;
  $('main-nav').hidden = on;
  for (const part of [$('map'), $('panel'), document.querySelector('header')]) part.inert = on;
  $(on ? 'simple' : 'panel').append($('credits-line'));
}

function openSimple({ genus = null } = {}) {
  showSimple(true);
  remember('simple', true);
  simple.genus = genus;
  history.replaceState({ simple: true, genus }, '', location.pathname);   // no genus in the address, or a reload would ask for its map
  card?.remove();
  state.pinned = false;
  setMode('place');
  if (state.place) renderPlace(); else locate();
}

// The map, with a step back to the names for the browser's back button.
function leaveSimple() {
  showSimple(false);
  history.pushState(null, '');
  map.resize();
  map.setPadding(framing());
}

function pickName(s) {
  if (s.genus) { leaveSimple(); showSpecies(s); return; }
  const species = state.place.species.filter(o => o.genus === s.name);
  if (species.length === 1) { pickName(species[0]); return; }
  simple.genus = s.name;
  history.pushState({ simple: true, genus: s.name }, '');
  renderSimple();
  $('simple-content').scrollTop = 0;
}

function renderSimple() {
  if ($('simple').hidden) return;
  const d = state.place, genera = simple.kind === 'genera' && !simple.genus;
  $('simple-genera').ariaPressed = String(genera);
  $('simple-species').ariaPressed = String(!genera);
  $('simple-common').checked = $('common').checked;
  $('simple-back').hidden = !simple.genus;
  $('simple-back').replaceChildren(t('‹ All names · only ', '‹ Tutti i nomi · ora solo '), el('em', { textContent: simple.genus ?? '' }), t(' shown', ''));
  $('simple-where').textContent = d ? t(`Within ${d.radius_km} km of ${d.whose}`, `Entro ${d.radius_km} km ${d.whose}`) + (d.saved ? t(' · no connection', ' · senza connessione') : '') : '';
  const all = !d ? [] : genera ? d.genera : d.species, rows = all.filter(s => !simple.genus || s.genus === simple.genus), shown = rows.slice(0, NAMES);
  $('simple-cloud').replaceChildren(...shown.map(s => {
    const plain = commonName(s, all);
    const tag = el('button', { type: 'button', className: s.status, title: [s.name, s.common_name].filter(Boolean).join(', ') }, leafIcon(s.name), plain ?? el('em', { textContent: s.name }));
    tag.style.fontSize = `${(14 + 28 * Math.sqrt(s.likely / shown[0].likely)).toFixed(1)}px`;
    tag.onclick = () => pickName(s);
    return el('li', { treeName: s.name }, tag);
  }));
  $('simple-note').replaceChildren(...(shown.length ? [
    d.wood ? t(`The forest map of ${d.wood.region} has a wood right here: ${d.wood.type}. `, `Proprio qui c’è un bosco sulla carta forestale (${d.wood.region}): ${d.wood.type}. `) : '',
    t('The larger a name, the more widespread it is around here, as far as records and forest maps tell. ',
      'Più grande è il nome, più l’albero è diffuso qui intorno, per quanto dicono le segnalazioni e le carte forestali. '),
    el('b', { className: 'native', textContent: tr('Native') }), ', ', el('b', { className: 'introduced', textContent: t('introduced', 'introdotta') }),
    t(` or not listed in ${d.area.name}. `, ` o non in catalogo (${d.area.name}). `),
    rows.length > shown.length ? t(`${fmt.format(rows.length - shown.length)} rarer ones are under “Nearby” on the map.`, `Altri ${fmt.format(rows.length - shown.length)}, più rari, sono sulla mappa in «In zona».`) : '',
  ] : d ? [t('Nothing on record. That does not prove there are no trees: choose another place on the map.',
    'Nessuna segnalazione. Questo non prova che non ci siano alberi: scegli un altro luogo sulla mappa.')] : []));
}

for (const kind of ['genera', 'species']) {
  $(`simple-${kind}`).onclick = () => {
    Object.assign(simple, { kind, genus: null });
    remember('simple-kind', kind);
    history.replaceState({ simple: true }, '');
    renderSimple();
  };
}
$('simple-back').onclick = () => {
  simple.genus = null;
  history.replaceState({ simple: true }, '');
  renderSimple();
  $('simple-genera').focus();
};
$('simple-common').onchange = () => { $('common').checked = $('simple-common').checked; $('common').onchange(); };
$('simple-locate').onclick = () => { simple.genus = null; locate(); };
$('simple-map').onclick = () => { remember('simple', false); leaveSimple(); if (state.place) framePlace(); };
$('simple-open').onclick = () => { history.pushState({ simple: true }, ''); openSimple(); };
window.onpopstate = e => {
  if (e.state?.simple) openSimple({ genus: e.state.genus });
  else if (!$('simple').hidden) showSimple(false);
};

// ---- controls ------------------------------------------------------------

// Local records are rounded to hundredths of a degree. Outline the cell instead of placing a tree pin.
function syncRecordedSquare() {
  const id = 'recorded-square';
  const square = state.square;
  if (!square || state.mode !== 'genus' || square.name !== state.solo) {
    if (map.getLayer(id)) map.removeLayer(id);
    if (map.getSource(id)) map.removeSource(id);
    if (state.square && $('message').textContent === state.square.note) message(null);
    state.square = null;
    return;
  }
  const [west, south, east, north] = square.bounds;
  const data = { type: 'LineString', coordinates: [[west, south], [east, south], [east, north], [west, north], [west, south]] };
  if (map.getSource(id)) map.getSource(id).setData(data);
  else {
    map.addSource(id, { type: 'geojson', data });
    map.addLayer({ id, source: id, type: 'line', paint: { 'line-width': 3, 'line-color': ACCENT, 'line-dasharray': [3, 2] } });
  }
}

async function showRecordedSquare({ name, genus, country, lat, lon }) {
  const area = state.areas.some(a => a.code === country) ? country : 'EUROPE';
  state.area = area;
  loadGenera();
  $('show-records').checked = $('show-inventory').checked = true;
  const bounds = [lon - 0.005, lat - 0.005, lon + 0.005, lat + 0.005];
  const pending = choose(genus, name, false);
  const mine = request;
  if (!wide.matches) setPanel({ compact: true });
  map.setPadding(framing());
  map.fitBounds(bounds, { maxZoom: 14, duration: 600 });
  await pending;
  if (request !== mine || state.mode !== 'genus' || state.solo !== name) return;
  const note = name + ' · ' + tr('The dashed outline shows the recording grid cell. The tree’s exact location is unknown.');
  state.square = { name, bounds, note };
  syncRecordedSquare();
  legend.sync();
  message(note);
}

const observations = bindObservations({ $, el, lang, whereAmI, mapCentre: () => map.getCenter().wrap() });
$('species-observe').textContent = tr('Record observation');
function recordTree(tree) {
  renderSaved();
  observations.add(tree);
}
const pictures = bindPictures({ el, lang });
const openSimilar = bindSimilar({ $, el, leafIcon, lang, fmt, pictures });
const saved = new Map((recall('saved-species') ?? []).map(tree => [tree.name, tree]));
const speciesDetails = bindSpecies({
  $, el, tr, fmt, percent, leafIcon, lang, pictures,
  similar: openSimilar,
  origin: () => map.getCenter().wrap().toArray(),
  showSquare: showRecordedSquare,
  observe: recordTree,
  area: () => state.area,
  isSaved: name => saved.has(name),
  toggleSaved(tree) {
    if (saved.has(tree.name)) saved.delete(tree.name);
    else saved.set(tree.name, tree);
    remember('saved-species', [...saved.values()]);
    explore.updateList();
    renderSaved();
    return saved.has(tree.name);
  },
  showMap(name, genus, area) {
    if (state.areas.some(item => item.code === area)) {
      state.area = area;
      loadGenera();
    }
    choose(genus, name);
  },
});

function renderSaved() {
  $('saved-offline-list').replaceChildren(...savedAreas().map(area =>
    el('li', {}, el('button', { type: 'button', className: 'link', textContent: area.name, onclick: () => {
      $('saved').close();
      openOfflineAreas(area);
    } }))));
  $('saved-empty').hidden = !!saved.size;
  $('saved-list').replaceChildren(...Array.from(saved.values(), ({ name, common_name }) =>
    el('li', {}, el('button', { type: 'button', onclick: () => {
      $('saved').close();
      speciesDetails.open(name, { onClose: () => $('saved').showModal() });
    } }, leafIcon(name), el('em', { textContent: name }), common_name ? ` · ${common_name}` : null))));
}

$('saved-offline-manage').onclick = () => {
  $('saved').close();
  openOfflineAreas();
};

$('saved-open').onclick = () => {
  renderSaved();
  observations.render();
  $('saved').showModal();
};

const identification = bindIdentification({
  $, el, leafIcon, lang, tr, fmt, percent, whereAmI, place: () => state.place, record: recordTree,
  openDetails(name, nearby, onClose) { speciesDetails.open(name, { nearby, onClose }); },
  mapCentre() {
    const canvas = map.getCanvas().getBoundingClientRect();
    const marker = $('photo-point-marker').getBoundingClientRect();
    return map.unproject([marker.left + marker.width / 2 - canvas.left,
      marker.top + marker.height / 2 - canvas.top]).wrap();
  },
  openCandidate(name, area) {
    $('show-records').checked = $('show-inventory').checked = true;
    if (area) {
      state.area = area;
      loadGenera();
    }
    choose(name.split(' ')[0], name);
  },
});

const input = $('genus'), list = $('suggestions');
let active = -1, searchTimer, searchRevision = 0, searchPending = false, confirmRevision = null;

const searchKey = value => value.toLocaleLowerCase().normalize('NFD')
  .replace(/\p{M}/gu, '').replace(/[^\p{L}\p{N}]+/gu, ' ').trim();

function localMatches(text, candidates) {
  const keys = candidates.filter(Boolean).map(searchKey);
  const tokens = text.split(' ');
  return keys.some(key => tokens.every(token => key.split(' ').some(word => word.startsWith(token))));
}

function searchOptions() {
  return [...list.querySelectorAll('[role="option"]')];
}

function searchChoice(pick) {
  if (pick?.area) {
    dismiss();
    chooseArea(pick.area);
    return;
  }
  if (pick) {
    const recent = recentTrees().filter(saved => saved.genus !== pick.genus || saved.species !== pick.species);
    remember('recent-tree-searches', [{ genus: pick.genus, species: pick.species }, ...recent].slice(0, 5));
    if (state.mode === 'view' && state.view?.species.some(s => s.name === pick.species)) focusTree(pick.species);
    else choose(pick.genus, pick.species, state.mode !== 'view' || Boolean(pick.species));
  }
}

function recentTrees() {
  const rows = recall('recent-tree-searches');
  return Array.isArray(rows) ? rows.filter(row => typeof row?.genus === 'string' &&
    (row.species == null || typeof row.species === 'string')).slice(0, 5) : [];
}

function suggest(query = input.value) {
  clearTimeout(searchTimer);
  const revision = ++searchRevision;
  const q = searchKey(query);
  const genera = state.genera.filter(g => !q || localMatches(q, [g.genus, g.name_it, g.name_en, g.family]))
    .slice(0, q ? 10 : 20).map(g => ({
      genus: g.genus, label: g.genus, extra: [g[lang === 'it' ? 'name_it' : 'name_en'], q && g.family].filter(Boolean).join(' · '),
    }));
  const places = q.length < 2 ? [] : state.areas.flatMap(area => {
    const label = /^[A-Z]{2}$/.test(area.code) ? regionNames.of(area.code) : area.name;
    return localMatches(q, [area.name, area.english, label]) ? [{ label, area: area.code }] : [];
  }).slice(0, 8);
  const recent = q ? [] : recentTrees().map(row => ({ ...row, label: row.species || row.genus }));

  function render(species = []) {
    const speciesGroup = ['Species', species.map(hit => ({
      genus: hit.genus, label: hit.name, species: hit.name, extra: hit.common_name,
    }))];
    const globalGenera = new Set(species.map(hit => hit.genus));
    const otherGenera = [...globalGenera].filter(genus => searchKey(genus).startsWith(q) &&
      !genera.some(hit => hit.genus === genus)).slice(0, 5);
    const genusGroup = ['Genera', [...genera, ...otherGenera.map(genus => ({ genus, label: genus }))]];
    const placeGroup = ['Places', places];
    const exactGenusOrFamily = otherGenera.some(genus => searchKey(genus) === q) ||
      state.genera.some(g => [g.genus, g.family].some(name => name && searchKey(name) === q));
    const groups = [['Recent trees', recent]];
    if (places.some(place => searchKey(place.label) === q)) groups.push(placeGroup);
    if (exactGenusOrFamily) groups.push(genusGroup, speciesGroup);
    else groups.push(speciesGroup, genusGroup);
    if (!groups.includes(placeGroup)) groups.push(placeGroup);
    const previous = searchOptions()[active]?.dataset;
    const previouslySelected = previous && [previous.genus, previous.species, previous.area].join('|');
    let index = 0;
    active = -1;
    list.replaceChildren(...groups.filter(([, hits]) => hits.length).map(([label, hits]) => {
      const options = hits.map(hit => {
        const selected = active < 0 && previouslySelected &&
          [hit.genus, hit.species, hit.area].join('|') === previouslySelected;
        if (selected) active = index;
        const row = el('li', {
          id: `tree-suggestion-${index++}`, role: 'option', ariaSelected: String(Boolean(selected)),
        }, hit.genus && leafIcon(hit.label),
        el(hit.genus ? 'em' : 'span', { textContent: hit.label }), hit.extra && el('small', { textContent: hit.extra }));
        if (hit.genus) row.dataset.genus = hit.genus;
        if (hit.species) row.dataset.species = hit.species;
        if (hit.area) row.dataset.area = hit.area;
        return row;
      });
      return el('li', { role: 'presentation' },
        el('span', { className: 'search-group-label', ariaHidden: 'true', textContent: tr(label) }),
        el('ul', { role: 'group', ariaLabel: tr(label) }, ...options));
    }));
    if (active >= 0) input.setAttribute('aria-activedescendant', searchOptions()[active].id);
    else input.removeAttribute('aria-activedescendant');
    if (!index && q.length >= 2) {
      list.append(el('li', { role: 'presentation', className: 'search-empty' },
        el('span', { role: 'status', textContent: tr(searchPending ? 'Searching trees…' : 'No matching trees or places.') })));
    }
    open(index > 0 || q.length >= 2);
  }

  searchPending = q.length >= 2;
  render();
  if (!searchPending) return;
  searchTimer = setTimeout(async () => {
    let hits = [];
    try {
      hits = await api('search?' + new URLSearchParams({ q: query.trim().slice(0, 100), lang }));
    } catch { /* Local results still work when the species search is unavailable. */ }
    if (revision !== searchRevision || document.activeElement !== input) return;
    searchPending = false;
    render(hits);
    if (confirmRevision === revision) searchChoice(searchOptions()[0]?.dataset);
  }, 160);
}

function open(on) {
  list.hidden = $('backdrop').hidden = !on;
  $('genus-close').hidden = !on && !input.value;
  input.ariaExpanded = String(on);
  if (!on) input.removeAttribute('aria-activedescendant');
}

function dismiss() {
  ++searchRevision;
  open(false);
  input.value = state.mode === 'view' ? '' : state.solo || state.genus;
  input.blur();
}
function choose(genus, solo = null, frame = true) {
  revealMap();
  if (frame) stopFollow();
  if (state.square) {
    state.square = null;
    message(null);
  }
  ++searchRevision;
  open(false);
  if (solo) $('in-view').checked = false;
  else if (state.mode === 'view' && !frame) $('in-view').checked = true;
  state.solo = null;
  input.value = solo || genus;
  input.blur();
  state.genus = genus;
  unpin();
  setMode('genus');
  return load({ frame, solo });
}

input.onfocus = () => { input.select(); suggest(''); };
input.oninput = e => { if (!e.isComposing) suggest(); };
input.oncompositionend = () => suggest();
input.onblur = () => setTimeout(() => {
  if (document.activeElement !== input) {
    open(false);
    input.value = state.mode === 'view' ? '' : state.solo || state.genus;
    $('genus-close').hidden = true;
  }
}, 150);
// Keep focus through pointer selection so blur cannot hide the options first.
list.onpointerdown = $('backdrop').onpointerdown = $('genus-close').onpointerdown = e => e.preventDefault();
$('backdrop').onclick = dismiss;
$('genus-close').onclick = () => { if (!input.value) { dismiss(); return; } input.value = ''; input.focus(); suggest(); };
input.onclick = () => { if (list.hidden) input.onfocus(); };
list.onclick = e => {
  const option = e.target.closest('[role="option"]');
  if (option) searchChoice(option.dataset);
};
input.onkeydown = e => {
  if (e.isComposing) return;
  const items = searchOptions();
  if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
    e.preventDefault();
    if (!items.length) return;
    const next = e.key === 'ArrowDown' ? active + 1 : active < 0 ? items.length - 1 : active - 1;
    active = (next + items.length) % items.length;
    items.forEach((item, i) => { item.ariaSelected = String(i === active); });
    input.setAttribute('aria-activedescendant', items[active].id);
    items[active].scrollIntoView({ block: 'nearest' });
  } else if (e.key === 'Enter') {
    e.preventDefault();
    if (!items.length && searchPending) confirmRevision = searchRevision;
    else searchChoice((items[active] ?? items[0])?.dataset);
  } else if (e.key === 'Escape') {
    e.preventDefault();
    dismiss();
  }
};

async function loadGenera() {
  const area = state.area;
  const genera = await api(`genera?area=${area}`).catch(() => []);
  if (state.area === area) state.genera = genera;
}
function chooseArea(area, bounds) {
  state.area = area;
  state.square = null;
  $('in-view').checked = false;
  unpin();
  loadGenera();
  if (state.mode === 'forest' || state.mode === 'view') {
    if (state.mode === 'view') allTrees();
    map.fitBounds(bounds ?? state.areas.find(area => area.code === state.area).bbox, { padding: 18, duration: 600 });
    state.data = null; // Load this area when the genus mode is opened.
    return;
  }
  setMode('genus');
  if (bounds) map.fitBounds(bounds, { padding: 18, duration: 600 });
  load({ frame: !bounds, solo: state.solo });
}
$('in-view').onchange = () => load();
$('show-records').onchange = $('show-inventory').onchange = async () => { await mapReady; syncMap(); };

const revealMap = bindSheet({
  $, wide, height: panelHeight, setPanel,
  reframe: () => map.easeTo({ padding: framing(), duration: 200 }),
});
// The button that brings the panel back says what the map shows.
new MutationObserver(() => {
  $('restore').textContent = state.mode === 'genus' && state.solo ? state.solo : $('summary').textContent;
}).observe($('summary'), { childList: true, characterData: true, subtree: true });

wide.onchange = window.onresize = () => { showHeight(); map.setPadding(framing()); if (leafRange && measureLeaves()) syncMap(); };
$('credits-line').onclick = () => $('credits').showModal();
$('about-open').onclick = async () => {
  if (lang === 'it' && $('about').lang !== 'it') {
    const italianText = await import('./about-it.js').catch(() => null);
    if (italianText) {
      $('about-text').innerHTML = italianText.about;
      $('about').lang = 'it';
    }
  }
  $('about').showModal();
  $('about').scrollTop = 0;   // not at the first link, near its end
  listDatasets();
};

async function listDatasets() {
  const box = $('datasets'), url = state.data?.sources;
  box.replaceChildren();
  if (!url) return;
  try {
    const { datasets } = await api(url.replace('/api/v1/', ''));
    box.replaceChildren(
      el('summary', { textContent: t(`${fmt.format(datasets.length)} datasets behind ${state.data.genus} in ${state.data.area.name}`,
        `${fmt.format(datasets.length)} raccolte di dati per ${state.data.genus} (${state.data.area.name})`) }),
      el('ol', {}, ...datasets.map(d => el('li', {},
        d.doi ? el('a', { href: `https://doi.org/${d.doi}`, target: '_blank', rel: 'noopener', textContent: d.title }) : d.title,
        ` (${fmt.format(d.records)}${d.forest_inventory ? t(', forest inventory', ', inventario forestale') : ''})`))));
  } catch (e) { box.replaceChildren(el('summary', { textContent: `${t('Could not load the dataset list', 'Impossibile caricare l’elenco delle raccolte')}: ${e.message}` })); }
}

input.value = state.genus;
// The simple view comes back if it was the last one used, unless a link asks for a genus.
const startSimple = !initialSpecies && !params.has('details') && (params.has('simple') || (recall('simple') === true && (last || !params.get('genus')) && !params.has('here')));
if (startSimple) { history.replaceState({ simple: true }, ''); showSimple(true); $('simple-where').textContent = tr('Finding you…'); }
try {
  state.areas = await api('areas');
  const world = state.areas.find(a => a.code === 'WORLD'), europe = state.areas.find(a => a.code === 'EUROPE');   // a public server has no world
  const countries = state.areas.filter(a => a !== world && a !== europe);
  countries.sort((a, b) => a.name.localeCompare(b.name));
  function areaOption(code, name, bounds) {
    const button = el('button', { type: 'button', textContent: name, onclick: () => {
      $('map-menu').open = false;
      $('map-menu').querySelector('summary').focus();
      chooseArea(code, bounds);
    } });
    if (!bounds) button.dataset.area = code;
    return button;
  }
  const continents = [
    ['Africa', 'Africa', [-26, -36, 57, 38]],
    ['Asia', 'Asia', [26, -11, 190, 78]],
    ['North America', 'America del Nord', [-168, 7, -52, 83]],
    ['South America', 'America del Sud', [-82, -56, -34, 13]],
    ['Oceania', 'Oceania', [110, -55, 180, 0]],
  ];
  $('country-options').replaceChildren(
    !world ? areaOption(europe.code, europe.name) : el('details', {}, el('summary', { textContent: world.name }),
      el('div', { className: 'continent-options' },
        areaOption(world.code, lang === 'it' ? 'Tutto il mondo' : 'Whole world'),
        areaOption(europe.code, europe.name),
        ...continents.map(([name, italianName, bounds]) => areaOption(world.code, lang === 'it' ? italianName : name, bounds)))),
    ...countries.map(({ code, name }) => areaOption(code, name)));
  if (!state.areas.some(a => a.code === state.area)) { state.area = 'IT'; last = null; }
  const away = disconnected();   // the map of a genus and Explore need the server; Nearby has the saved areas
  if (!away) { offlineAreas.refresh(); loadGenera(); }
  if (!away && (initialSpecies || params.has('genus'))) {
    await load({ frame: !last, solo: initialSpecies });
  } else if (!away) {
    if (!last) {
      map.fitBounds(state.areas.find(area => area.code === state.area).bbox, { duration: 0 });
      if (map.getZoom() < 5.2) map.setZoom(5.2);   // on a phone a whole country is too far out for the leaves
    }
    allTrees();
  }
  input.value = away || state.mode === 'view' ? '' : state.solo || state.genus;
  if (params.get('details')) speciesDetails.open(params.get('details'));
  else if (startSimple) openSimple();
  else if (away || params.has('here')) { setMode('place'); locate(!away); }
  else if (!initialSpecies && Array.isArray(last?.point) && last.point.every(Number.isFinite) && !params.has('genus')) { setMode('place'); lookAround(...last.point); }
} catch (e) {
  $('summary').textContent = 'Treemaps';
  message(e.message);
}
