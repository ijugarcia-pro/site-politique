import { test } from 'node:test';
import assert from 'node:assert/strict';
import { coupe, espaces, extraits, lienLoi, parPosition, presentation, suites, type PositionArgument } from './fiches.ts';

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

test('chaque sorte de vote se présente pour ce qu’elle est', () => {
  assert.equal(presentation(undefined, true).change, 'Ce que la loi change');
  assert.equal(presentation('loi', false).change, 'Ce que la loi aurait changé');
  assert.match(presentation('resolution', true).precision!, /n’oblige pas/);
  assert.match(presentation('amendement', false).change, /aurait changé/);
  assert.match(presentation('amendement', true).precision!, /ce seul point/);
});

test('la suite du texte est dite, sans laisser croire que tout s’applique', () => {
  const jour = (iso: string) => iso;
  const conseil = { date: '2026-08-14', conclusion: 'Non conforme', partielle: true, reserve: false, lien: 'https://c' };
  const loi = { date: '2026-08-24', numero: '2026-813', lien: 'https://l' };
  assert.deepEqual(suites(null, jour), []);
  const [c, l] = suites({ conseil, loi, relu: false }, jour);
  assert.match(c!.texte, /écarté une partie du texte/);
  assert.match(l!.texte, /loi n° 2026-813 du 2026-08-24\.$/);
  assert.match(suites({ conseil, loi: null, relu: false }, jour)[0]!.texte, /tout ou partie/);
  assert.match(suites({ conseil: { ...conseil, partielle: false, reserve: true }, loi: null, relu: false }, jour)[0]!.texte, /conforme à la Constitution, en précisant/);
  assert.match(suites({ conseil: null, loi, relu: true }, jour)[0]!.texte, /peut être différente/);
});

test('espaces insécables et adresse', () => {
  assert.equal(espaces('« Oui » : 20 % ?'), '«\u00a0Oui\u00a0»\u00a0: 20\u00a0%\u202f?');
  assert.equal(lienLoi({ numero: 10502 }), '/lois/10502/');
});

test('le même nombre d’éléments visibles pour chaque camp, jamais un seul caché', () => {
  assert.deepEqual(coupe([1, 2, 3, 4]), { vus: [1, 2, 3, 4], reste: [] });
  assert.deepEqual(coupe([1, 2, 3, 4, 5]), { vus: [1, 2, 3], reste: [4, 5] });
});
