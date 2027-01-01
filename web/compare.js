function bySpecies(data) {
  const species = new Map();
  for (const tree of data.species) {
    const name = tree.accepted_name ?? tree.name;
    if (!species.has(name)) species.set(name, { name, common: tree.common_name, native: tree.status === 'native' });
    else if (tree.status === 'native') species.get(name).native = true;
  }
  return species;
}

export function bindPlaceComparison({ $, el, tr, fmt, openSpecies }) {
  let first = null, current = null;
  const output = $('compare-output'), save = $('compare-save'), clear = $('compare-clear');

  function locationRow(label, data, species) {
    const coordinates = `${data.lat.toFixed(3)}, ${data.lon.toFixed(3)}`;
    const context = `${data.area.name} · ${coordinates} · ${fmt.format(data.radius_km)} km`;
    const natives = [...species.values()].filter(tree => tree.native).length;
    const counts = `${fmt.format(species.size)} ${tr('tree species')} · ${fmt.format(natives)} ${tr('listed as native')} · ${fmt.format(data.squares)} ${tr('recorded squares')}`;
    return el('p', {}, el('strong', { textContent: tr(label) }), ' · ', context, el('br'), counts);
  }

  function group(label, trees, place = current) {
    const details = el('details', {}, el('summary', { textContent: `${tr(label)} · ${fmt.format(trees.length)}` }));
    if (trees.length) {
      let choice;
      if (!place) {
        choice = el('select', { ariaLabel: tr('Compare two places') },
          el('option', { textContent: tr('First place') }), el('option', { textContent: tr('Second place') }));
        details.append(choice);
      }
      details.append(el('ul', {}, ...trees.map(({ name, common }) => el('li', {},
        el('button', { type: 'button', className: 'link', onclick: () => openSpecies(name, place ?? (choice.selectedIndex ? current : first)) },
          el('em', { textContent: name }), common ? ` · ${common}` : null)))));
    } else {
      details.append(el('p', { textContent: tr('No species in this group.') }));
    }
    return details;
  }

  function render() {
    $('place-comparison').hidden = !(current || first);
    save.disabled = !current;
    save.textContent = tr(first ? 'Replace first place' : 'Set as first place');
    clear.hidden = !first;
    if (!first) {
      output.replaceChildren(el('p', { textContent: tr('Save this search, then search another area to compare the trees listed for both places.') }));
      return;
    }
    const a = bySpecies(first);
    const firstRow = locationRow('First place', first, a);
    if (!current || (first.lat === current.lat && first.lon === current.lon && first.radius_km === current.radius_km)) {
      output.replaceChildren(firstRow, el('p', { textContent: tr('Search a second area to compare it with the first place.') }));
      return;
    }
    const b = bySpecies(current);
    const shared = [...a].filter(([name]) => b.has(name)).map(([, tree]) => tree);
    const unique = (one, other) => [...one].filter(([name]) => !other.has(name)).map(([, tree]) => tree);
    const note = current.radius_km !== first.radius_km
      ? 'The search radii differ. Select the same distance for a more comparable result.'
      : 'The search radii match. Recorded species still depend on local data coverage.';
    output.replaceChildren(
      firstRow,
      locationRow('Second place', current, b),
      el('p', { textContent: tr(note) }),
      group('Shared species', shared, null),
      group('Listed only in the first place', unique(a, b), first),
      group('Listed only in the second place', unique(b, a)),
    );
  }

  save.onclick = () => {
    if (!current) return;
    first = current;
    render();
  };
  clear.onclick = () => {
    first = null;
    render();
    if (current) save.focus();
  };
  return {
    update(data) {
      current = data;
      render();
    },
  };
}
