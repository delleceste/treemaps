import { parks } from './parks-data.js';

const symbols = {
  conifer: 'M12 2 6 10h3l-5 5h4l-5 5h8v3h2v-3h8l-5-5h4l-5-5h3z',
  broadleaf: 'M12 2a5 5 0 0 1 4.7 3.4 5.2 5.2 0 0 1 2.8 9.4 4.7 4.7 0 0 1-6.5 2V23h-2v-6.2a4.7 4.7 0 0 1-6.5-2 5.2 5.2 0 0 1 2.8-9.4A5 5 0 0 1 12 2z',
};

export function bindParks({ map, Marker, Popup, el, lang }) {
  const italian = lang === 'it';
  const labels = italian
    ? { conifer: 'Conifere', broadleaf: 'Latifoglie' }
    : { conifer: 'Conifers', broadleaf: 'Broadleaf trees' };
  let popup;

  for (const park of parks) {
    const title = `${park.name} · ${labels[park.kind]}`;
    const button = el('button', { type: 'button', className: 'park-marker', title, ariaLabel: title });
    button.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${symbols[park.kind]}"/></svg>`;
    button.addEventListener('click', event => {
      event.stopPropagation();
      if (popup?.isOpen() && popup.getElement().dataset.park === park.name) {
        popup.remove();
        return;
      }
      popup?.remove();
      const box = el('div', { className: 'park-card' },
        el('strong', { textContent: park.name }),
        el('p', { textContent: `${park.city} · ${labels[park.kind]}` }),
        el('p', { textContent: italian ? park.description : park.descriptionEn ?? park.description }),
        el('a', { href: park.url, textContent: italian ? 'Guida ufficiale' : 'Official visitor guide',
          target: '_blank', rel: 'noopener noreferrer' }));
      popup = new Popup({ maxWidth: '275px', offset: 19 }).setLngLat(park.coordinates).setDOMContent(box).addTo(map);
      popup.getElement().dataset.park = park.name;
    });
    new Marker({ element: button }).setLngLat(park.coordinates).addTo(map);
  }
}
