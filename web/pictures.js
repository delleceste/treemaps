// Photos of a species from GBIF, fetched when they come into view. Each shows whom to credit, as CC BY asks.
import { api } from './api.js';

const it = {
  'Photos': 'Foto', 'Loading photos…': 'Caricamento delle foto…', 'No photos under an open licence.': 'Nessuna foto con licenza aperta.',
  'The photos cannot be loaded now.': 'Le foto non si possono caricare ora.', 'All photos on GBIF': 'Tutte le foto su GBIF', 'Close': 'Chiudi',
  'Previous': 'Precedente', 'Next': 'Successiva', 'Record on GBIF': 'Segnalazione su GBIF', 'herbarium sheet': 'foglio d’erbario',
};
const answers = new Map();   // species -> promise of the answer

export function bindPictures({ el, lang }) {
  const tr = text => lang === 'it' ? it[text] ?? text : text;
  const link = (text, href) => el('a', { textContent: text, href, target: '_blank', rel: 'noopener noreferrer' });
  const countries = new Intl.DisplayNames(lang, { type: 'region' });
  let large;   // the dialog with one photo, made when first needed

  function enlarge(name, photos, at) {
    if (!large) document.body.append(large = el('dialog', { id: 'picture', onclick: e => { if (e.target === large) large.close(); } }));
    const p = photos[at], place = p.country && /^[A-Z]{2}$/.test(p.country) ? countries.of(p.country) : null;
    const step = (by, text, sign) => el('button', { type: 'button', textContent: sign, ariaLabel: tr(text), disabled: !photos[at + by], onclick: () => enlarge(name, photos, at + by) });
    large.replaceChildren(
      el('img', { src: p.large, alt: name, referrerPolicy: 'no-referrer' }),
      el('p', {}, el('em', { textContent: name }), ` · © ${p.creator}, `, link(p.licence, p.licence_url), place ? ` · ${place}` : '', p.herbarium ? ` · ${tr('herbarium sheet')}` : '', ' · ', link(tr('Record on GBIF'), p.page)),
      el('div', {}, step(-1, 'Previous', '‹'), el('button', { type: 'button', textContent: tr('Close'), onclick: () => large.close() }), step(1, 'Next', '›')));
    if (!large.open) large.showModal();
  }

  // `changed` is called when the strip gets its size.
  return function pictures(name, { limit = 12, more = true, changed } = {}) {
    const box = el('div', { className: 'pictures' }, el('p', { textContent: tr('Loading photos…') }));
    const watch = new IntersectionObserver(async ([seen]) => {
      if (!seen.isIntersecting) return;
      watch.disconnect();
      const say = text => { box.replaceChildren(el('p', { textContent: tr(text) })); changed?.(); };
      try {
        if (!answers.has(name)) answers.set(name, api('pictures?' + new URLSearchParams({ name })));
        const { pictures: all, gallery } = await answers.get(name), photos = all.slice(0, limit);
        const everything = more && gallery ? link(tr('All photos on GBIF'), gallery) : null;
        if (!photos.length) { say('No photos under an open licence.'); if (everything) box.append(everything); return; }
        box.replaceChildren(el('ul', { ariaLabel: `${tr('Photos')}: ${name}` }, ...photos.map((p, i) => {
          const item = el('li', {}, el('button', { type: 'button', title: `© ${p.creator}, ${p.licence}`, onclick: () => enlarge(name, photos, i) },
            el('img', { src: p.small, alt: `${name}, ${i + 1}`, loading: 'lazy', referrerPolicy: 'no-referrer', onerror: () => item.remove() }), el('small', { textContent: `© ${p.creator}, ${p.licence}` })));
          return item;
        })), everything ?? '');
        changed?.();
      } catch {
        answers.delete(name);
        say('The photos cannot be loaded now.');
      }
    }, { rootMargin: '150px' });
    watch.observe(box);
    return box;
  };
}
