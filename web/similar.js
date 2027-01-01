// How to tell a tree from similar ones: those on record around a place first. The answers come from /api/v1/similar.
import { api } from './api.js';
import { keyProgress, orderClues } from './clues.js';

const it = {
  "Checklist": "Catalogo",
  "Looking…": "Ricerca…",
  "What can you see?": "Che cosa vedi?",
  "Fruit or cones": "Frutti o pigne",
  "All clues": "Tutti gli indizi",
  "Leaves on the tree": "Foglie sull’albero",
  "Fallen leaves": "Foglie cadute",
  "Buds": "Gemme",
  "Twigs": "Rametti",
  "Flowers": "Fiori",
  "A fallen leaf may come from a neighbouring tree. Compare the leaf, then check buds, twigs or bark on the tree itself.": "Una foglia caduta può provenire da un albero vicino. Confronta la foglia, poi controlla le gemme, i rametti o la corteccia sull’albero stesso.",
  "Check on the tree": "Verifica sull’albero",
  "No comparison for this clue. Try the other differences below.": "Nessun confronto per questo indizio. Prova con le altre differenze qui sotto.",
  "I can’t tell": "Non so distinguere",
  "Other species remain possible.": "Restano possibili anche altre specie.",
  "This question only compares": "Questa domanda confronta solo",
  "Possible species": "Specie possibili",
  "Leaf": "Foglia",
  "Lobes, edge": "Lobi, margine",
  "Leaf stalk": "Picciolo",
  "Leaf detail": "Dettaglio foglia",
  "Fruit": "Frutto",
  "Flower": "Fiore",
  "Bark": "Corteccia",
  "Twig": "Rametto",
  "Bud": "Gemma",
  "Shape": "Portamento",
  "Where": "Dove",
  "Also": "Inoltre",
  "Native in": "Autoctona in",
  "Introduced in": "Introdotta in",
  "Not listed for": "Non in elenco per",
  "On record within": "Segnalata entro",
  "planted or introduced": "piantata o introdotta",
  "Planted or introduced in": "Piantata o introdotta in",
  "Not on record in": "Non segnalata in",
  "not on record nearby": "non segnalata qui vicino",
  "From general knowledge: no source was checked.": "Da conoscenze generali: nessuna fonte controllata.",
  "What it looks like": "Che aspetto ha",
  "Sources": "Fonti",
  "Start again": "Ricomincia",
  "A help to recognise trees, written with the aid of AI: it can be wrong. Never use it to decide whether something can be eaten.": "Un aiuto per riconoscere gli alberi, scritto con l’aiuto dell’IA: può sbagliare. Non usarlo mai per decidere se qualcosa si può mangiare.",
  "Easily confused with, around here": "Facile da confondere, qui intorno, con",
  "No tree on record around here is easily confused with it": "Nessun albero segnalato qui intorno le somiglia molto",
  "Others around here": "Altre qui intorno",
  "On record nearby, without a description": "Segnalate qui vicino, senza descrizione",
  "Similar, but not expected here": "Simili, ma non attese qui",
  "Nothing to choose between: we can describe no other tree of the genus around here.": "Niente da distinguere: qui intorno non c’è un’altra specie del genere che sappiamo descrivere.",
  "Nothing to choose between: we can describe no other tree of the genus around here. Tick the box above to add planted trees.": "Niente da distinguere: qui intorno non c’è un’altra specie del genere che sappiamo descrivere. Spunta la casella sopra per aggiungere gli alberi piantati.",
  "Change this answer": "Cambia questa risposta",
  "These questions cover only the genus": "Queste domande riguardano solo il genere",
  "If a clue is missing or unclear, keep both answers open.": "Se un indizio manca o non è chiaro, mantieni aperte entrambe le possibilità.",
  "The available clues leave several possibilities.": "Con gli indizi disponibili restano più possibilità.",
  "It fits:": "Corrisponde:",
  "It is more likely:": "È più probabile:",
  "Compare": "Confronta",
  "Step by step": "Passo per passo",
  "Close": "Chiudi",
  "I'm in a park, garden or street: planted trees too": "Sono in un parco, giardino o viale: anche gli alberi piantati",
};

// Gives open(species, [lon, lat]).
export function bindSimilar({ $, el, leafIcon, lang, fmt, pictures }) {
  const tr = text => lang === 'it' ? it[text] ?? text : text;
  const FEW = { limit: 4, more: false };
  const MAIN_PARTS = ['shape', 'edge', 'stalk', 'detail', 'fruit', 'flower', 'bark', 'other'];
  const PART_NAMES = { shape: 'Leaf', edge: 'Lobes, edge', stalk: 'Leaf stalk', detail: 'Leaf detail', fruit: 'Fruit', flower: 'Flower', bark: 'Bark', twig: 'Twig', bud: 'Bud', habit: 'Shape', place: 'Where', other: 'Also' };
  const alike = { answer: null, steps: false, path: [] };   // 0, 1 or null for an uncertain answer
  let alikeRequest = 0;

  async function open(name, [lon, lat]) {
    const mine = ++alikeRequest;
    Object.assign(alike, { answer: null, steps: false, path: [] });
    build();
    $('similar-sight').value = '';
    $('similar-observation').hidden = true;
    $('similar').scrollTop = 0;
    $('similar-place').textContent = '';
    $('similar-title').textContent = name;
    $('similar-leaf').replaceChildren(leafIcon(name));
    $('similar-common').textContent = '';
    $('similar-content').replaceChildren(el('p', { textContent: tr('Looking…') }));
    if (!$('similar').open) $('similar').showModal();
    try {
      const answer = await api('similar?' + new URLSearchParams({ name, lat: lat.toFixed(4), lon: lon.toFixed(4), lang }));
      if (mine !== alikeRequest) return;
      alike.answer = answer;
      $('similar-title').textContent = answer.name;
      $('similar-common').textContent = answer.this.common_name ?? '';
      $('similar-planted').checked = answer.this.status !== 'native';   // where one planted tree is, there may be others
      $('similar-place').textContent = [answer.place, lat.toFixed(3) + ', ' + lon.toFixed(3),
        answer.recorded ? answer.radius_km + ' km' : tr('Checklist')].join(' · ');
      renderSimilar();
    } catch (e) {
      if (mine === alikeRequest) $('similar-content').replaceChildren(el('p', { textContent: e.message }));
    }
  }

  function renderSimilar() {
    const a = alike.answer;
    $('similar-compare').ariaPressed = String(!alike.steps);
    $('similar-steps').ariaPressed = String(alike.steps);
    if (!a) return;
    $('similar-observation').hidden = alike.steps;
    $('similar-content').replaceChildren(...(alike.steps ? stepByStep(a) : comparisons(a)), ...sourcesOf(a));
  }

  const whereabouts = (a, o) => {
    if (!a.recorded) return `${tr({ native: 'Native in', introduced: 'Introduced in' }[o.status] ?? 'Not listed for')} ${a.place}`;
    if (o.where === 'near') return `${tr('On record within')} ${a.radius_km} km (${fmt.format(o.squares)} km²)${o.status === 'native' ? '' : `, ${tr('planted or introduced')}`}`;
    return `${tr({ planted: 'Planted or introduced in', country: 'Native in', elsewhere: 'Not on record in' }[o.where])} ${a.place}${o.where === 'elsewhere' ? '' : `, ${tr('not on record nearby')}`}`;
  };

  const unchecked = o => o.checked ? null : el('p', { className: 'unchecked', textContent: tr('From general knowledge: no source was checked.') });
  function describeTree(o) {
    const sight = $('similar-sight').value;
    const { visible, ordered } = orderClues(MAIN_PARTS.filter(p => o[p]), sight, o.other);
    return el('dl', {}, ...ordered.flatMap(p => [
      el('dt', { className: visible.includes(p) ? 'visible-clue' : '',
        textContent: tr(PART_NAMES[p === 'other' && visible.includes(p) ? sight : p]) }),
      el('dd', { textContent: o[p] }),
    ]));
  }

  function differences(a, o) {
    const sight = $('similar-sight').value;
    const rows = new Map(o.differences.map(([part, one, other]) => [part, [one, other]]));
    const { visible, ordered, check } = orderClues([...rows.keys()], sight);
    const body = el('tbody');
    for (const part of ordered) {
      if (part === check) body.append(el('tr', { className: 'cross-check' }, el('th', { colSpan: 3, textContent: tr('Check on the tree') })));
      body.append(el('tr', {}, el('th', { scope: 'row', className: visible.includes(part) ? 'visible-clue' : '', textContent: tr(PART_NAMES[part]) }),
        ...rows.get(part).map(textContent => el('td', { textContent }))));
    }
    return el('table', {},
      sight && !visible.length ? el('caption', { textContent: tr('No comparison for this clue. Try the other differences below.') }) : null,
      el('thead', {}, el('tr', {}, el('td'), el('th', { scope: 'col', textContent: short(a.name) }), el('th', { scope: 'col', textContent: short(o.name) }))),
      body);
  }

  const treeTitle = o => el('h3', {}, leafIcon(o.name), el('span', {}, el('em', { textContent: o.name }), o.common_name ? ` ${o.common_name}` : ''));

  function versus(a, o) {
    const title = treeTitle(o);
    const where = el('p', { className: `where ${o.status}`, textContent: whereabouts(a, o) });
    if (!o.differences) return el('li', {}, title, where, pictures(o.name, FEW), el('details', {}, el('summary', { textContent: tr('What it looks like') }), describeTree(o)), unchecked(o) ?? '');
    return el('li', {}, title, where, pictures(o.name, FEW), differences(a, o));
  }
  const short = name => name.replace(/^(\S)\S+/, '$1.');

  function comparisons(a) {
    const sight = $('similar-sight').value;
    const planted = $('similar-planted').checked, here = o => o.where === 'near' || (planted && o.where === 'planted');
    const alikeHere = a.others.filter(o => o.differences && here(o)), rest = a.others.filter(o => !o.differences && here(o)), away = a.others.filter(o => o.differences && !here(o));
    const list = rows => el('ul', { className: 'versus' }, ...rows.map(o => versus(a, o)));
    return [
      sight === 'fallen' && el('p', { className: 'fallen-note', textContent: tr('A fallen leaf may come from a neighbouring tree. Compare the leaf, then check buds, twigs or bark on the tree itself.') }),
      el('section', { className: 'self' }, pictures(a.name), describeTree(a.this), unchecked(a.this)),
      a.note && el('p', { className: 'note', textContent: a.note }),
      el('h4', { textContent: tr(alikeHere.length ? 'Easily confused with, around here' : 'No tree on record around here is easily confused with it') }), list(alikeHere),
      ...(rest.length ? [el('h4', {}, `${tr('Others around here')}: `, el('em', { textContent: a.genus })), list(rest)] : []),
      a.undescribed.length ? el('p', { className: 'note', textContent: `${tr('On record nearby, without a description')}: ${a.undescribed.join(', ')}.` }) : null,
      away.length ? el('details', {}, el('summary', { textContent: `${tr('Similar, but not expected here')} (${away.length})` }), list(away)) : null,
    ].filter(Boolean);
  }

  function shortlist(a, names) {
    return el('ul', { className: 'versus' }, ...names.map(name => {
      const o = name === a.name ? a.this : a.others.find(row => row.name === name);
      if (!o) return el('li', {}, treeTitle({ name }), pictures(name, FEW));  // older servers
      return el('li', {}, treeTitle(o), pictures(name, FEW), describeTree(o), unchecked(o));
    }));
  }

  function stepByStep(a) {
    const key = a.keys[$('similar-planted').checked ? 'planted' : 'near'];
    if (!key) return [el('p', { textContent: tr($('similar-planted').checked ? 'Nothing to choose between: we can describe no other tree of the genus around here.' : 'Nothing to choose between: we can describe no other tree of the genus around here. Tick the box above to add planted trees.') })];

    const { trail, question, names, scope } = keyProgress(key, alike.path);
    function update(path) {
      alike.path = path;
      renderSimilar();
      const current = $('similar-current');
      current.focus({ preventScroll: true });
      current.scrollIntoView({ block: 'nearest' });
    }
    const past = trail.length ? el('ol', { className: 'trail' }, ...trail.map(({ part, text }, i) =>
      el('li', {}, el('button', { type: 'button', title: tr('Change this answer'), onclick: () => update(alike.path.slice(0, i)) },
        el('b', { textContent: tr(PART_NAMES[part]) }), ` ${text ?? tr('I can’t tell')}`))))
      : el('p', { className: 'note' }, tr('These questions cover only the genus'), ' ', el('em', { textContent: a.genus }), '. ', tr('If a clue is missing or unclear, keep both answers open.'));
    const restart = el('button', { type: 'button', className: 'link', textContent: tr('Start again'), onclick: () => update([]) });
    if (question) {
      const choose = answer => () => update([...alike.path, answer]);
      const current = el('div', { id: 'similar-current', tabIndex: -1 },
        scope.length ? el('p', { className: 'note' }, tr('This question only compares'), ' ', el('em', { textContent: scope.map(short).join(', ') }), '. ', tr('Other species remain possible.')) : null,
        el('div', { className: 'choices' }, ...question.choices.map(({ part, text }, i) =>
          el('button', { type: 'button', onclick: choose(i) }, el('b', { textContent: tr(PART_NAMES[part]) }), text)),
          el('button', { type: 'button', className: 'unsure', textContent: tr('I can’t tell'), onclick: choose(null) })));
      if (!trail.length) return [past, current];
      const remaining = el('details', {}, el('summary', { textContent: `${tr('Possible species')} (${names.length})` }));
      remaining.ontoggle = () => {
        if (remaining.open && remaining.childElementCount === 1) remaining.append(shortlist(a, names));
      };
      return [past, current, remaining, restart];
    }
    const verdict = names.length > 1 ? 'The available clues leave several possibilities.' : names.includes(a.name) ? 'It fits:' : 'It is more likely:';
    return [past, el('p', { id: 'similar-current', tabIndex: -1, className: 'verdict', textContent: tr(verdict) }), restart, shortlist(a, names)];
  }

  const sourcesOf = a => [el('details', { className: 'sources' }, el('summary', { textContent: tr('Sources') }), el('ul', {}, ...a.sources.map(s => el('li', {}, el('a', { href: s.url, target: '_blank', rel: 'noopener', textContent: s.name }))))),
    el('p', { className: 'note', textContent: tr('A help to recognise trees, written with the aid of AI: it can be wrong. Never use it to decide whether something can be eaten.') })];

  function build() {   // the page itself, once
    if ($('similar')) return;
    const compare = el('button', { id: 'similar-compare', type: 'button', textContent: tr('Compare') }), steps = el('button', { id: 'similar-steps', type: 'button', textContent: tr('Step by step') });
    const planted = el('input', { id: 'similar-planted', type: 'checkbox' }), modes = el('div', { className: 'modes' }, compare, steps);
    const options = { '': 'All clues', leaf: 'Leaves on the tree', fallen: 'Fallen leaves', bud: 'Buds', twig: 'Twigs', bark: 'Bark', fruit: 'Fruit or cones', flower: 'Flowers' };
    const sight = el('select', { id: 'similar-sight', onchange: renderSimilar },
      ...Object.entries(options).map(([value, label]) => el('option', { value, textContent: tr(label) })));
    const dialog = el('dialog', { id: 'similar' },
      el('header', {}, el('span', { id: 'similar-leaf' }), el('div', {}, el('h2', { id: 'similar-title' }), el('p', { id: 'similar-common' })), el('form', { method: 'dialog' }, el('button', { textContent: '✕', ariaLabel: tr('Close') }))),
      el('p', { id: 'similar-place', className: 'note' }), modes, el('label', { id: 'similar-observation' }, tr('What can you see?'), sight),
      el('label', { className: 'switch' }, planted, tr("I'm in a park, garden or street: planted trees too")), el('div', { id: 'similar-content' }));
    modes.setAttribute('role', 'group');
    dialog.setAttribute('aria-labelledby', 'similar-title');
    document.body.append(dialog);
    $('similar-compare').onclick = () => { alike.steps = false; renderSimilar(); };
    $('similar-steps').onclick = () => { alike.steps = true; renderSimilar(); };
    $('similar-planted').onchange = () => { alike.path = []; renderSimilar(); };
    $('similar').onclick = e => { if (e.target === $('similar')) $('similar').close(); };   // the dark part around it
  }

  return open;
}
