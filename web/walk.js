import { api } from './api.js';
import { saveGuide } from './offline-guide.js';

export function parseWalk(xml) {
  const doc = new DOMParser().parseFromString(xml, 'application/xml');
  const segments = doc.querySelectorAll('trkseg');
  const routes = doc.querySelectorAll('rte');
  if (doc.querySelector('parsererror') || segments.length > 1 || (!segments.length && routes.length !== 1)) return [];
  const nodes = segments.length ? segments[0].querySelectorAll('trkpt') : routes[0].querySelectorAll('rtept');
  return [...nodes].map(p => {
    const ele = p.querySelector('ele')?.textContent.trim();
    return [Number(p.getAttribute('lon') || NaN), Number(p.getAttribute('lat') || NaN), ele ? Number(ele) : NaN];
  });
}

export function profile(points) {
  if (!points.length || points.some(p => !Number.isFinite(p[2]))) return [];
  let distance = 0;
  const rad = Math.PI / 180;
  return points.map(([x, y, height], i) => {
    const [u, v] = points[i ? i - 1 : 0];
    const h = Math.sin((y - v) * rad / 2) ** 2 +
      Math.cos(y * rad) * Math.cos(v * rad) * Math.sin((x - u) * rad / 2) ** 2;
    distance += 12742 * Math.asin(Math.sqrt(h));
    return [distance, height];
  });
}

export function bindWalk({ map, root, el, lang }) {
  const t = (en, it) => lang === 'it' ? it : en;
  const title = t('Plan a walk', 'Pianifica una passeggiata');
  const button = (textContent, onclick) => el('button', { type: 'button', textContent, onclick });
  let waiting = false;
  let points = [], drawing = false, data, selected, revision = 0;
  const status = el('p', { role: 'status' }), result = el('div');
  const draw = button(t('Draw', 'Disegna'), () => { points = []; drawing = true; reset(); });
  const undo = button(t('Undo', 'Annulla'), () => { points.pop(); reset(); });
  const clear = button(t('Clear', 'Cancella'), () => { points = []; drawing = false; reset(); });
  const load = button(t('Find trees', 'Cerca alberi'), search);
  const download = button(t('Download walk', 'Scarica percorso'), save);
  const file = el('input', { type: 'file', accept: '.gpx,application/gpx+xml', hidden: true });
  const upload = button(t('Import GPX', 'Importa GPX'), () => file.click());
  const note = t('Cells show records within 1 km of the path, measured to cell centres. Tree locations are approximate.',
    'Le celle indicano segnalazioni entro 1 km dal percorso, misurato al centro della cella. Le posizioni degli alberi sono approssimative.');
  root.append(el('summary', { textContent: title }), el('div', { className: 'chips' }, draw, undo, upload, file, clear, load, download), status, result);
  root.ontoggle = paint;

  function reset() {
    revision++;
    selected = data = null;
    result.replaceChildren();
    undo.hidden = !drawing || !points.length;
    clear.hidden = !drawing && !points.length;
    load.disabled = points.length < 2;
    download.hidden = true;
    status.textContent = drawing ? t('Tap the map to add points · ', 'Tocca la mappa per aggiungere punti · ') + points.length
      : t('Import one GPX segment with elevations for a height profile.', 'Importa un segmento GPX con quote per il profilo altimetrico.');
    paint();
  }

  file.onchange = async () => {
    const input = file.files[0];
    if (!input) return;
    file.value = '';
    const mine = ++revision;
    load.disabled = points.length < 2;
    try {
      const track = parseWalk(await input.text());
      if (mine !== revision) return;
      if (track.length < 2 || track.length > 20000 || track.some(([x, y]) => !(Math.abs(x) <= 180 && Math.abs(y) <= 85))) throw Error();
      points = track;
      drawing = false;
      reset();
      fit(points);
      await search();
    } catch {
      if (mine === revision) status.textContent = t('Choose a GPX with one track segment or route.', 'Scegli un GPX con un solo segmento o percorso.');
    }
  };

  function fit(line) {
    const x = line.map(p => p[0]), y = line.map(p => p[1]);
    map.fitBounds([Math.min(...x), Math.min(...y), Math.max(...x), Math.max(...y)], { padding: 36, maxZoom: 15 });
  }

  function paint() {
    if (!map.getStyle()?.layers) return;
    const features = [];
    function add(kind, type, coordinates) {
      features.push({ type: 'Feature', properties: { kind }, geometry: { type, coordinates } });
    }
    if (root.open && points.length) {
      const path = points.map(([x, y]) => [x, y]);
      if (path.length > 1) add('path', 'LineString', path);
      add('end', 'Point', path.at(-1));
      if (selected) {
        add('active', 'LineString', selected.line);
        for (const [x, y] of selected.cells) {
          add('cell', 'Polygon', [[[-1,-1],[1,-1],[1,1],[-1,1],[-1,-1]].map(([i,j]) => [x+i*.005,y+j*.005])]);
        }
      }
    }
    const collection = { type: 'FeatureCollection', features };
    if (map.getSource('walk')) return map.getSource('walk').setData(collection);
    if (!features.length) return;
    if (!map.isStyleLoaded()) {
      if (!waiting) map.once('idle', () => { waiting = false; paint(); });
      waiting = true;
      return;
    }
    map.addSource('walk', { type: 'geojson', data: collection });
    for (const [kind, type, paint] of [
      ['cell', 'line', { 'line-color': '#8862cb', 'line-dasharray': [3, 2], 'line-width': 2 }],
      ['path', 'line', { 'line-color': '#1167bb', 'line-width': 4 }],
      ['active', 'line', { 'line-color': '#eb551c', 'line-width': 6 }],
      ['end', 'circle', { 'circle-color': '#1167bb', 'circle-radius': 6, 'circle-stroke-width': 2, 'circle-stroke-color': 'white' }],
    ]) map.addLayer({ id: 'walk-' + kind, source: 'walk', type, filter: ['==', ['get', 'kind'], kind], paint });
  }

  function chart() {
    const samples = profile(points);
    if (!samples.length) return;
    const heights = samples.map(p => p[1]), low = Math.min(...heights), high = Math.max(...heights);
    const length = samples.at(-1)[0];
    if (!length) return;
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 360 100');
    const line = document.createElementNS(svg.namespaceURI, 'polyline');
    line.setAttribute('points', samples.map(([km, h]) => [km / length * 360, 94 - (h - low) / (high - low || 1) * 88]).join(' '));
    line.setAttribute('fill', 'none');
    line.setAttribute('stroke', 'currentColor');
    line.setAttribute('stroke-width', '2');
    svg.append(line);
    svg.onclick = e => {
      const box = svg.getBoundingClientRect();
      select(data.sections[Math.min(data.sections.length - 1, Math.floor(length * (e.clientX - box.left) / box.width))]);
    };
    result.append(el('p', { textContent: `${low}–${high} m · 0–${length.toFixed(2)} km` }), svg);
  }

  function select(section, zoom = true) {
    const svg = result.querySelector('svg');
    if (svg) {
      const length = data.sections.at(-1).end;
      let band = svg.querySelector('rect');
      if (!band) {
        band = document.createElementNS(svg.namespaceURI, 'rect');
        band.setAttribute('height', '100');
        band.setAttribute('fill', '#eb551c');
        band.setAttribute('opacity', '.25');
        svg.prepend(band);
      }
      band.setAttribute('x', 360 * section.start / length);
      band.setAttribute('width', 360 * (section.end - section.start) / length);
    }
    selected = section;
    for (const item of result.querySelectorAll('details')) item.open = item.section === section;
    paint();
    if (zoom) {
      const corners = section.cells.flatMap(([x,y]) => [[x-.005,y-.005], [x+.005,y+.005]]);
      fit([...section.line, ...corners]);
    }
  }

  async function search() {
    drawing = false;
    reset();
    const mine = revision;
    load.disabled = true;
    status.textContent = t('Looking…', 'Ricerca…');
    try {
      const response = await api('walk', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(points.map(([x, y]) => [x, y])) });
      if (mine !== revision) return;
      data = response;
      status.textContent = note;
      chart();
      for (const section of data.sections) {
        const names = [...new Set(section.cells.flatMap(c => c[2]))].sort();
        const label = `${section.start}–${section.end.toFixed(2)} km · ${names.length} ${t('species', 'specie')}`;
        const summary = el('summary', { textContent: label });
        const item = el('details', { section }, summary, el('p', { textContent: names.join(', ') }));
        summary.onclick = e => { e.preventDefault(); select(section); };
        result.append(item);
      }
      download.hidden = false;
      select(data.sections[0], false);
    } catch (e) {
      if (mine === revision) status.textContent = e.message;
    } finally {
      if (mine === revision) load.disabled = false;
    }
  }

  function save() {
    const doc = document.implementation.createHTMLDocument(title);
    doc.documentElement.lang = lang;
    const charset = el('meta');
    charset.setAttribute('charset', 'utf-8');
    doc.head.prepend(charset);
    doc.head.append(el('meta', { name: 'viewport', content: 'width=device-width' }),
      el('style', { textContent: 'body{font:1rem/1.5 system-ui;max-width:45rem;margin:auto;padding:1rem}summary{font-weight:bold}svg{width:100%}' }));
    const copy = result.cloneNode(true);
    copy.querySelector('svg rect')?.remove();
    for (const item of copy.querySelectorAll('details')) item.open = true;
    doc.body.append(el('h1', { textContent: title }), el('p', { textContent: note }), copy);
    for (const s of data.attribution) doc.body.append(el('p', {}, el('a', { href: s.url, textContent: s.name }), ' · ' + s.licences.join(', ')));
    for (const term of data.terms) doc.body.append(el('p', {}, el('a', { href: term.url, textContent: term.licence }), ' ', term.terms));
    saveGuide(doc, 'walk');
  }

  reset();
  return { paint, drawing: () => drawing && root.open, close() { root.open = false; paint(); },
    add(point) { if (!drawing || !root.open) return false; points.push(point); reset(); return true; } };
}
