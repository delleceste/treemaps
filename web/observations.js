const KEY = 'field-observations';

const it = {
  'Field observations': 'Osservazioni sul campo',
  'Add observation': 'Aggiungi osservazione',
  'Species': 'Specie',
  'Date': 'Data',
  'Notes': 'Note',
  'Use map centre': 'Usa il centro della mappa',
  'Clear location': 'Rimuovi posizione',
  'Save observation': 'Salva osservazione',
  'Cancel': 'Annulla',
  'No field observations yet.': 'Nessuna osservazione sul campo.',
  'No location set': 'Nessuna posizione impostata',
  'Edit': 'Modifica',
  'Delete': 'Elimina',
  'Delete this observation?': 'Eliminare questa osservazione?',
  'Observation saved on this device.': 'Osservazione salvata su questo dispositivo.',
  'Observation deleted.': 'Osservazione eliminata.',
  'Browser storage is unavailable.': 'La memoria del browser non è disponibile.',
  'Enter a species name.': 'Inserisci il nome della specie.',
};

function localDate(date = new Date()) {
  const part = value => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${part(date.getMonth() + 1)}-${part(date.getDate())}`;
}

export function bindObservations({ $, el, lang, mapCentre }) {
  const saved = $('saved'), editor = $('observation-editor'), addButton = $('observation-add');
  const label = text => lang === 'it' ? it[text] ?? text : text;
  const status = text => { $('observation-status').textContent = text ? label(text) : ''; };
  const dateFormat = new Intl.DateTimeFormat(lang, { dateStyle: 'medium' });
  let current = null, position = null, deleteId = null;

  if (lang === 'it') {
    $('observations-title').textContent = label('Field observations');
    for (const id of ['add', 'name-label', 'date-label', 'notes-label', 'use-centre',
      'clear-location', 'save', 'cancel', 'empty']) {
      const element = $(`observation-${id}`);
      element.textContent = label(element.textContent);
    }
  }

  function read() {
    const data = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(data) ? data.filter(row => typeof row?.id === 'string' &&
      typeof row.name === 'string' && typeof row.date === 'string') : [];
  }

  function locationText(location) {
    return location && Number.isFinite(location.lat) && Number.isFinite(location.lon)
      ? `${location.lat.toFixed(4)}°, ${location.lon.toFixed(4)}°`
      : '';
  }

  function displayDate(value) {
    const date = new Date(value + 'T12:00:00');
    return Number.isNaN(date.getTime()) ? value : dateFormat.format(date);
  }

  function updateLocation() {
    $('observation-location-value').textContent = locationText(position) || label('No location set');
    $('observation-clear-location').hidden = !position;
  }

  function action(text, onclick) {
    return el('button', { type: 'button', textContent: label(text), onclick });
  }

  function render() {
    let rows;
    try {
      rows = read();
    } catch {
      rows = [];
      status('Browser storage is unavailable.');
    }
    $('observation-empty').hidden = rows.length > 0;
    $('observation-list').replaceChildren(...rows.sort((a, b) => b.date.localeCompare(a.date)).map(row => {
      const deleting = deleteId === row.id;
      const subtitle = [displayDate(row.date), locationText(row.location)].filter(Boolean).join(' · ');
      const controls = deleting ? [
        el('span', { textContent: label('Delete this observation?') }),
        action('Cancel', () => { deleteId = null; render(); addButton.focus(); }),
        action('Delete', () => {
          try {
            localStorage.setItem(KEY, JSON.stringify(read().filter(item => item.id !== row.id)));
          } catch {
            status('Browser storage is unavailable.');
            return;
          }
          deleteId = null;
          render();
          status('Observation deleted.');
          addButton.focus();
        }),
      ] : [
        action('Edit', () => edit(row)),
        action('Delete', () => {
          deleteId = row.id;
          render();
          $('observation-list').querySelector('[data-confirming] button')?.focus();
        }),
      ];
      const actions = el('div', { className: 'observation-actions' }, ...controls);
      if (deleting) actions.dataset.confirming = '';
      return el('li', { className: 'observation-row' },
        el('h4', {}, row.common_name ? `${row.common_name} · ` : null, el('em', { textContent: row.name })),
        el('p', { className: 'observation-meta', textContent: subtitle }),
        row.notes ? el('p', { className: 'observation-notes', textContent: row.notes }) : null,
        actions);
    }));
  }

  function edit(row = null) {
    deleteId = null;
    current = row;
    position = row?.location ?? null;
    $('observation-name').value = row?.name ?? '';
    $('observation-date').value = row?.date ?? localDate();
    $('observation-notes').value = row?.notes ?? '';
    updateLocation();
    status('');
    render();
    addButton.hidden = true;
    editor.hidden = false;
    if (!saved.open) saved.showModal();
    $(row?.name ? 'observation-notes' : 'observation-name').focus();
  }

  function closeEditor() {
    current = position = null;
    editor.hidden = true;
    addButton.hidden = false;
  }

  addButton.onclick = () => edit();
  $('observation-cancel').onclick = () => { closeEditor(); status(''); addButton.focus(); };
  $('observation-use-centre').onclick = () => {
    const { lng, lat } = mapCentre();
    if (!Number.isFinite(lng) || !Number.isFinite(lat)) return;
    position = { lat: Number(lat.toFixed(4)), lon: Number(lng.toFixed(4)) };
    updateLocation();
  };
  $('observation-clear-location').onclick = () => {
    position = null;
    updateLocation();
    $('observation-use-centre').focus();
  };
  editor.onsubmit = event => {
    event.preventDefault();
    const name = $('observation-name').value.trim();
    if (!name) {
      status('Enter a species name.');
      $('observation-name').focus();
      return;
    }
    const row = {
      id: current?.id ?? String(crypto.getRandomValues(new Uint32Array(2))),
      name,
      common_name: current?.name === name ? current.common_name : null,
      date: $('observation-date').value,
      notes: $('observation-notes').value.trim(),
      location: position,
    };
    try {
      localStorage.setItem(KEY, JSON.stringify([row, ...read().filter(item => item.id !== row.id)]));
    } catch {
      status('Browser storage is unavailable.');
      return;
    }
    closeEditor();
    render();
    status('Observation saved on this device.');
    addButton.focus();
  };
  saved.addEventListener('close', () => {
    closeEditor();
    deleteId = null;
    status('');
  });
  window.addEventListener('storage', event => { if (event.key === KEY && saved.open) render(); });
  render();
  return { add: tree => edit(tree), render };
}
