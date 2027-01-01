// Italian names for the places the server names in English: countries by their code, and the regions of Kew's checklist and of the forest maps.
// Names missing here are shown as they come.
const names = {
  Europe: 'Europa', World: 'Mondo', 'Map view': 'Vista della mappa',
  'Western Canada': 'Canada occidentale', 'Eastern Canada': 'Canada orientale', 'Subarctic America': 'America subartica',
  'Northeastern U.S.A.': 'Stati Uniti nordorientali', 'Northwestern U.S.A.': 'Stati Uniti nordoccidentali', 'North-Central U.S.A.': 'Stati Uniti centrosettentrionali',
  'South-Central U.S.A.': 'Stati Uniti centromeridionali', 'Southeastern U.S.A.': 'Stati Uniti sudorientali', 'Southwestern U.S.A.': 'Stati Uniti sudoccidentali',
  Mexico: 'Messico', 'Central America': 'America centrale', Caribbean: 'Caraibi', Brazil: 'Brasile',
  'Northern South America': 'Sud America settentrionale', 'Western South America': 'Sud America occidentale', 'Southern South America': 'Sud America meridionale',
  'Northern Europe': 'Europa settentrionale', 'Middle Europe': 'Europa centrale', 'Southwestern Europe': 'Europa sudoccidentale',
  'Southeastern Europe': 'Europa sudorientale', 'Eastern Europe': 'Europa orientale',
  'Northern Africa': 'Nord Africa', Macaronesia: 'Macaronesia', 'West Tropical Africa': 'Africa tropicale occidentale',
  'West-Central Tropical Africa': 'Africa tropicale centroccidentale', 'Northeast Tropical Africa': 'Africa tropicale nordorientale',
  'East Tropical Africa': 'Africa tropicale orientale', 'South Tropical Africa': 'Africa tropicale meridionale', 'Southern Africa': 'Africa meridionale',
  'Western Indian Ocean': 'Oceano Indiano occidentale', 'Middle Atlantic Ocean': 'Atlantico centrale',
  Siberia: 'Siberia', 'Russian Far East': 'Estremo Oriente russo', 'Middle Asia': 'Asia centrale', Caucasus: 'Caucaso', 'Western Asia': 'Asia occidentale',
  'Arabian Peninsula': 'Penisola arabica', China: 'Cina', Mongolia: 'Mongolia', 'Eastern Asia': 'Asia orientale', 'Indian Subcontinent': 'Subcontinente indiano',
  'Indo-China': 'Indocina', Malesia: 'Malesia', Papuasia: 'Papuasia', Australia: 'Australia', 'New Zealand': 'Nuova Zelanda',
  'Southwestern Pacific': 'Pacifico sudoccidentale', 'South-Central Pacific': 'Pacifico centromeridionale', 'Northwestern Pacific': 'Pacifico nordoccidentale', 'North-Central Pacific': 'Pacifico centrosettentrionale',
  'Subantarctic Islands': 'Isole subantartiche', 'Antarctic Continent': 'Antartide',
  Albania: 'Albania', Austria: 'Austria', Belgium: 'Belgio', Bulgaria: 'Bulgaria', Belarus: 'Bielorussia', Canada: 'Canada', Corse: 'Corsica', Cyprus: 'Cipro', Czechoslovakia: 'Cechia e Slovacchia',
  Denmark: 'Danimarca', 'East Aegean Is.': 'Isole dell’Egeo orientale', Finland: 'Finlandia', France: 'Francia', Føroyar: 'Fær Øer', Germany: 'Germania', 'Great Britain': 'Gran Bretagna', Greece: 'Grecia',
  Hungary: 'Ungheria', Iceland: 'Islanda', Ireland: 'Irlanda', Italy: 'Italia', Kriti: 'Creta', Krym: 'Crimea', Netherlands: 'Paesi Bassi', Norway: 'Norvegia', Poland: 'Polonia', Portugal: 'Portogallo', Romania: 'Romania', Russia: 'Russia',
  Slovakia: 'Slovacchia', Spain: 'Spagna', Sweden: 'Svezia', Switzerland: 'Svizzera', Turkey: 'Turchia', 'Turkey-in-Europe': 'Turchia europea', Ukraine: 'Ucraina', 'United States': 'Stati Uniti', Yugoslavia: 'ex Jugoslavia',
  'Central European Russia': 'Russia europea centrale', 'East European Russia': 'Russia europea orientale', 'North European Russia': 'Russia europea settentrionale', 'South European Russia': 'Russia europea meridionale',
  'Northwest European Russia': 'Russia europea nordoccidentale', 'North Caucasus': 'Caucaso settentrionale', Transcaucasus: 'Transcaucasia', 'West Siberia': 'Siberia occidentale',
  Algeria: 'Algeria', Egypt: 'Egitto', Libya: 'Libia', Morocco: 'Marocco', 'Canary Is.': 'Canarie', Azores: 'Azzorre', 'Lebanon-Syria': 'Libano e Siria', Palestine: 'Palestina', Japan: 'Giappone', Korea: 'Corea',
  'China South-Central': 'Cina centromeridionale', 'China North-Central': 'Cina centrosettentrionale', 'China Southeast': 'Cina sudorientale', Manchuria: 'Manciuria', 'Inner Mongolia': 'Mongolia interna',
  'West Himalaya': 'Himalaya occidentale', 'East Himalaya': 'Himalaya orientale', Philippines: 'Filippine', 'South Africa': 'Sudafrica',
  Québec: 'Québec', 'British Columbia': 'Columbia Britannica', Thüringen: 'Turingia', 'Nordrhein-Westfalen': 'Renania Settentrionale-Vestfalia',
  'NW Balkan Peninsula (former Yugoslavia)': 'penisola balcanica nordoccidentale (ex Jugoslavia)', 'Baltic States': 'Paesi baltici',
  'Czechia and Slovakia': 'Cechia e Slovacchia', 'Belgium and Luxembourg': 'Belgio e Lussemburgo', 'Ukraine and Moldova': 'Ucraina e Moldavia',
};
const countries = new Intl.DisplayNames('it', { type: 'region' });

export const placeName = name => Object.hasOwn(names, name) ? names[name] : name;

const area = a => /^[A-Z]{2}$/.test(a.code) ? { ...a, name: countries.of(a.code), english: a.name } : { ...a, name: placeName(a.name), english: a.name };

// An answer of the server, with its places in Italian. `layers` stays as it is: the page compares the names in it.
export function inItalian(body) {
  if (Array.isArray(body)) return body.map(o => o?.code && o.name && o.bbox ? area(o) : o);
  if (!body || typeof body !== 'object') return body;
  if (body.area?.name) body.area = area(body.area);
  if (body.checklist_note) body.checklist_note = placeName(body.checklist_note);
  if (body.wood?.region) body.wood.region = placeName(body.wood.region);
  if (typeof body.region === 'string') body.region = placeName(body.region);
  if (Array.isArray(body.regions)) body.regions = body.regions.map(r => r?.name ? { ...r, name: placeName(r.name) } : r);
  if (body.mapped_woods) body.mapped_woods.regions = body.mapped_woods.regions.map(placeName);
  for (const list of ['native_in', 'introduced_in', 'covers']) if (Array.isArray(body[list])) body[list] = body[list].map(placeName);
  if (Array.isArray(body.species)) for (const s of body.species) if (Array.isArray(s?.native_in)) s.native_in = s.native_in.map(placeName);
  return body;
}
