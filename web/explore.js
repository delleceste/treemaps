import { api } from './api.js';

export function bindExplore({ $, el, lang, fmt, leafIcon, bounds, active, apply, select, details, isSaved, clearCoverage }) {
  const it = lang === 'it';
  const list = $('view-list'), status = $('view-status');
  const more = $('view-more'), search = $('view-search');
  const coverage = $('view-coverage'), saved = $('view-saved'), sort = $('view-sort');
  const byName = new Intl.Collator(lang, { sensitivity: 'base' });
  if (it) {
    coverage.nextElementSibling.textContent = 'Copertura delle segnalazioni';
    saved.nextElementSibling.textContent = 'Solo salvati';
    sort.previousElementSibling.textContent = 'Ordina per';
    sort.options[0].textContent = 'Più segnalati';
    sort.options[1].textContent = 'Nome A–Z';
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

  function updateList() {
    if (active() && data) render(data);
  }
  search.addEventListener('input', updateList);
  saved.addEventListener('change', updateList);
  sort.addEventListener('change', updateList);
  coverage.addEventListener('change', refresh);

  function render(data) {
    const terms = normalized(search.value.trim()).split(/\s+/).filter(Boolean);
    const total = data.species.length;
    const filtered = terms.length || saved.checked;
    const rows = data.species.filter(tree => {
      if (saved.checked && !isSaved(tree.name) && !isSaved(tree.accepted_name)) return false;
      const names = normalized([tree.name, tree.common_name].join(' '));
      return terms.every(term => names.includes(term));
    });
    if (sort.value === 'name') rows.sort((a, b) =>
      byName.compare(a.common_name || a.name, b.common_name || b.name) || byName.compare(a.name, b.name));
    const countLabel = filtered ? fmt.format(rows.length) + ' / ' + fmt.format(total) : fmt.format(total);
    $('summary').textContent = label + ' · ' + countLabel;
    status.textContent = !data.step
      ? (it ? 'Ingrandisci per vedere le specie.' : 'Zoom in to list species.')
      : !total
        ? (it ? 'Nessuna segnalazione locale in questa vista.' : 'No local records in this view.')
        : !rows.length
          ? (it ? 'Nessun albero corrisponde al filtro.' : 'No trees match this filter.')
          : (it ? 'Quadrati con segnalazioni, larghi circa ' : 'Squares with records, about ') + fmt.format(Math.max(1, Math.round(data.step * 1.11))) + (it ? ' km' : ' km wide');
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
    const query = new URLSearchParams({ bbox, lang });
    if (coverage.checked) query.set('coverage', 'true');
    const key = query.toString();
    if (previous === key) return;
    stop();
    previous = key;
    clearCoverage();
    controller = new AbortController();
    const { signal } = controller;
    $('summary').textContent = label;
    data = null;
    status.textContent = it ? 'Ricerca…' : 'Looking for trees…';
    timer = setTimeout(async () => {
      try {
        const result = await api('view?' + query, { signal });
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
  return { refresh, stop, updateList, reveal: name => reveal(name) };
}
