import test from 'node:test';
import assert from 'node:assert/strict';
import { checked, fromCopy, toCopy, toTable } from '../web/backup.js';

const oak = { id: '12,34', name: 'Quercus robur', common_name: null, date: '2027-01-01', notes: 'By the gate', location: { lat: 45.9, lon: -13.3 }, photos: 1 };

test('a copy gives back the same observations and photos', () => {
  const [{ row, pictures }] = fromCopy(toCopy([{ ...oak, pictures: ['/9j/AAAA'] }]));
  assert.deepEqual(row, oak);
  assert.deepEqual(pictures, ['/9j/AAAA']);
});

test('other files are refused, and bad entries of a copy left out', () => {
  for (const content of ['', '{}', '[]', 'null', '{"treemaps_observations":1}', '{"treemaps_observations":2,"observations":[]}']) assert.throws(() => fromCopy(content), content);
  const bad = [null, 1, {}, { ...oak, id: 5 }, { ...oak, id: '<b>' }, { ...oak, name: ' ' }, { ...oak, date: 'today' }];
  assert.deepEqual(fromCopy(toCopy(bad)), []);
  const [{ row, pictures }] = fromCopy(toCopy([{ ...oak, location: { lat: 200, lon: 1 }, extra: 1, pictures: ['PHN2Zz4=', 7, '/9j/AAAA'] }]));
  assert.equal(row.location, null);
  assert.equal(row.extra, undefined);
  assert.equal(row.photos, 1);
  assert.deepEqual(pictures, ['/9j/AAAA']);
});

test('observations saved before photos existed stay valid', () => {
  const { photos, ...old } = oak;
  assert.equal(checked(old).photos, 0);
});

test('the table quotes text and holds no formulas, but keeps negative coordinates', () => {
  const [, line] = toTable([{ ...oak, name: '=SUM(1)', notes: 'a "b",\nc' }]).split('\r\n');
  assert.equal(line, '"\'=SUM(1)","","2027-01-01","45.9","-13.3","a ""b"",\nc","1"');
});
