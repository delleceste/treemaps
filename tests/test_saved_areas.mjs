import test from 'node:test';
import assert from 'node:assert/strict';
import { answerFrom, fromTheCentre, km, tilesOf } from '../web/saved-areas.js';

const place = (lat, lon) => ({ lat, lon, species: [{ name: `oak ${lat}` }] });
const pack = (lat, lon, name) => ({ lat, lon, name, date: '2027-01-01', radius_km: 10, areas: [{ code: 'IT' }], places: [place(lat, lon), place(lat + 0.0225, lon)],
  profiles: { 'Quercus ilex': { name: 'Quercus ilex', from: name } }, similar: { 'Quercus ilex': { place: name } } });
const packs = [pack(43.8, 11.3, 'Fiesole'), pack(46.1, 13.2, 'Udine')];

test('distances, also across the date line', () => {
  assert.ok(Math.abs(km({ lat: 43.8, lon: 11.3 }, { lat: 43.9, lon: 11.3 }) - 11.12) < 0.01);
  assert.ok(Math.abs(km({ lat: 0, lon: 179.95 }, { lat: 0, lon: -179.95 }) - 11.12) < 0.01);
});

test('the trees come from the nearest saved point, and say from which area', () => {
  const answer = answerFrom(packs, 'trees?lat=43.8200&lon=11.3000&lang=it&coverage=true');
  assert.equal(answer.lat, 43.8225);
  assert.deepEqual({ ...answer.saved, km: answer.saved.km < 0.5 }, { name: 'Fiesole', date: '2027-01-01', km: true });
  assert.equal(answerFrom(packs, 'trees?lat=46.1&lon=13.2').saved.name, 'Udine');
  assert.equal(answerFrom(packs, 'trees?lat=45.0&lon=9.0'), undefined);
  assert.equal(packs[0].places[0].saved, undefined);
});

test('details and comparisons by name; nothing for what was not saved', () => {
  assert.equal(answerFrom(packs, 'species/profile?name=Quercus+ilex&area=IT').name, 'Quercus ilex');
  assert.equal(answerFrom(packs, 'similar?name=Quercus+ilex&lat=46&lon=13&lang=it').place, 'Udine');
  for (const path of ['species/profile?name=toString', 'similar?name=Acer+rubrum&lat=46&lon=13', 'view?bbox=1,2,3,4', 'health']) assert.equal(answerFrom(packs, path), undefined);
  assert.deepEqual(answerFrom(packs, 'areas'), [{ code: 'IT' }]);
  assert.equal(answerFrom([], 'areas'), undefined);
});

test('the coarse pieces come first, then those at the centre', () => {
  const area = { lat: 43.8, lon: 11.3, radius_km: 10 }, all = tilesOf(area, 12), sorted = fromTheCentre(area, all);
  assert.deepEqual([...sorted].sort(), [...all].sort());
  assert.deepEqual(sorted.map(t => t.split('/')[0]), sorted.map(t => t.split('/')[0]).sort());
  assert.equal(sorted.find(t => t.startsWith('14/')), tilesOf({ ...area, radius_km: 0 }, 14)[0]);
});

test('the pieces of map cover the circle', () => {
  const tiles = tilesOf({ lat: 43.8, lon: 11.3, radius_km: 10 }, 12);
  assert.ok(tiles.includes('12/2176/1492') && tiles.length < 260, String(tiles.slice(0, 20)));
  assert.equal(new Set(tiles).size, tiles.length);
  assert.ok(tilesOf({ lat: 0, lon: 179.99, radius_km: 10 }, 10, 10).every(t => t.split('/')[1] < 1024));
});
