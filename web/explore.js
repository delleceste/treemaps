import { api } from './api.js';

export function bindExplore({ $, el, lang, fmt, leafIcon, bounds, active, apply, select, details }) {
  const it = lang === 'it';
  const list = $('view-list'), status = $('view-status');
  const more = $('view-more'), search = $('view-search');
  if (it) {
    more.textContent = 'Mostra altri alberi';
    search.placeholder = 'Filtra per nome';
    search.ariaLabel = 'Filtra gli alberi nella mappa';
  }
  const label = it ? 'Alberi nella mappa' : 'Trees in view';
  $('all-trees').textContent = it ? 'Tutti gli alberi nella mappa' : 'All trees in view';
  let timer, controller, previous, data, reveal = () => {};

  function stop() {
    clearTimeout(timer);
    controller?.abort();
    previous = null;
  }

  const normalized = text => text.normalize('NFD').replace(/\p{M}/gu, '').toLocaleLowerCase(lang);

  search.addEventListener('input', () => { if (data) render(data); });

  function render(data) {
    const terms = normalized(search.value.trim()).split(/\s+/).filter(Boolean);
    const total = data.species.length;
    const rows = terms.length ? data.species.filter(({ name, common_name }) => {
      const names = normalized([name, common_name].join(' '));
      return terms.every(term => names.includes(term));
    }) : data.species;
    const countLabel = terms.length ? fmt.format(rows.length) + ' / ' + fmt.format(total) : fmt.format(total);
    $('summary').textContent = label + ' · ' + countLabel;
    status.textContent = !data.step
      ? (it ? 'Ingrandisci per vedere le specie.' : 'Zoom in to list species.')
      : !total
        ? (it ? 'Nessuna segnalazione locale in questa vista.' : 'No local records in this view.')
        : !rows.length
          ? (it ? 'Nessun albero corrisponde al filtro.' : 'No trees match this filter.')
          : (it ? 'Celle con segnalazioni per specie' : 'Recorded cells per species') + ' · ' + fmt.format(data.step / 100) + '°';
    let count = 0;
    list.replaceChildren();
    function nextPage() {
      const page = rows.slice(count, count + 60);
      count += page.length;
      more.hidden = count >= rows.length;
      list.append(...page.map(({ name, common_name, squares }) => el('li', { treeName: name },
        el('button', { type: 'button', className: 'pick', onclick: () => select(name) },
          leafIcon(name), el('em', { textContent: name }), common_name && el('small', { textContent: common_name })),
        el('span', { className: 'counts', textContent: fmt.format(squares) }),
        el('button', { type: 'button', className: 'link', ariaLabel: (it ? 'Scheda ' : 'Details for ') + name,
          textContent: it ? 'Scheda' : 'Details', onclick: () => details(name) }))));
    }
    reveal = name => {
      const index = rows.findIndex(row => row.name === name);
      while (index >= count) nextPage();
    };
    more.onclick = nextPage;
    nextPage();
  }

  function refresh() {
    if (!active()) return;
    const bbox = bounds();
    if (previous === bbox) return;
    stop();
    previous = bbox;
    controller = new AbortController();
    const { signal } = controller;
    $('summary').textContent = label;
    data = null;
    status.textContent = it ? 'Ricerca…' : 'Looking for trees…';
    timer = setTimeout(async () => {
      try {
        const result = await api('view?' + new URLSearchParams({ bbox, lang }), { signal });
        if (signal.aborted || !active()) return;
        data = result;
        render(data);
        apply(data);
      } catch (error) {
        if (signal.aborted || !active()) return;
        previous = null;
        reveal = () => {};
        list.replaceChildren();
        more.hidden = true;
        status.textContent = error.message;
      }
    }, 300);
  }
  return { refresh, stop, reveal: name => reveal(name) };
}
