// How to tell a tree from similar ones: those on record around a place first. The answers come from /api/v1/similar.
import { api } from './api.js';

const it = {
  "Looking…": "Ricerca…",
  "Leaf": "Foglia",
  "Lobes, edge": "Lobi, margine",
  "Leaf stalk": "Picciolo",
  "Peculiar": "Particolarità",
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
  "Look at the tree and choose what fits. The questions tell apart only the trees of the genus that occur around here.": "Guarda l’albero e scegli ciò che corrisponde. Le domande distinguono solo le specie del genere presenti qui intorno.",
  "One of these, which the questions cannot tell apart:": "Una di queste, che le domande non sanno distinguere:",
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
  const PART_NAMES = { shape: 'Leaf', edge: 'Lobes, edge', stalk: 'Leaf stalk', detail: 'Peculiar', fruit: 'Fruit', flower: 'Flower', bark: 'Bark', twig: 'Twig', bud: 'Bud', habit: 'Shape', place: 'Where', other: 'Also' };
  const alike = { answer: null, steps: false, path: [] };   // path: the choices made so far, 0 or 1 each
  let alikeRequest = 0;

  async function open(name, [lon, lat]) {
    const mine = ++alikeRequest;
    Object.assign(alike, { answer: null, steps: false, path: [] });
    build();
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
    $('similar-content').replaceChildren(...(alike.steps ? stepByStep(a) : comparisons(a)), ...sourcesOf(a));
  }

  const whereabouts = (a, o) => {
    if (!a.recorded) return `${tr({ native: 'Native in', introduced: 'Introduced in' }[o.status] ?? 'Not listed for')} ${a.place}`;
    if (o.where === 'near') return `${tr('On record within')} ${a.radius_km} km (${fmt.format(o.squares)} km²)${o.status === 'native' ? '' : `, ${tr('planted or introduced')}`}`;
    return `${tr({ planted: 'Planted or introduced in', country: 'Native in', elsewhere: 'Not on record in' }[o.where])} ${a.place}${o.where === 'elsewhere' ? '' : `, ${tr('not on record nearby')}`}`;
  };

  const unchecked = o => o.checked ? null : el('p', { className: 'unchecked', textContent: tr('From general knowledge: no source was checked.') });
  const describeTree = o => el('dl', {}, ...MAIN_PARTS.filter(p => o[p]).flatMap(p => [el('dt', { textContent: tr(PART_NAMES[p]) }), el('dd', { textContent: o[p] })]));

  function versus(a, o) {
    const title = el('h3', {}, leafIcon(o.name), el('span', {}, el('em', { textContent: o.name }), o.common_name ? ` ${o.common_name}` : ''));
    const where = el('p', { className: `where ${o.status}`, textContent: whereabouts(a, o) });
    if (!o.differences) return el('li', {}, title, where, pictures(o.name, FEW), el('details', {}, el('summary', { textContent: tr('What it looks like') }), describeTree(o)), unchecked(o) ?? '');
    return el('li', {}, title, where, pictures(o.name, FEW), el('table', {},
      el('thead', {}, el('tr', {}, el('td'), el('th', { scope: 'col', textContent: short(a.name) }), el('th', { scope: 'col', textContent: short(o.name) }))),
      el('tbody', {}, ...o.differences.map(([part, one, other]) => el('tr', {}, el('th', { scope: 'row', textContent: tr(PART_NAMES[part]) }), el('td', { textContent: one }), el('td', { textContent: other }))))));
  }
  const short = name => name.replace(/^(\S)\S+/, '$1.');

  function comparisons(a) {
    const planted = $('similar-planted').checked, here = o => o.where === 'near' || (planted && o.where === 'planted');
    const alikeHere = a.others.filter(o => o.differences && here(o)), rest = a.others.filter(o => !o.differences && here(o)), away = a.others.filter(o => o.differences && !here(o));
    const list = rows => el('ul', { className: 'versus' }, ...rows.map(o => versus(a, o)));
    return [
      el('section', { className: 'self' }, pictures(a.name), describeTree(a.this), unchecked(a.this)),
      a.note && el('p', { className: 'note', textContent: a.note }),
      el('h4', { textContent: tr(alikeHere.length ? 'Easily confused with, around here' : 'No tree on record around here is easily confused with it') }), list(alikeHere),
      ...(rest.length ? [el('h4', {}, `${tr('Others around here')}: `, el('em', { textContent: a.genus })), list(rest)] : []),
      a.undescribed.length ? el('p', { className: 'note', textContent: `${tr('On record nearby, without a description')}: ${a.undescribed.join(', ')}.` }) : null,
      away.length ? el('details', {}, el('summary', { textContent: `${tr('Similar, but not expected here')} (${away.length})` }), list(away)) : null,
    ].filter(Boolean);
  }

  function stepByStep(a) {
    let at = a.keys[$('similar-planted').checked ? 'planted' : 'near'];
    if (!at) return [el('p', { textContent: tr($('similar-planted').checked ? 'Nothing to choose between: we can describe no other tree of the genus around here.' : 'Nothing to choose between: we can describe no other tree of the genus around here. Tick the box above to add planted trees.') })];
    const trail = [];
    alike.path.forEach((choice, i) => {
      const { part, text, next } = at.choices[choice];
      trail.push(el('li', {}, el('button', { type: 'button', title: tr('Change this answer'), onclick: () => { alike.path.length = i; renderSimilar(); } }, el('b', { textContent: tr(PART_NAMES[part]) }), ` ${text}`)));
      at = next;
    });
    const past = trail.length ? [el('ol', { className: 'trail' }, ...trail)] : [el('p', { className: 'note' }, tr('Look at the tree and choose what fits. The questions tell apart only the trees of the genus that occur around here.'))];
    if (at.choices) return [...past, el('div', { className: 'choices' }, ...at.choices.map(({ part, text }, i) =>
      el('button', { type: 'button', onclick: () => { alike.path.push(i); renderSimilar(); } }, el('b', { textContent: tr(PART_NAMES[part]) }), text)))];
    const found = at.species.map(name => name === a.name ? a.this : a.others.find(o => o.name === name) ?? { name, checked: true });
    const same = at.species.includes(a.name);
    return [...past, el('p', { className: 'verdict', textContent: tr(found.length > 1 ? 'One of these, which the questions cannot tell apart:' : same ? 'It fits:' : 'It is more likely:') }),
      el('ul', { className: 'versus' }, ...found.map(o => el('li', {}, el('h3', {}, leafIcon(o.name), el('span', {}, el('em', { textContent: o.name }), o.common_name ? ` ${o.common_name}` : '')), pictures(o.name, FEW), describeTree(o), unchecked(o) ?? ''))),
      el('button', { type: 'button', className: 'link', textContent: tr('Start again'), onclick: () => { alike.path = []; renderSimilar(); } })];
  }

  const sourcesOf = a => [el('details', { className: 'sources' }, el('summary', { textContent: tr('Sources') }), el('ul', {}, ...a.sources.map(s => el('li', {}, el('a', { href: s.url, target: '_blank', rel: 'noopener', textContent: s.name }))))),
    el('p', { className: 'note', textContent: tr('A help to recognise trees, written with the aid of AI: it can be wrong. Never use it to decide whether something can be eaten.') })];

  function build() {   // the page itself, once
    if ($('similar')) return;
    const compare = el('button', { id: 'similar-compare', type: 'button', textContent: tr('Compare') }), steps = el('button', { id: 'similar-steps', type: 'button', textContent: tr('Step by step') });
    const planted = el('input', { id: 'similar-planted', type: 'checkbox' }), modes = el('div', { className: 'modes' }, compare, steps);
    const dialog = el('dialog', { id: 'similar' },
      el('header', {}, el('span', { id: 'similar-leaf' }), el('div', {}, el('h2', { id: 'similar-title' }), el('p', { id: 'similar-common' })), el('form', { method: 'dialog' }, el('button', { textContent: '✕', ariaLabel: tr('Close') }))),
      modes, el('label', { className: 'switch' }, planted, tr("I'm in a park, garden or street: planted trees too")), el('div', { id: 'similar-content' }));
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
