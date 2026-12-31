import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { keyProgress, orderClues } from '../web/clues.js';

test('choosing a clue preserves the other differences and the original order can be restored', () => {
  const parts = ['shape', 'edge', 'stalk', 'detail', 'fruit', 'flower', 'bark', 'twig', 'bud'];
  for (const sight of ['bud', 'twig', 'bark', 'fruit', 'flower']) {
    assert.deepEqual(orderClues(parts, sight).ordered, [sight, ...parts.filter(p => p !== sight)]);
  }
  assert.deepEqual(orderClues(parts, 'leaf').visible, ['shape', 'edge', 'stalk', 'detail']);
  assert.deepEqual(orderClues(parts, '').ordered, parts);
  assert.deepEqual(orderClues(['fruit'], 'bud').visible, []);
  assert.deepEqual(orderClues(['fruit'], 'bud').ordered, ['fruit']);
});

test('a fallen beech or hornbeam leaf leads to the bud check on the tree', () => {
  const beech = JSON.parse(readFileSync(new URL('../treemaps/lookalikes/Fagus.json', import.meta.url)));
  const pair = beech.similar.find(p => p.b === 'Carpinus betulus');
  const { ordered, check } = orderClues(pair.differences.map(([part]) => part), 'fallen');
  assert.equal(ordered[0], 'edge');
  assert.equal(check, 'bud');
  assert.ok(ordered.indexOf('detail') < ordered.indexOf(check));
  assert.ok(ordered.indexOf(check) < ordered.indexOf('bark'));
  const other = beech.species[pair.a].other;
  assert.deepEqual(orderClues(['edge', 'fruit', 'other'], 'fallen', other).ordered, ['edge', 'other', 'fruit']);
  assert.deepEqual(orderClues(['edge', 'other'], 'bud', other).visible, ['other']);
  assert.deepEqual(orderClues(['edge', 'other'], 'twig', 'Young shoots are hairy').visible, ['other']);
  assert.deepEqual(orderClues(['edge', 'other'], 'bud', 'Broad crown').visible, []);
});

const end = (...species) => ({ species });
const fork = (part, a, b) => ({ choices: [a, b].map((next, i) => ({ part, text: String(i), next })) });
const key = fork('shape', fork('bud', end('A'), end('B')), fork('fruit', end('B'), end('C', 'D')));

test('a later answer only narrows its own branch and previous answers can be revised', () => {
  const skipped = keyProgress(key, [null]);
  assert.deepEqual(skipped.names, ['A', 'B', 'C', 'D']);
  assert.deepEqual(skipped.scope, ['A', 'B']);
  assert.equal(skipped.trail[0].text, null);
  const next = keyProgress(key, [null, 0]);
  assert.equal(next.question.choices[0].part, 'fruit');
  assert.deepEqual(next.scope, ['B', 'C', 'D']);
  assert.deepEqual(keyProgress(key, [null, 0, 1]).names, ['A', 'C', 'D']);
  assert.deepEqual(keyProgress(key, [0, 1]).names, ['B']);
  assert.deepEqual(keyProgress(key, [1, null]).names, ['B', 'C', 'D']);
});

test('skipping every question ends with every species once, including grouped results', () => {
  const { names, question } = keyProgress(key, [null, null, null]);
  assert.equal(question, undefined);
  assert.deepEqual(names, ['A', 'B', 'C', 'D']);
});

import { flowering, nearbyFlowering } from '../web/flowering.js';

test('flowering ranges are localised, sourced and limited to covered species', () => {
  assert.equal(flowering('Fagus sylvatica', 'en').range, 'May');
  assert.equal(flowering('Carpinus betulus', 'it').range, 'maggio–giugno');
  assert.match(flowering('Carpinus betulus', 'it').url, /FVG.*id=253&/);
  assert.equal(flowering('Unknown', 'en'), null);
  const el = (tag, props, ...children) => ({ tag, props, children });
  const trees = [{ name: 'Fagus sylvatica' }, { name: 'Unknown' }];
  const trieste = { lon: 13.77, lat: 45.65 };
  assert.equal(nearbyFlowering(el, 'en', { lon: 0, lat: 51 }, trees), null);
  assert.equal(nearbyFlowering(el, 'en', trieste, []), null);
  assert.equal(nearbyFlowering(el, 'en', trieste, trees).children.length, 3);
});
