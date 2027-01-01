import { visualKey, matchTraits, visualStyles } from './visual-key.js';
import { api } from './api.js';
const styles = `
  :root { color-scheme: light dark; font-family: system-ui, sans-serif; line-height: 1.5; }
  body { max-width: 760px; margin: auto; padding: 1rem; }
  h1, h2 { line-height: 1.2; }
  input { width: min(100%, 24rem); box-sizing: border-box; padding: .65rem; font: inherit; }
  .trees { margin-top: 1rem; padding: 0; list-style: none; }
  .tree { padding: .75rem 0; border-top: 1px solid GrayText; }
  .tree:not([hidden]) { display: flex; align-items: flex-start; gap: .75rem; }
  .leaf { flex: 0 0 2.5rem; color: #387c51; }
  .leaf svg { width: 100%; max-height: 2.5rem; fill: currentColor; }
  .tree p, .tree h3 { margin: 0; overflow-wrap: anywhere; }
  .context { color: GrayText; }
  table { width: 100%; table-layout: fixed; overflow-wrap: anywhere; }
  td, th { text-align: left; vertical-align: top; padding: .3rem; border-bottom: 1px solid GrayText; }
  section { margin-top: 2rem; }
  @media print { .filter { display: none; } .tree { break-inside: avoid; } }
`;

function filterTrees(visualKey, matchTraits) {
  const search = document.querySelector('input[type="search"]');
  const rows = [...document.querySelectorAll('.tree')];
  const empty = document.querySelector('#no-matches');
  const key = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase();
  search.closest('.filter').hidden = false;
  const list = document.querySelector('.trees');
  const records = rows.map(row => ({ row, traits: JSON.parse(row.dataset.traits) }));
  const rank = visualKey(document.querySelector('#visual-key'), document.documentElement.lang, update, matchTraits);
  function update() {
    const words = key(search.value.trim()).split(/\s+/).filter(Boolean);
    const filtered = records.filter(({ row }) => words.every(word => key(row.dataset.names).includes(word)));
    const result = rank(filtered);
    for (const row of rows) row.hidden = true;
    for (const record of result.rows) {
      record.row.hidden = false;
      record.row.querySelector('.visual-reason').textContent = result.explanations.get(record);
      list.append(record.row);
    }
    empty.hidden = result.rows.length !== 0;
  }
  search.addEventListener('input', update);
  update();
}

export async function downloadFieldGuide(data, { leafIcon, lang, tr }) {
  const pairs = await api('guide-pairs?lang=' + lang, {
    method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(data.species.map(s => s.accepted_name ?? s.name)),
  });
  const it = lang === 'it';
  const title = tr('Nearby field guide');
  const doc = document.implementation.createHTMLDocument(title);
  doc.documentElement.lang = lang;
  const format = new Intl.NumberFormat(lang);
  const percent = new Intl.NumberFormat(lang, { style: 'percent' });
  const date = new Date();
  const el = (name, text) => {
    const node = doc.createElement(name);
    if (text) node.textContent = text;
    return node;
  };
  const link = (text, href) => {
    const node = el('a', text);
    if (/^https?:\/\//i.test(href ?? '')) node.href = href;
    return node;
  };

  const charset = el('meta'), viewport = el('meta');
  charset.setAttribute('charset', 'utf-8');
  viewport.name = 'viewport';
  viewport.content = 'width=device-width, initial-scale=1';
  doc.head.prepend(charset);
  doc.head.append(viewport, el('style', styles + visualStyles));

  const main = el('main');
  doc.body.append(main);
  main.append(
    el('h1', title),
    el('p', `${data.area.name} · ${format.format(data.radius_km)} km · ${format.format(data.species.length)} ${tr('tree species')}`),
    el('p', tr('Ranked by the greater of recorded-square share or estimated area where each species is a main tree in mapped woods.')),
  );
  const downloaded = el('p', `${tr('Downloaded')} ${new Intl.DateTimeFormat(lang, { dateStyle: 'medium' }).format(date)}`);
  downloaded.className = 'context';
  main.append(downloaded);

  const search = el('input');
  search.type = 'search';
  search.placeholder = tr('Filter by tree name');
  search.setAttribute('aria-label', tr('Filter trees here'));
  const filter = el('p');
  filter.className = 'filter';
  filter.hidden = true;
  filter.append(search);
  const empty = el('p', tr('No trees match these filters.'));
  empty.id = 'no-matches';
  empty.hidden = true;
  empty.setAttribute('role', 'status');
  const visual = el('div');
  visual.id = 'visual-key';
  main.append(el('h2', tr('Species')), filter, visual, empty);

  const list = el('ul');
  list.className = 'trees';
  const statuses = { native: 'Native', introduced: 'Introduced', unlisted: 'Unlisted locally', unknown: 'Checklist status unknown' };
  for (const species of data.species) {
    const row = el('li');
    row.className = 'tree';
    row.dataset.traits = JSON.stringify(species.traits ?? {});
    row.dataset.names = [species.name, species.accepted_name, species.common_name].filter(Boolean).join(' ');
    const icon = leafIcon(species.name);
    if (icon.firstElementChild) row.append(doc.importNode(icon, true));

    const about = el('div');
    const name = el('h3', species.common_name);
    if (!species.common_name) name.append(el('i', species.name));
    const reason = el('small');
    reason.className = 'visual-reason';
    about.append(name, reason);
    const taxonomy = [species.common_name && species.name,
      species.accepted_name !== species.name && species.accepted_name,
      tr(statuses[species.status] ?? statuses.unknown)].filter(Boolean);
    about.append(el('p', taxonomy.join(' · ')));
    if (species.squares) {
      const surveys = species.surveyed ? ` (${format.format(species.surveyed)} ${tr('from forest surveys')})` : '';
      about.append(el('p', `${format.format(species.squares)} / ${format.format(data.squares)} ${tr('recorded squares')}${surveys}`));
    }
    if (species.woods_share) {
      const share = species.woods_share < 0.01 ? '<' + percent.format(0.01) : percent.format(species.woods_share);
      about.append(el('p', `${share} ${tr('of the area as a main tree in mapped woods')}`));
    }
    row.append(about);
    list.append(row);
  }
  main.append(list);

  if (pairs.length) {
    main.append(el('h2', tr('Similar trees')), el('p', it
      ? 'Testi non verificati da un botanico. Alcuni confronti sono in inglese.'
      : 'These comparisons have not been reviewed by a botanist.'));
    const parts = { shape: 'Foglia', edge: 'Margine', detail: 'Dettaglio', stalk: 'Picciolo',
      fruit: 'Frutto', flower: 'Fiore', bark: 'Corteccia', twig: 'Rametto', bud: 'Gemma',
      habit: 'Portamento', place: 'Habitat' };
    for (const { a, b, differences, sources } of pairs) {
      const details = el('details'), table = el('table');
      details.append(el('summary', a + ' / ' + b), table);
      table.insertRow().append(el('th'), el('th', a), el('th', b));
      for (const [part, left, right] of differences) {
        table.insertRow().append(el('th', it ? parts[part] ?? part : part), el('td', left), el('td', right));
      }
      for (const s of sources) details.append(link(s.name, s.url), el('br'));
      main.append(details);
    }
  }

  if (data.attribution?.length || data.terms?.length) {
    const credits = el('section');
    credits.append(el('h2', tr('Sources and terms')));
    const sources = el('ul');
    for (const source of data.attribution ?? []) {
      const row = el('li');
      row.append(link(source.name, source.url),
        ` · ${[source.what, source.licences?.join(', '), source.changes].filter(Boolean).join(' · ')}`);
      sources.append(row);
    }
    const terms = el('dl');
    for (const term of data.terms ?? []) {
      const name = el('dt'), text = el('dd');
      const quote = el('q', term.terms);
      if (term.lang) quote.lang = term.lang;
      name.append(link(term.licence, term.url));
      text.append(quote);
      terms.append(name, text);
    }
    if (sources.childElementCount) credits.append(sources);
    if (terms.childElementCount) credits.append(terms);
    main.append(credits);
  }
  doc.body.append(el('script', `(${filterTrees.toString()})(${visualKey.toString()}, ${matchTraits.toString()});`));

  saveGuide(doc, 'nearby');
}

export function saveGuide(doc, kind) {
  const date = new Date();
  const file = new Blob(['<!doctype html>\n', doc.documentElement.outerHTML], { type: 'text/html;charset=utf-8' });
  const url = URL.createObjectURL(file);
  const download = document.createElement('a');
  download.href = url;
  download.download = `treemaps-${kind}-${date.toISOString().slice(0, 10)}.html`;
  document.body.append(download);
  download.click();
  download.remove();
  setTimeout(() => URL.revokeObjectURL(url), 60_000);
}
