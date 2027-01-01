import { checked, fromCopy, toCopy, toTable } from './backup.js';
import { download, fromText, keepPhotos, keptPhotos, shrink, toText } from './photos.js';

const KEY = 'field-observations', MOST = 5;   // photos of one observation
const INATURALIST = 'https://www.inaturalist.org/observations/upload';
const LICENCE_HELP = 'https://help.inaturalist.org/en/support/solutions/articles/151000175695-what-are-licenses-how-can-i-update-the-licenses-on-my-content-';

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
  'Add photos': 'Aggiungi foto',
  'Remove photo': 'Rimuovi foto',
  'Use my location': 'Usa la mia posizione',
  'Finding you…': 'Ricerca della tua posizione…',
  'You can add up to five photos.': 'Puoi aggiungere fino a cinque foto.',
  'A photo could not be opened. Try a JPEG or PNG.': 'Impossibile aprire una foto. Prova con un file JPEG o PNG.',
  'Observation saved, but this browser could not keep the photos.': 'Osservazione salvata, ma questo browser non ha potuto conservare le foto.',
  'Kept only in this browser. Save a copy now and then: clearing the browser’s data deletes them.':
    'Restano solo in questo browser. Salvane una copia ogni tanto: cancellando i dati del browser si perdono.',
  'Save a copy': 'Salva una copia',
  'Save as a table': 'Salva come tabella',
  'Load a copy': 'Carica una copia',
  'This file is not a copy of observations saved here.': 'Questo file non è una copia di osservazioni salvata da qui.',
  'The copy could not be saved.': 'Impossibile salvare la copia.',
  'Share on iNaturalist': 'Condividi su iNaturalist',
  'On iNaturalist other people check the name. You need an account there. Treemaps sends nothing: take the photos and the text with you.':
    'Su iNaturalist altre persone verificano il nome. Serve un account. Treemaps non invia nulla: porta con te le foto e il testo.',
  'There, choose the licence CC BY or CC0 for the observation. Once confirmed it goes to GBIF, where this map’s data comes from, and can appear here after a later update. With the usual licence (CC BY-NC) it cannot.':
    'Lì scegli la licenza CC BY o CC0 per l’osservazione. Una volta confermata passa a GBIF, da cui vengono i dati di questa mappa, e può comparire qui dopo un aggiornamento. Con la licenza abituale (CC BY-NC) non può.',
  'Mark planted trees as captive or cultivated.': 'Segna gli alberi piantati come «in cattività / coltivato».',
  'Save the photos': 'Salva le foto',
  'Copy the text': 'Copia il testo',
  'Text copied.': 'Testo copiato.',
  'Open iNaturalist': 'Apri iNaturalist',
  'How to choose the licence': 'Come scegliere la licenza',
  'Enlarge or reduce the photo': 'Ingrandisci o riduci la foto',
};

function localDate(date = new Date()) {
  const part = value => String(value).padStart(2, '0');
  return `${date.getFullYear()}-${part(date.getMonth() + 1)}-${part(date.getDate())}`;
}

export function bindObservations({ $, el, lang, mapCentre, whereAmI }) {
  const saved = $('saved'), editor = $('observation-editor'), addButton = $('observation-add');
  const label = text => lang === 'it' ? it[text] ?? text : text;
  const status = text => { $('observation-status').textContent = text ? label(text) : ''; };
  const dateFormat = new Intl.DateTimeFormat(lang, { dateStyle: 'medium' });
  let current = null, position = null, deleteId = null;
  let editing = 0, locating = 0;   // which form, and which question about a place, an answer belongs to
  let pictures = [];   // of the open form: { blob, url }
  let shown = [];      // addresses of the pictures in the list

  if (lang === 'it') {
    $('observations-title').textContent = label('Field observations');
    for (const id of ['add', 'name-label', 'date-label', 'notes-label', 'use-centre',
      'clear-location', 'save', 'cancel', 'empty', 'photo', 'here', 'kept', 'copy', 'table', 'load']) {
      const element = $(`observation-${id}`);
      element.textContent = label(element.textContent);
    }
  }

  function read() {
    const data = JSON.parse(localStorage.getItem(KEY) ?? '[]');
    return Array.isArray(data) ? data.map(checked).filter(Boolean) : [];
  }
  const write = rows => localStorage.setItem(KEY, JSON.stringify(rows));

  function locationText(location) {
    return location && Number.isFinite(location.lat) && Number.isFinite(location.lon)
      ? `${location.lat.toFixed(5)}°, ${location.lon.toFixed(5)}°`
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

  function renderPictures() {
    $('observation-pictures').replaceChildren(...pictures.map((picture, i) => el('figure', {}, el('img', { src: picture.url, alt: '' }),
      el('button', { type: 'button', textContent: '✕', ariaLabel: `${label('Remove photo')} ${i + 1}`, onclick: () => {
        URL.revokeObjectURL(picture.url);
        pictures.splice(i, 1);
        renderPictures();
      } }))));
    $('observation-photo').hidden = pictures.length >= MOST;
  }
  function addPictures(blobs) {
    pictures.push(...blobs.slice(0, MOST - pictures.length).map(blob => ({ blob, url: URL.createObjectURL(blob) })));
    renderPictures();
  }
  function dropPictures() {
    for (const { url } of pictures) URL.revokeObjectURL(url);
    pictures = [];
    renderPictures();
  }

  const fileName = (row, i) => `${row.name.replace(/[^\p{L}\p{N}]+/gu, '-')}-${row.date}-${i + 1}.jpg`;

  // What to take along to iNaturalist, which has no address for an observation already filled in that we know of.
  function sharing(row) {
    const link = (text, href) => el('a', { textContent: label(text), href, target: '_blank', rel: 'noopener noreferrer' });
    const said = el('p', { role: 'status' });
    const words = [row.name, row.date, row.location && `${row.location.lat}, ${row.location.lon}`, row.notes].filter(Boolean).join('\n');
    return el('details', { className: 'observation-share' }, el('summary', { textContent: label('Share on iNaturalist') }),
      el('p', { textContent: label('On iNaturalist other people check the name. You need an account there. Treemaps sends nothing: take the photos and the text with you.') }),
      el('p', { textContent: label('There, choose the licence CC BY or CC0 for the observation. Once confirmed it goes to GBIF, where this map’s data comes from, and can appear here after a later update. With the usual licence (CC BY-NC) it cannot.') }),
      el('p', { textContent: label('Mark planted trees as captive or cultivated.') }),
      el('div', { className: 'observation-actions' },
        row.photos ? action('Save the photos', async () => {
          for (const [i, blob] of (await keptPhotos(row.id).catch(() => [])).entries()) download(blob, fileName(row, i));
        }) : null,
        action('Copy the text', async () => {
          try {
            await navigator.clipboard.writeText(words);
            said.textContent = label('Text copied.');
          } catch {   // not allowed, or a page without HTTPS: show it, to copy by hand
            said.textContent = words;
          }
        }),
        link('Open iNaturalist', INATURALIST), link('How to choose the licence', LICENCE_HELP)), said);
  }

  // The pictures of the list come after it, from the browser's database.
  async function showPictures(row, box) {
    for (const [i, blob] of (await keptPhotos(row.id).catch(() => [])).entries()) {
      if (!box.isConnected) return;
      const url = URL.createObjectURL(blob);
      shown.push(url);
      box.append(el('button', { type: 'button', ariaLabel: label('Enlarge or reduce the photo'), onclick: e => e.currentTarget.classList.toggle('large') },
        el('img', { src: url, alt: `${row.name} ${i + 1}` })));
    }
  }

  function render() {
    for (const url of shown) URL.revokeObjectURL(url);
    shown = [];
    let rows;
    try {
      rows = read();
    } catch {
      rows = [];
      status('Browser storage is unavailable.');
    }
    $('observation-empty').hidden = rows.length > 0;
    $('observation-kept').hidden = $('observation-copy').hidden = $('observation-table').hidden = !rows.length;
    $('observation-list').replaceChildren(...rows.sort((a, b) => b.date.localeCompare(a.date)).map(row => {
      const deleting = deleteId === row.id;
      const subtitle = [displayDate(row.date), locationText(row.location)].filter(Boolean).join(' · ');
      const controls = deleting ? [
        el('span', { textContent: label('Delete this observation?') }),
        action('Cancel', () => { deleteId = null; render(); addButton.focus(); }),
        action('Delete', () => {
          try {
            write(read().filter(item => item.id !== row.id));
            keepPhotos(row.id, []).catch(() => {});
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
      const photos = row.photos ? el('div', { className: 'observation-photos' }) : null;
      if (photos) queueMicrotask(() => showPictures(row, photos));
      return el('li', { className: 'observation-row' },
        el('h4', {}, row.common_name ? `${row.common_name} · ` : null, el('em', { textContent: row.name })),
        el('p', { className: 'observation-meta', textContent: subtitle }),
        row.notes ? el('p', { className: 'observation-notes', textContent: row.notes }) : null,
        photos, actions, sharing(row));
    }));
  }

  // `row`: an observation to change, or the start of a new one, without id and with `photos` as blobs.
  async function edit(row = null) {
    const mine = ++editing;
    locating++;
    deleteId = null;
    current = row;
    dropPictures();
    if (Array.isArray(row?.photos)) addPictures(row.photos);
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
    if (!row?.id || !row.photos) return;
    $('observation-save').disabled = true;   // or saving now would lose them
    const kept = await keptPhotos(row.id).catch(() => []);
    if (mine !== editing) return;
    $('observation-save').disabled = false;
    addPictures(kept);
  }

  function closeEditor() {
    editing++;
    locating++;
    current = position = null;
    dropPictures();
    $('observation-save').disabled = false;
    editor.hidden = true;
    addButton.hidden = false;
  }

  addButton.onclick = () => edit();
  $('observation-cancel').onclick = () => { closeEditor(); status(''); addButton.focus(); };
  $('observation-use-centre').onclick = () => {
    const { lng, lat } = mapCentre();
    if (!Number.isFinite(lng) || !Number.isFinite(lat)) return;
    locating++;   // an answer still on its way comes too late
    position = { lat: Number(lat.toFixed(5)), lon: Number(lng.toFixed(5)) };
    updateLocation();
  };
  $('observation-here').onclick = async () => {
    const mine = ++locating;
    $('observation-location-value').textContent = label('Finding you…');
    try {
      const [lon, lat] = await whereAmI();
      if (mine !== locating) return;
      position = { lat: Number(lat.toFixed(5)), lon: Number(lon.toFixed(5)) };
      updateLocation();
    } catch (error) {
      if (mine !== locating) return;
      updateLocation();
      $('observation-location-value').replaceChildren(error.message, ...(error.link ? [' ', error.link] : []));
    }
  };
  $('observation-photo').onclick = () => $('observation-file').click();
  $('observation-file').onchange = async e => {
    const files = [...e.target.files], mine = editing, room = MOST - pictures.length;
    e.target.value = '';
    status(files.length > room ? 'You can add up to five photos.' : '');
    for (const file of files.slice(0, room)) {
      try {
        const blob = await shrink(file);
        if (editing !== mine) return;
        addPictures([blob]);
      } catch {
        status('A photo could not be opened. Try a JPEG or PNG.');
      }
    }
  };
  $('observation-clear-location').onclick = () => {
    locating++;
    position = null;
    updateLocation();
    $('observation-use-centre').focus();
  };
  editor.onsubmit = async event => {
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
      photos: pictures.length,
    };
    const blobs = pictures.map(p => p.blob), before = Number.isInteger(current?.photos) ? current.photos : 0;
    const mine = editing;
    $('observation-save').disabled = true;
    let lost = false;
    if (blobs.length || before) {
      try { await keepPhotos(row.id, blobs); } catch { lost = blobs.length > 0; row.photos = before; }   // those kept before are still there
    }
    try {
      write([row, ...read().filter(item => item.id !== row.id)]);
    } catch {
      $('observation-save').disabled = false;
      status('Browser storage is unavailable.');
      return;
    }
    navigator.storage?.persist?.().catch(() => {});   // asks the browser not to clear it by itself when space is short
    if (mine === editing) closeEditor();
    render();
    status(lost ? 'Observation saved, but this browser could not keep the photos.' : 'Observation saved on this device.');
    addButton.focus();
  };

  const today = () => localDate();
  $('observation-copy').onclick = async () => {
    try {
      const rows = [];
      for (const row of read()) rows.push({ ...row, pictures: row.photos ? await Promise.all((await keptPhotos(row.id)).map(toText)) : [] });
      download(new Blob([toCopy(rows)], { type: 'application/json' }), `treemaps-observations-${today()}.json`);
      status('');
    } catch {
      status('The copy could not be saved.');
    }
  };
  $('observation-table').onclick = () => download(new Blob([toTable(read())], { type: 'text/csv;charset=utf-8' }), `treemaps-observations-${today()}.csv`);
  $('observation-load').onclick = () => $('observation-copy-file').click();
  // Adds what is not here yet. An observation that is here stays as it is.
  $('observation-copy-file').onchange = async e => {
    const [file] = e.target.files;
    if (!file) return;
    let entries;
    try { entries = fromCopy(await file.text()); } catch { status('This file is not a copy of observations saved here.'); return; } finally { e.target.value = ''; }
    try {
      const known = new Set(read().map(row => row.id)), added = [];
      for (const { row, pictures } of entries) {
        if (known.has(row.id)) continue;
        known.add(row.id);
        if (pictures.length) await keepPhotos(row.id, pictures.map(fromText)).catch(() => { row.photos = 0; });
        added.push(row);
      }
      write([...added, ...read()]);
      render();
      const here = entries.length - added.length;
      $('observation-status').textContent = lang === 'it' ? `Osservazioni aggiunte: ${added.length}. Già presenti: ${here}.` : `Observations added: ${added.length}. Already here: ${here}.`;
    } catch {
      status('Browser storage is unavailable.');
    }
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
