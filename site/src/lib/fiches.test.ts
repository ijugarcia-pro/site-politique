import { test } from 'node:test';
import assert from 'node:assert/strict';
import { espaces, extraits, lienLoi, parPosition, type PositionArgument } from './fiches.ts';

const a = (position: PositionArgument, n: number) => ({ position, n });

test('les arguments se rangent par position, sans position vide', () => {
  const r = parPosition([a('abstention', 1), a('pour', 2), a('contre', 3), a('pour', 4)]);
  assert.deepEqual(r.map((p) => [p.id, p.arguments.map((x) => x.n)]),
    [['pour', [2, 4]], ['contre', [3]], ['abstention', [1]]]);
});

test('la page du vote montre un argument de chaque bord', () => {
  assert.deepEqual(extraits([a('contre', 1), a('pour', 2), a('insuffisant', 3)]).map((x) => x.n), [2, 1]);
  assert.deepEqual(extraits([a('pour', 1), a('abstention', 2), a('insuffisant', 3)]).map((x) => x.n), [1, 3]);
  assert.deepEqual(extraits([a('pour', 1)]).map((x) => x.n), [1]);
});

test('espaces insécables et adresse', () => {
  assert.equal(espaces('« Oui » : 20 % ?'), '«\u00a0Oui\u00a0»\u00a0: 20\u00a0%\u202f?');
  assert.equal(lienLoi({ numero: 10502 }), '/lois/10502/');
});
