// Guida alla flora del Friuli Venezia Giulia. Inclusive months and species page.
const periods = new Map([
  ['Acer campestre', [4, 5, 'id=3038&num=2901&procedure=taxon_page']],
  ['Carpinus betulus', [5, 6, 'id=253&num=2160&procedure=taxon_page']],
  ['Castanea sativa', [5, 5, 'id=260&num=2172&procedure=taxon_page']],
  ['Corylus avellana', [3, 4, 'id=256&num=2885&procedure=taxon_page']],
  ['Fagus sylvatica', [5, 5, 'id=259&num=2174&procedure=taxon_page']],
  ['Ostrya carpinifolia', [4, 5, 'id=255&num=2162&procedure=taxon_page']],
  ['Quercus petraea', [4, 5, 'id=269&num=2187&procedure=taxon_page']],
  ['Quercus robur', [4, 5, 'id=272&procedure=taxon_page']],
  ['Robinia pseudoacacia', [5, 6, 'id=2331&num=3617&procedure=taxon_page']],
  ['Tilia cordata', [5, 6, 'id=3092&num=3482&procedure=taxon_page']],
]);

export function flowering(name, lang) {
  const period = periods.get(name);
  if (!period) return null;
  const [start, end, query] = period;
  const month = m => new Date(2000, m - 1, 1).toLocaleString(lang, { month: 'long' });
  return { start, end, range: start === end ? month(start) : month(start) + '–' + month(end),
    url: 'https://dryades.units.it/FVG/index.php?' + query };
}

const region = 'Friuli Venezia Giulia';
function reference(el, lang, period) {
  return el('a', { href: period.url, target: '_blank', rel: 'noopener noreferrer',
    textContent: period.range, title: 'Guida alla flora del Friuli Venezia Giulia' });
}

export function floweringNote(el, lang, name) {
  const period = flowering(name, lang);
  if (!period) return null;
  return el('p', { className: 'flowering' }, lang === 'it' ? 'Fioritura indicativa in ' : 'Approximate flowering in ',
    region, ' · ', reference(el, lang, period));
}

export function nearbyFlowering(el, lang, place, listed) {
  // Limit discovery to the vicinity of the region. This is not a boundary or a site forecast.
  if (place.lon < 12.3 || place.lon > 13.95 || place.lat < 45.55 || place.lat > 46.7) return null;
  const rows = listed.map(s => [s.accepted_name || s.name, s.common_name])
    .map(([name, common]) => ({ name, common, period: flowering(name, lang) }))
    .filter(row => row.period).sort((a, b) => a.period.start - b.period.start || a.name.localeCompare(b.name));
  if (!rows.length) return null;
  const it = lang === 'it', now = new Date().getMonth() + 1;
  return el('details', { className: 'flowering' },
    el('summary', { textContent: (it ? 'Fioritura' : 'Flowering') + ' · ' + region }),
    el('p', { textContent: it ? 'Solo specie con dati regionali. I periodi variano con la quota e il clima.' :
      'Only trees with regional data are shown. Timing varies with elevation and weather.' }),
    ...rows.map(({ name, common, period }) => el('p', {}, el('em', { textContent: name }), common ? ' · ' + common : '',
      el('br'), reference(el, lang, period),
      now >= period.start && now <= period.end ? (it ? ' · possibile questo mese' : ' · possible this month') : '')));
}
