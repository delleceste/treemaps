import { api } from './api.js';

export function bindForests({ $, el, map, tr, fmt, active, syncMap, updateLegend, showCredits, openSpecies, nearby }) {
  const source = 'forest-outlines';
  let config, loading, selected, request = 0;
  const status = text => { $('forest-status').textContent = tr(text); };

  function updateControls() {
    const layer = config?.layer;
    const tooFar = layer && map.getZoom() < layer.minzoom;
    $('forest-zoom').hidden = !tooFar;
    $('forest-center').hidden = !layer || !!tooFar;
    if (active() && layer && !selected && !requesting) {
      status(tooFar ? 'Zoom in to see mapped forest outlines.' : 'Tap a shaded forest or inspect the map centre.');
    }
  }

  let requesting = false;
  function paintSelection() {
    if (map.getLayer('forest-selected')) {
      map.setFilter('forest-selected', ['==', ['get', 'wood'], selected?.id ?? -1]);
    }
  }

  function sync() {
    if (!active()) {
      if (map.getSource(source)) {
        for (const id of ['forest-selected', 'forest-edge', 'forest-fill']) map.removeLayer(id);
        map.removeSource(source);
      }
      return;
    }
    const layer = config?.layer;
    if (!layer) return;
    if (!map.getSource(source)) {
      map.addSource(source, { type: 'vector', tiles: [location.origin + layer.tiles],
        minzoom: layer.minzoom, maxzoom: layer.maxzoom });
      const below = map.getStyle().layers.find(item => item.type === 'symbol')?.id;
      const base = { source, 'source-layer': 'forests', minzoom: layer.minzoom };
      map.addLayer({ ...base, id: 'forest-fill', type: 'fill',
        paint: { 'fill-color': '#168768', 'fill-opacity': 0.35 } }, below);
      map.addLayer({ ...base, id: 'forest-edge', type: 'line',
        paint: { 'line-color': '#08785a', 'line-opacity': 0.72, 'line-width': 1 } }, below);
      map.addLayer({ ...base, id: 'forest-selected', type: 'line',
        paint: { 'line-color': '#ffbd47', 'line-width': 3 } }, below);
    }
    paintSelection();
  }

  async function enter() {
    $('summary').textContent = tr('Forests');
    if (!config) {
      status('Loading forest maps…');
      try {
        loading ??= api('forests');
        config = await loading;
      } catch {
        if (active()) status('Forest maps could not be loaded. Try opening Forests again.');
        return;
      } finally {
        loading = null;
      }
    }
    if (!active()) return;
    $('forest-coverage').hidden = !config.regions.length;
    $('forest-regions').replaceChildren(...config.regions.map(({ name, url }) =>
      el('li', {}, el('a', { textContent: name, href: url, target: '_blank', rel: 'noopener' }))));
    showCredits({ ...config, area: { name: tr('Forest maps') } });
    if (!config.layer) status('No forest maps are installed on this server.');
    else updateControls();
    syncMap();
  }

  function render(wood, point) {
    selected = wood;
    paintSelection();
    updateLegend();
    const details = $('forest-details');
    details.hidden = !wood;
    if (!wood) {
      details.replaceChildren();
      status('No forest polygon is mapped at this point. Check mapped regions or try another spot.');
      return;
    }
    status('');
    const meta = [
      wood.category && wood.category !== wood.type ? wood.category : null,
      Number.isFinite(wood.hectares) ? `${fmt.format(wood.hectares)} ha` : null,
      wood.year,
    ].filter(Boolean);
    details.replaceChildren(
      el('h3', { textContent: wood.type || tr('Mapped forest') }),
      el('p', { textContent: [wood.region, ...meta].join(' · ') }),
      el('h4', { textContent: tr('Main species in the forest map') }),
      wood.species.length ? el('ul', {}, ...wood.species.map(name => el('li', {},
        el('button', { type: 'button', className: 'link', onclick: () => openSpecies(name, wood.area) },
          el('em', { textContent: name }))))) : el('p', { textContent: tr('The source gives a forest type without naming main species.') }),
      el('button', { type: 'button', className: 'link', textContent: tr('Trees recorded nearby'), onclick: () => nearby(point) }),
      el('p', {}, el('a', { href: wood.url, target: '_blank', rel: 'noopener', textContent: wood.credit })),
    );
  }

  async function inspect(point, id) {
    if (!config?.layer || map.getZoom() < config.layer.minzoom) return;
    const mine = ++request;
    requesting = true;
    status('Looking up this forest…');
    try {
      const [lon, lat] = point;
      const wood = await api(id == null ? 'forests/at?' + new URLSearchParams({ lon: lon.toFixed(4), lat: lat.toFixed(4) }) : 'forests/' + id);
      if (active() && mine === request) render(wood, point);
    } catch {
      if (active() && mine === request) status('Could not look up this forest. Try again.');
    } finally {
      if (mine === request) requesting = false;
    }
  }

  $('forest-zoom').onclick = () => map.easeTo({ zoom: config.layer.minzoom + 0.3 });
  $('forest-center').onclick = () => inspect(map.getCenter().wrap().toArray());
  map.on('zoomend', () => { if (active()) updateControls(); });
  return {
    enter, sync,
    leave() { request++; requesting = false; },
    click(event) {
      const hit = map.getLayer('forest-fill') && map.queryRenderedFeatures(event.point, { layers: ['forest-fill'] })[0];
      inspect(event.lngLat.wrap().toArray(), hit?.properties.wood);
    },
  };
}
