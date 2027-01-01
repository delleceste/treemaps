import { api } from './api.js';

const it = {
  'Show map': 'Mostra sulla mappa',
  'Save species': 'Salva specie',
  'Remove saved species': 'Rimuovi dalle specie salvate',
  'Copy link': 'Copia link',
  'Close': 'Chiudi',
  'Species link': 'Link alla specie',
  'Link copied.': 'Link copiato.',
  'Copy the link from the field above.': 'Copia il link dal campo qui sopra.',
  'Loading species details…': 'Caricamento dei dati della specie…',
  'No checklist profile is available for this name.': 'Per questo nome non è disponibile una scheda del catalogo.',
  'Family': 'Famiglia',
  'Life form': 'Forma biologica',
  'tree': 'albero',
  'shrub or tree': 'arbusto o albero',
  'Also known as': 'Sinonimi',
  'Checklist': 'Catalogo',
  'Native': 'Autoctona',
  'Introduced': 'Introdotta',
  'Unlisted': 'Non presente nel catalogo per quest’area',
  'Native range': 'Areale originario',
  'Introduced range': 'Area di introduzione',
  'Mapped woods': 'Boschi cartografati',
  'hectares of mapped woods where this species is among the main trees': 'ettari di boschi cartografati in cui la specie è tra quelle principali',
  'Nearby records': 'Segnalazioni nei dintorni',
  'Squares with records': 'Quadrati con segnalazioni',
  'Share of sampled area in woods naming the species': 'Quota dell’area campionata in boschi che indicano la specie',
  'Sources and links': 'Fonti e collegamenti',
  'Recorded squares near the map centre': 'Quadrati con segnalazioni vicino al centro della mappa',
  'Search radius (km)': 'Raggio di ricerca (km)',
  'Find nearest records': 'Cerca le segnalazioni più vicine',
  'Distances are measured to the centres of mapped squares, about 1 km across.': 'Le distanze sono misurate fino al centro dei quadrati cartografati, larghi circa 1 km.',
  'Looking for recorded squares…': 'Ricerca dei quadrati con segnalazioni…',
  'No recorded squares within this radius.': 'Nessun quadrato con segnalazioni entro questo raggio.',
  'Forest survey': 'Rilievo forestale',
  'Observations': 'Osservazioni',
  'Local records could not be searched.': 'Impossibile consultare le segnalazioni locali.',
};

export function bindSpecies({ $, el, tr, fmt, percent, leafIcon, lang, area, showMap, pictures, similar,
  origin, showSquare, observe, isSaved = () => false, toggleSaved }) {
  const dialog = $('species-profile');
  const label = text => lang === 'it' ? it[text] ?? tr(text) : tr(text);
  let profile, current, generation = 0, afterClose;
  const status = text => { $('species-profile-status').textContent = text; };

  function nearestPanel(name) {
    if (!origin || !showSquare) return null;
    const mine = generation;
    const distance = new Intl.NumberFormat(lang, { maximumFractionDigits: 1 });
    const radius = el('select', {}, ...[25, 100, 250].map(km => el('option', {
      value: String(km), textContent: km, selected: km === 100,
    })));
    const message = el('p', { role: 'status' });
    const results = el('ol', { className: 'species-squares' });
    const find = el('button', { type: 'button', textContent: label('Find nearest records'), onclick: async () => {
      find.disabled = radius.disabled = true;
      results.replaceChildren();
      message.textContent = label('Looking for recorded squares…');
      try {
        const [lon, lat] = origin();
        const { squares } = await api('species/nearest?' + new URLSearchParams({ name, lat: lat.toFixed(4), lon: lon.toFixed(4), radius_km: radius.value }));
        if (mine !== generation || !dialog.open) return;
        message.textContent = squares.length ? '' : label('No recorded squares within this radius.');
        results.replaceChildren(...squares.map(square => el('li', {}, el('button', {
          type: 'button',
          onclick() {
            afterClose = null;
            dialog.close();
            showSquare(square);
          },
        }, el('strong', { textContent: `${distance.format(square.distance_km)} km` }),
        el('span', { textContent: [square.surveyed && label('Forest survey'),
          square.records && `${label('Observations')} ${fmt.format(square.records)}`].filter(Boolean).join(' · ') }),
        el('small', { textContent: `${square.lat.toFixed(2)}, ${square.lon.toFixed(2)}` })))));
      } catch {
        if (mine === generation && dialog.open) message.textContent = label('Local records could not be searched.');
      } finally {
        find.disabled = radius.disabled = false;
      }
    } });
    radius.onchange = () => { results.replaceChildren(); message.textContent = ''; };
    return el('section', { className: 'species-nearest' },
      el('h3', { textContent: label('Recorded squares near the map centre') }),
      el('p', { textContent: label('Distances are measured to the centres of mapped squares, about 1 km across.') }),
      el('div', { className: 'species-radius' }, el('label', {}, label('Search radius (km)'), ' ', radius), find),
      message, results);
  }

  function showFacts(p, local, at) {
    const pairs = [
      ['Family', p.family],
      ['Life form', p.lifeform && label(p.lifeform)],
      ['Checklist', p.status && `${p.area.name} · ${label({ native: 'Native', introduced: 'Introduced', unlisted: 'Unlisted' }[p.status])}`],
    ];
    const facts = items => el('dl', {}, ...items.filter(([, value]) => value != null && value !== '').flatMap(([key, value]) => [
      el('dt', { textContent: label(key) }), el('dd', { textContent: value }),
    ]));
    const section = (title, ...content) => el('section', {}, el('h3', { textContent: label(title) }), ...content);
    const listNames = new Intl.ListFormat(lang);
    const regional = local?.species?.find(s => [s.name, s.accepted_name].some(name => name === p.name || name === p.requested_name));
    const link = (text, href) => el('a', { textContent: text, href, target: '_blank', rel: 'noopener noreferrer' });
    $('species-profile-content').replaceChildren(...[
      similar ? el('button', { type: 'button', className: 'similar-open', textContent: tr('Similar trees'), onclick: () => similar(p.name, at) }) : '',
      pictures ? pictures(p.name) : '',
      facts(pairs),
      p.synonyms.length ? el('details', {}, el('summary', { textContent: label('Also known as') }),
        el('p', { textContent: listNames.format(p.synonyms) })) : null,
      regional ? section('Nearby records',
        el('p', { textContent: `${fmt.format(local.radius_km)} km · ${local.area.name}` }),
        facts([
          ['Squares with records', local.squares ? `${fmt.format(regional.squares)} / ${fmt.format(local.squares)}` : null],
          ['Share of sampled area in woods naming the species', regional.woods_share ? percent.format(regional.woods_share) : null],
        ])) : null,
      p.native_in.length ? section('Native range', el('p', { textContent: listNames.format(p.native_in) })) : null,
      p.introduced_in?.length ? section('Introduced range', el('p', { textContent: listNames.format(p.introduced_in) })) : null,
      p.mapped_woods ? section('Mapped woods', el('p', { textContent:
        `${fmt.format(p.mapped_woods.hectares)} ${label('hectares of mapped woods where this species is among the main trees')} · ${listNames.format(p.mapped_woods.regions)}`,
      })) : null,
      nearestPanel(p.name),
      el('details', {}, el('summary', { textContent: label('Sources and links') }),
        el('ul', {}, ...p.attribution.map(s => el('li', {}, link(s.name, s.url))),
          el('li', {}, link('GBIF', 'https://www.gbif.org/species/search?q=' + encodeURIComponent(p.name))),
          el('li', {}, link('Wikipedia', `https://${lang}.wikipedia.org/w/index.php?search=${encodeURIComponent(p.name)}`)))),
    ].filter(Boolean));
  }

  function showTitle(name, common) {
    const title = el('h2', { id: 'species-title' },
      common ? el('span', { textContent: common }) : el('em', { textContent: name }));
    $('species-heading').replaceChildren(leafIcon(name), el('div', {}, title,
      common ? el('p', {}, el('em', { textContent: name })) : null));
  }

  function updateSave() {
    const button = $('species-save');
    const saved = Boolean(current && isSaved(current.name));
    button.textContent = label(saved ? 'Remove saved species' : 'Save species');
    button.setAttribute('aria-pressed', String(saved));
  }

  function address(name) {
    const url = new URL(location.href);
    name ? url.searchParams.set('details', name) : url.searchParams.delete('details');
    history.replaceState(history.state, '', url);
  }

  async function open(name, { nearby: local = null, at = local ? [local.lon, local.lat] : origin?.(), common_name = null, onClose } = {}) {
    if (!name) return;
    const mine = ++generation;
    profile = null;
    current = { name, common_name };
    afterClose = onClose;
    $('species-share-address').hidden = true;
    $('species-profile-content').replaceChildren();
    $('species-save').hidden = !toggleSaved;
    $('species-save').disabled = true;
    showTitle(name, common_name);
    updateSave();
    status(label('Loading species details…'));
    address(name);
    if (!dialog.open) dialog.showModal();
    try {
      const result = await api('species/profile?' + new URLSearchParams({ name, area: local?.area?.code ?? area() }));
      if (mine !== generation || !dialog.open) return;
      profile = result;
      current = { name: result.name, common_name: result.common_names[lang] || result.common_names.en || common_name };
      address(current.name);
      showTitle(current.name, current.common_name);
      updateSave();
      showFacts(result, local, at);
      status('');
    } catch (error) {
      if (mine === generation && dialog.open) {
        status(error.status ? label('No checklist profile is available for this name.') : error.message);
        const panel = nearestPanel(current.name);
        if (panel) $('species-profile-content').replaceChildren(panel);
      }
    } finally {
      if (mine === generation && dialog.open) $('species-save').disabled = false;
    }
  }

  $('species-show-map').textContent = label('Show map');
  $('species-profile-close').ariaLabel = label('Close');
  $('species-share').textContent = label('Copy link');
  $('species-share-address').ariaLabel = label('Species link');
  $('species-show-map').onclick = () => {
    const name = current.name;
    const profileArea = profile?.area.code ?? area();
    const genus = profile?.genus ?? name.split(' ')[0];
    afterClose = null;
    dialog.close();
    showMap(name, genus, profileArea);
  };
  $('species-save').onclick = () => { toggleSaved?.(current); updateSave(); };
  if (observe && $('species-observe')) $('species-observe').onclick = () => observe(current);
  $('species-share').onclick = async () => {
    const url = new URL(location.pathname, location.origin);
    url.search = new URLSearchParams({ area: profile?.area.code ?? area(), details: current.name });
    try {
      await navigator.clipboard.writeText(url.href);
      status(label('Link copied.'));
    } catch {
      const field = $('species-share-address');
      field.value = url.href;
      field.hidden = false;
      field.select();
      status(label('Copy the link from the field above.'));
    }
  };
  dialog.addEventListener('close', () => {
    if (dialog.open) return;
    generation++;
    address(null);
    const callback = afterClose;
    afterClose = null;
    callback?.();
  });

  return {
    open,
    restore() {
      const name = new URLSearchParams(location.search).get('details');
      if (name) open(name);
    },
  };
}
