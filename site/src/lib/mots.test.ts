import assert from 'node:assert/strict';
import { test } from 'node:test';
import { MOTS, motsDe } from './mots.ts';

test('seuls les mots présents sont expliqués, une fois chacun', () => {
  const r = motsDe(['Un décret fixera la règle, puis un autre décret.', null, 'Le Conseil constitutionnel a tranché.']);
  assert.deepEqual(r.map((m) => m.mot), ['Conseil constitutionnel', 'Décret']);
  assert.deepEqual(motsDe(['Le ratio de soignants.', undefined]), []);
});

test('définitions courtes, rangées par ordre alphabétique', () => {
  assert.deepEqual(MOTS.map((m) => m.mot), MOTS.map((m) => m.mot).sort((a, b) => a.localeCompare(b, 'fr')));
  for (const m of MOTS) assert.ok(m.sens.length <= 150 && m.sens.endsWith('.'), m.mot);
});
