// "Use without signal" in Nearby: saves the area around the pin, and lists those saved.
import { api } from './api.js';
import { keepPage, removeArea, saveArea, savedAreas } from './saved-areas.js';

// `where()`: {lat, lon} of the pin, or null. `nameAt(lat, lon)`: promises a town near there, or null. `show(area)`: opens its list.
// `styles`: the names of the background map's themes.
export function bindOfflineAreas({ root, el, lang, t, fmt, styles, where, nameAt, show }) {
  const MB = bytes => `${new Intl.NumberFormat(navigator.language, { maximumFractionDigits: 1 }).format(bytes / 1e6)} MB`;
  const day = date => new Date(`${date}T12:00`).toLocaleDateString(lang, { day: 'numeric', month: 'long', year: 'numeric' });
  const status = el('p', { role: 'status' }), list = el('ul', { className: 'saved-areas' });
  let saving = false;
  const bar = el('progress', { max: 1, hidden: true, ariaLabel: t('Saving', 'Salvataggio') });
  const save = el('button', { type: 'button', textContent: t('Save this area', 'Salva questa zona'), onclick: async () => {
    const at = where();
    saving = save.disabled = true;
    if (at) keep({ ...at, name: await nameAt(at.lat, at.lon) ?? `${fmt.format(Number(at.lat.toFixed(2)))} ${fmt.format(Number(at.lon.toFixed(2)))}` });
  } });
  root.append(el('summary', { textContent: t('Use without signal', 'Usa senza segnale') }),
    el('p', { textContent: t('Keeps on this device the trees within 10 km of the pin, with their details and comparisons, and the map with its leaves, roads and names: 15 to 60 MB, most in cities. Photos still need a connection.',
      'Conserva su questo dispositivo gli alberi entro 10 km dal segnaposto, con schede e confronti, e la mappa con foglie, strade e nomi: da 15 a 60 MB, di più in città. Le foto richiedono comunque la connessione.') }),
    save, bar, status, list);

  function why(error) {
    if (error.insecure) return t('This page cannot be kept without signal: the browser wants an HTTPS address with a certificate it trusts.',
      'Questa pagina non si può conservare: il browser vuole un indirizzo HTTPS con un certificato di cui si fida.');
    if (error.name === 'QuotaExceededError') return t('There is no room left for it on this device.', 'Su questo dispositivo non c’è più spazio.');
    return `${t('The area could not be saved.', 'Non è stato possibile salvare la zona.')} ${error.name === 'TypeError' ? t('The connection was lost.', 'La connessione si è interrotta.') : error.message}`;
  }

  async function keep(area) {
    bar.value = 0;
    saving = save.disabled = true;
    bar.hidden = false;
    status.textContent = t('Saving… keep this page open.', 'Salvataggio in corso… tieni aperta questa pagina.');
    try {
      const { map } = await saveArea(api, { ...area, lang, styles }, part => { bar.value = part; });
      status.textContent = t(`“${area.name}” is saved. Without signal, open Treemaps as usual.`, `«${area.name}» è salvata. Senza segnale, apri Treemaps come al solito.`)
        + (map ? '' : t(' Roads and place names could not be loaded: try “Update” later.', ' Strade e nomi dei luoghi non si sono potuti caricare: prova «Aggiorna» più tardi.'));
    } catch (error) { status.textContent = why(error); }
    saving = false;
    bar.hidden = true;
    sync();
  }

  function sync() {
    save.disabled = !where() || saving;
    list.replaceChildren(...savedAreas().map(area => {
      const button = (text, onclick) => el('button', { type: 'button', className: 'link', textContent: text, ariaLabel: `${text}: ${area.name}`, onclick });
      return el('li', {}, el('strong', { textContent: area.name }), el('small', { textContent: `${day(area.date)} · ${MB(area.size)}` }),
        el('span', {}, button(t('Show', 'Mostra'), () => show(area)),
          button(t('Update', 'Aggiorna'), () => { if (!saving) keep(area); }),
          button(t('Remove', 'Rimuovi'), async () => {
            await removeArea(area.id).catch(error => { status.textContent = error.message; });
            status.textContent = t(`“${area.name}” is removed.`, `«${area.name}» è stata rimossa.`);
            sync();
          })));
    }));
  }
  root.addEventListener('toggle', sync);
  sync();
  return {
    sync,
    // With a connection: the page kept for later follows the one in use.
    refresh() { if (savedAreas().length && window.caches) keepPage().catch(() => {}); },
    about: saved => t(`No connection: these are the trees saved with “${saved.name}” on ${day(saved.date)}`, `Senza connessione: ecco gli alberi salvati con «${saved.name}» il ${day(saved.date)}`)
      + (saved.km >= 0.1 ? t(`, for a point ${fmt.format(Number(saved.km.toFixed(1)))} km from here.`, `, per un punto a ${fmt.format(Number(saved.km.toFixed(1)))} km da qui.`) : '.'),
  };
}
