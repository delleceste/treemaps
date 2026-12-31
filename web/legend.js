const italian = {
  'Map legend': 'Legenda',
  'Observations': 'Osservazioni',
  'Forest surveys': 'Rilievi forestali',
  'Species colours': 'Colori delle specie',
  'Other visible species': 'Altre specie visibili',
  'Woods with the selected species among the main trees': 'Boschi con la specie selezionata tra le specie principali',
  'Leaf markers for recorded species': 'Foglie delle specie segnalate',
  'Leaf size reflects local records across the map grid.': 'La dimensione delle foglie riflette le segnalazioni nella griglia locale.',
  'Larger areas are grouped at low zoom.': 'Alle scale più ampie le segnalazioni sono raggruppate.',
  'Native': 'Autoctona',
  'Introduced': 'Introdotta',
  'Other or unknown checklist status': 'Altro stato o stato sconosciuto',
  'Nearby search radius': 'Raggio di ricerca',
  'Selected recording square': 'Quadrato selezionato',
  'Recorded squares are about 1 km across. Markers show approximate recording areas.': 'I quadrati delle segnalazioni misurano circa 1 km. I simboli indicano aree approssimative.',
  'Observation dots group records within map cells.': 'I punti raggruppano le osservazioni nelle celle della mappa.',
  'Recorded square with sightings only': 'Quadrato con sole osservazioni',
  'Recorded square with a forest survey': 'Quadrato con rilievo forestale',
  'Mapped forest boundary': 'Confine del bosco cartografato',
  'Selected forest boundary': 'Confine del bosco selezionato',
  'Forest outlines are available at closer zooms.': 'Ingrandisci per vedere i contorni dei boschi.',
  'The outlines show the areas covered by installed forest maps.': 'I contorni mostrano i boschi rappresentati dalle carte forestali installate.',
  'Zoom in to see leaf markers.': 'Ingrandisci per vedere le foglie.',
};

export function bindLegend({ $, el, map, lang, context }) {
  const box = $('map-legend'), content = $('legend-content');
  const label = text => lang === 'it' ? italian[text] ?? text : text;
  const neutral = 'var(--ink-2)';
  $('legend-title').textContent = label('Map legend');

  function sync() {
    const zoom = map.getZoom();
    const layers = new Map((map.getStyle()?.layers ?? []).map(layer => [layer.id, layer]));
    const active = id => {
      const layer = layers.get(id);
      return layer && layer.layout?.visibility !== 'none' && (layer.minzoom ?? 0) <= zoom && zoom < (layer.maxzoom ?? 30);
    };
    const { mode, source, accent, statusColours, grey, nativeOnly, species = [], nearby, leafColour,
      coverage = { layer: 'record-coverage', sightings: '#257de0', survey: '#ee9b19' } } = context();
    const entries = [], notes = [];
    const key = (symbol, text, colour = neutral) => {
      const mark = el('span', { className: `legend-symbol legend-${symbol}`, ariaHidden: 'true' });
      mark.style.setProperty('--legend-colour', colour);
      return el('li', {}, mark, el('span', { textContent: label(text) }));
    };
    const leaves = active('leaves');
    const records = active('own-sightings') || [...layers.keys()].some(id => id.startsWith('records-') && active(id));
    const survey = active('own-surveys') || active('inventory');
    const coverageVisible = coverage && active(coverage.layer);
    const square = active('recorded-square');

    if (mode === 'forest') {
      if (active('forest-fill')) {
        entries.push(key('area', 'Mapped forest boundary', '#168768'));
        const selected = map.getFilter('forest-selected');
        if (typeof selected?.[2] === 'number' && selected[2] >= 0) entries.push(key('line', 'Selected forest boundary', '#ffbd47'));
        notes.push('The outlines show the areas covered by installed forest maps.');
      } else if (layers.has('forest-fill')) notes.push('Forest outlines are available at closer zooms.');
    } else {
      if (mode === 'genus') {
        if (records) entries.push(key('dot', 'Observations'));
        if (survey) entries.push(key('ring', 'Forest surveys'));
        if (active('woods')) entries.push(key('area', 'Woods with the selected species among the main trees', species[0]?.colour));
        if (leaves) entries.push(key('leaf', 'Leaf markers for recorded species'));
        if (records && source === 'live') notes.push('Observation dots group records within map cells.');
      } else if (mode === 'place' || mode === 'view') {
        if (mode === 'place' && nearby && active('place-line')) entries.push(key('ring', 'Nearby search radius', accent));
        if (leaves && leafColour) entries.push(key('leaf', 'Leaf markers for recorded species', leafColour));
        else if (leaves) {
          entries.push(key('leaf', 'Native', statusColours?.native));
          if (mode === 'view' || !nativeOnly) entries.push(key('leaf', 'Introduced', statusColours?.introduced),
            key('leaf', 'Other or unknown checklist status', grey));
        }
        if (coverageVisible) entries.push(
          key('area', 'Recorded square with sightings only', coverage.sightings),
          key('area', 'Recorded square with a forest survey', coverage.survey),
        );
      }

      if (square) entries.push(key('dash', 'Selected recording square', accent));
      if (leaves) {
        notes.push('Leaf size reflects local records across the map grid.');
        if (zoom < 10) notes.push('Larger areas are grouped at low zoom.');
      } else if (layers.has('leaves')) notes.push('Zoom in to see leaf markers.');
      const localSquares = coverageVisible || (mode === 'place' ? leaves : source === 'own' && (records || survey || leaves));
      if (localSquares || square) {
        notes.push('Recorded squares are about 1 km across. Markers show approximate recording areas.');
      }
    }

    const names = [];
    if (mode === 'genus' && (records || survey || leaves) && species.length) {
      const grouped = new Map();
      for (const item of species) {
        if (!grouped.has(item.colour)) grouped.set(item.colour, []);
        grouped.get(item.colour).push(item);
      }
      for (const [colour, group] of grouped) names.push(key('dot',
        group.length > 1 ? 'Other visible species' : group[0].name, colour));
    }
    box.hidden = !entries.length && !notes.length;
    content.replaceChildren(
      entries.length ? el('ul', { className: 'legend-keys' }, ...entries) : null,
      names.length ? el('h3', { textContent: label('Species colours') }) : null,
      names.length ? el('ul', { className: 'legend-keys legend-species' }, ...names) : null,
      notes.length ? el('p', { textContent: notes.map(label).join(' ') }) : null,
    );
  }
  map.on('zoomend', sync);
  map.on('idle', sync);
  return { sync };
}
