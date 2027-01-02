// "Use without signal" in Nearby: saves the area around the pin, and lists those saved.
import { api } from './api.js';
import { keepPage, removeArea, saveArea, savedAreas } from './saved-areas.js';

// `where()`: {lat, lon} of the pin, or null. `nameAt(lat, lon)`: promises a town near there, or null. `show(area)`: opens its list.
// `styles`: the names of the background map's themes.
export function bindOfflineAreas({ root, save, el, lang, t, fmt, styles, where, nameAt, show }) {
  const MB = bytes => `${new Intl.NumberFormat(navigator.language, { maximumFractionDigits: 1 }).format(bytes / 1e6)} MB`;
  const day = date => new Date(`${date}T12:00`).toLocaleDateString(lang, { day: 'numeric', month: 'long', year: 'numeric' });
  const status = el('p', { role: 'status' }), list = el('ul', { className: 'saved-areas' });
  let saving = false, removing = false;
  const bar = el('progress', { max: 1, hidden: true, ariaLabel: t('Saving', 'Salvataggio') });
  save.onclick = async () => {
    const at = where();
    if (!at || saving || removing) return;
    saving = save.disabled = true;
    root.open = true;
    status.textContent = t('Preparing area…', 'Preparazione della zona…');
    sync();
    const name = await Promise.resolve().then(() => nameAt(at.lat, at.lon)).catch(() => null);
    await keep({ ...at, name: name ?? `${fmt.format(Number(at.lat.toFixed(2)))}, ${fmt.format(Number(at.lon.toFixed(2)))}` });
  };
  root.append(el('summary', { textContent: t('Use without signal', 'Usa senza segnale') }),
    el('p', { textContent: t('Save this area keeps the interactive map, trees, details and comparisons within 10 km of the selected point. It uses 15 to 60 MB, usually more in cities. Photos still need a connection.',
      'Salva questa zona conserva la mappa interattiva, gli alberi, le schede e i confronti entro 10 km dal punto scelto. Occupa da 15 a 60 MB, in genere di più in città. Le foto richiedono comunque la connessione.') }),
    bar, status, list);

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
    sync();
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
    save.disabled = !where() || saving || removing;
    list.replaceChildren(...savedAreas().map(area => {
      const button = (text, onclick, disabled = false) => el('button', { disabled, type: 'button', className: 'link', textContent: text, ariaLabel: `${text}: ${area.name}`, onclick });
      return el('li', {}, el('strong', { textContent: area.name }), el('small', { textContent: `${day(area.date)} · ${MB(area.size)}` }),
        el('span', {}, button(t('Show', 'Mostra'), () => show(area)),
          button(t('Update', 'Aggiorna'), () => keep(area), saving || removing),
          button(t('Remove', 'Rimuovi'), async () => {
            removing = true;
            sync();
            try {
              await removeArea(area.id);
              status.textContent = t(`“${area.name}” is removed.`, `«${area.name}» è stata rimossa.`);
            } catch (error) {
              status.textContent = t(`Could not finish removing “${area.name}”. ${error.message}`, `Impossibile completare la rimozione di «${area.name}». ${error.message}`);
            } finally {
              removing = false;
              sync();
            }
          }, saving || removing)));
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
