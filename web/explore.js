import { api } from './api.js';

export function bindExplore({ $, el, lang, fmt, leafIcon, bounds, active, apply, select, details }) {
  const it = lang === 'it';
  const list = $('view-list'), status = $('view-status');
  const more = $('view-more');
  if (it) more.textContent = 'Mostra altri alberi';
  const label = it ? 'Alberi nella mappa' : 'Trees in view';
  $('all-trees').textContent = it ? 'Tutti gli alberi nella mappa' : 'All trees in view';
  let timer, controller, previous, reveal = () => {};

  function stop() {
    clearTimeout(timer);
    controller?.abort();
    previous = null;
  }

  function render(data) {
    const rows = data.species;
    $('summary').textContent = label + ' · ' + fmt.format(rows.length);
    status.textContent = !data.step
      ? (it ? 'Ingrandisci per vedere le specie.' : 'Zoom in to list species.')
      : !rows.length
        ? (it ? 'Nessuna segnalazione locale in questa vista.' : 'No local records in this view.')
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
    status.textContent = it ? 'Ricerca…' : 'Looking for trees…';
    timer = setTimeout(async () => {
      try {
        const data = await api('view?' + new URLSearchParams({ bbox, lang }), { signal });
        if (signal.aborted || !active()) return;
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
