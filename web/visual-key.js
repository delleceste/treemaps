// Also embedded in the downloaded guide. Keep these functions self-contained.
export function matchTraits(traits, choices) {
  const matches = [], unknown = [], conflicts = [];
  for (const [part, value] of Object.entries(choices)) {
    if (!traits?.[part]) unknown.push(value);
    else if (traits[part] === value) matches.push(value);
    else conflicts.push(value);
  }
  if (choices.lobes && !choices.leaf && traits?.leaf && traits.leaf !== 'simple') {
    conflicts.push('simple');
  }
  return { matches, unknown, conflicts };
}

export const visualStyles = `
.visual-key [hidden], .visual-reason:empty { display: none; }
.visual-key { margin: 10px 0; font-size: 14px; }
.visual-key summary { color: var(--accent, LinkText); font-weight: 600; cursor: pointer; padding: 8px 0; }
.visual-key fieldset { display: flex; flex-wrap: wrap; gap: 5px; border: 0; min-width: 0; margin: 8px 0; padding: 0; }
.visual-key legend { padding: 0 0 4px; font-weight: 600; }
.visual-key button { flex: 1 1 72px; min-height: 42px; padding: 5px; border: 1px solid var(--line, GrayText); border-radius: 8px; background: none; color: inherit; font: inherit; cursor: pointer; }
.visual-key svg { display: block; margin: auto; width: 32px; height: 32px; fill: none; stroke: currentColor; stroke-width: 1.6; stroke-linejoin: round; stroke-linecap: round; }
.visual-key button[aria-pressed=true] { color: var(--accent, LinkText); border-color: currentColor; box-shadow: inset 0 0 0 1px currentColor; font-weight: 600; }
.visual-key p { margin: 4px 0; }
.visual-key .visual-status { font-weight: 600; }
.visual-key .visual-actions:not([hidden]) { display: flex; gap: 6px; margin-top: 6px; }
.visual-reason { display: block; width: 100%; padding: 4px; font-size: 13px; color: var(--ink-2, GrayText); }
@media print { .visual-key { display: none; } }
`;

export function visualKey(root, lang, refresh, match) {
  const t = (en, it) => lang === 'it' ? it : en;
  const groups = [
    ['leaf', t('Leaf type', 'Tipo di foglia'), [
      ['simple', t('Simple', 'Semplice'), 'M16 30V8 M16 25Q-3 17 16 2Q35 17 16 25 M16 20L10 14M16 17L22 11'],
      ['compound', t('Compound', 'Composta'), 'M16 30V10 M16 12Q9 7 16 1Q23 7 16 12 M16 18Q6 19 5 9Q14 9 16 18 M16 18Q26 19 27 9Q18 9 16 18 M16 26Q6 27 5 19Q14 19 16 26 M16 26Q26 27 27 19Q18 19 16 26'],
      ['needles', t('Needles', 'Aghi'), 'M16 30L15 25Q5 13 3 4Q11 14 15 25L16 2L17 25Q24 8 29 5Q24 18 17 25Z'],
    ]],
    ['arrangement', t('Leaves on the twig', 'Foglie sul rametto'), [
      ['opposite', t('Opposite', 'Opposte'), 'M16 30V2 M16 13Q5 14 3 4Q13 3 16 13 M16 13Q27 14 29 4Q19 3 16 13 M16 25Q5 26 3 16Q13 15 16 25 M16 25Q27 26 29 16Q19 15 16 25'],
      ['alternate', t('Alternate', 'Alterne'), 'M16 30V2 M16 11Q5 12 3 2Q13 1 16 11 M16 19Q27 20 29 10Q19 9 16 19 M16 27Q5 28 3 18Q13 17 16 27'],
    ]],
    ['lobes', t('Lobes on a simple leaf', 'Lobi di una foglia semplice'), [
      ['pointed', t('Five pointed', 'Cinque appuntiti'), 'M16 30V24L4 25L8 19L1 10L11 13L16 1L21 13L31 10L24 19L28 25L16 24'],
      ['rounded', t('Five rounded', 'Cinque arrotondati'), 'M16 30V24C4 30 1 21 9 19C-3 15 4 4 12 12C8 -1 24 -1 20 12C28 4 35 15 23 19C31 21 28 30 16 24'],
      ['unlobed', t('No lobes', 'Senza lobi'), 'M16 30V9 M16 25Q-3 17 16 2Q35 17 16 25'],
    ]],
    ['fruit', t('Fruit or cones', 'Frutti o pigne'), [
      ['winged', t('Winged', 'Alati'), 'M16 2V12Q4 9 2 26Q12 25 16 12Q20 25 30 26Q28 9 16 12 M12 14L10 17 M20 14L22 17'],
      ['nut', t('Nut', 'Noce'), 'M16 4Q-4 18 12 28H20Q36 18 16 4M7 23Q16 20 25 23M16 4V1'],
      ['acorn', t('Acorn', 'Ghianda'), 'M16 8Q16 4 20 2 M6 15Q6 5 16 8Q26 5 26 15Z M8 15Q8 25 16 29Q24 25 24 15'],
      ['cone', t('Cone', 'Pigna'), 'M16 2C8 2 2 29 16 29C30 29 24 2 16 2 M11 9L16 12L21 9M9 15L13 18L16 15L19 18L23 15M9 21L16 25L23 21'],
      ['pod', t('Pod', 'Baccello'), 'M8 2Q6 5 9 7C15 2 29 17 25 29Q8 24 9 7 M12 10L14 12M16 15L18 17M20 20L22 22'],
      ['ball', t('Spiky ball', 'Sfera spinosa'), 'M16 2V10L20 7L21 11L26 11L24 16L29 19L24 22L25 27L20 26L16 31L13 26L7 28L8 22L3 19L8 16L6 11L11 11L12 7L16 10 M12 17L14 16M18 21L20 19'],
    ]],
  ];
  const node = (tag, props = {}) => Object.assign(document.createElement(tag), props);
  const choices = {}, labels = {}, buttons = [];
  let showAll = false;
  root.className = 'visual-key';
  const form = node('details');
  form.append(node('summary', { textContent: t('Identify by sight', 'Riconosci a vista') }),
    node('p', { textContent: t('Pick what you can see. Tap again to undo. Skip anything uncertain. Check whole leaves, not individual leaflets.',
      'Scegli ciò che vedi. Tocca di nuovo per annullare. Salta gli indizi incerti. Osserva le foglie intere, non le singole foglioline.') }));
  for (const [part, title, options] of groups) {
    const group = node('fieldset');
    group.append(node('legend', { textContent: title }));
    for (const [value, label, path] of options) {
      labels[value] = label;
      const button = node('button', { type: 'button', ariaPressed: 'false', onclick() {
        if (choices[part] === value) delete choices[part];
        else choices[part] = value;
        if (part === 'leaf' && choices.leaf && choices.leaf !== 'simple') delete choices.lobes;
        if (part === 'lobes' && choices.leaf !== 'simple') delete choices.leaf;
        showAll = false;
        refresh();
      } });
      button.innerHTML = '<svg aria-hidden="true" viewBox="0 0 32 32"><path d="' + path + '"/></svg>';
      button.append(label);
      buttons.push({ button, part, value });
      group.append(button);
    }
    form.append(group);
  }
  const status = node('p', { className: 'visual-status' });
  status.setAttribute('role', 'status');
  const help = node('p', { textContent: t('These are typical traits. Trees with missing information stay in the list.',
    'I caratteri sono indicativi. Gli alberi con dati mancanti restano in elenco.') });
  const suggestion = node('p');
  const actions = node('div', { className: 'visual-actions' });
  const toggle = node('button', { type: 'button', onclick() { showAll = !showAll; refresh(); } });
  actions.append(node('button', { type: 'button', textContent: t('Clear clues', 'Azzera indizi'), onclick() {
    skipped.clear();
    for (const part of Object.keys(choices)) delete choices[part];
    showAll = false;
    refresh();
  } }), toggle);
  const skip = node('button', { type: 'button', textContent: t('Skip', 'Salta') });
  const skipped = new Set();
  root.append(form, status, suggestion, help, actions);

  return rows => {
    const active = Object.keys(choices).length > 0;
    for (const { button, part, value } of buttons) button.ariaPressed = String(choices[part] === value);
    status.hidden = actions.hidden = help.hidden = !active;
    const results = rows.map(row => ({ row, ...match(row.traits, choices) }));
    const conflicts = results.filter(r => r.conflicts.length).length;
    const complete = results.filter(r => !r.conflicts.length && !r.unknown.length).length;
    const partial = rows.length - complete - conflicts;
    status.textContent = Object.values(choices).map(v => labels[v]).join(' · ') + ' — ' +
      t(`${complete} full matches, ${partial} incomplete`, `${complete} corrispondenze complete, ${partial} incomplete`);
    toggle.hidden = !conflicts;
    toggle.textContent = showAll ? t('Hide conflicts', 'Nascondi incompatibili') : t(`Show conflicts (${conflicts})`, `Mostra incompatibili (${conflicts})`);
    // Count candidate pairs separated by a known difference. Unknowns earn no credit.
    let best = null, score = 0;
    for (const [part, title] of groups) {
      if (!active || choices[part] || skipped.has(part) ||
          (part === 'leaf' && choices.lobes) ||
          (part === 'lobes' && choices.leaf && choices.leaf !== 'simple')) continue;
      const counts = new Map();
      let known = 0, separated = 0;
      for (const r of results) {
        const value = r.row.traits?.[part];
        if (!value || r.conflicts.length) continue;
        const same = counts.get(value) ?? 0;
        separated += known++ - same;
        counts.set(value, same + 1);
      }
      if (separated > score) { best = { part, title }; score = separated; }
    }
    suggestion.hidden = !best;
    if (best) {
      suggestion.replaceChildren(t('Check next', 'Osserva ora') + ' · ' + best.title + ' ', skip);
      skip.onclick = () => { skipped.add(best.part); refresh(); };
    }
    const explanations = new Map();
    const ranked = results.filter(r => showAll || !r.conflicts.length)
      .sort((a, b) => a.conflicts.length - b.conflicts.length || b.matches.length - a.matches.length);
    for (const r of ranked) {
      const phrase = (title, values) => values.length ? title + ' · ' + values.map(v => labels[v]).join(', ') : '';
      explanations.set(r.row, [phrase(t('Matches', 'In comune'), r.matches), phrase(t('Unknown', 'Dati mancanti'), r.unknown),
        phrase(t('Conflicts', 'In contrasto'), r.conflicts)].filter(Boolean).join(' / '));
    }
    return { active, explanations, rows: ranked.map(r => r.row) };
  };
}
