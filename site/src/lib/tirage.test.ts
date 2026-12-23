import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { beforeEach, test } from 'node:test';
import { accorder, dansMonOrdre, DISPUTES_QUIZ, estDispute, graine, PAR_THEME, tirerOrdre, type CarteATirer } from './tirage.ts';

const lire = (nom: string) => JSON.parse(readFileSync(new URL(`../../../data/${nom}`, import.meta.url), 'utf-8'));
const cles = new Map<string, string>();
let refuse = false;
(globalThis as { localStorage?: unknown }).localStorage = {
  getItem: (k: string) => cles.get(k) ?? null,
  setItem: (k: string, v: string) => { if (refuse) throw new Error('plein'); cles.set(k, v); },
  removeItem: (k: string) => { cles.delete(k); },
};
beforeEach(() => { refuse = false; cles.clear(); });

// Les vrais votes du site ; un vote sur trois est rendu presque unanime pour l'essai.
const cartes: CarteATirer[] = [...lire('quiz.json'), ...lire('lots.json').flatMap((l: { cartes: unknown[] }) => l.cartes)]
  .map((c: { uid: string; theme: string }, i: number) => ({ uid: c.uid, theme: c.theme,
    decompte: i % 3 === 2 ? { pour: 500, contre: 10 } : { pour: 300, contre: 200 } }));
const parUid = new Map(cartes.map((c) => [c.uid, c]));

test('un vote disputé : au moins 20 % des voix dans le camp perdant', () => {
  assert.equal(estDispute({ decompte: { pour: 80, contre: 20 } }), true);
  assert.equal(estDispute({ decompte: { pour: 81, contre: 19 } }), false);
  assert.equal(estDispute({ decompte: { pour: 0, contre: 0 } }), false);
});

test('le tirage : tous les votes une fois, un quiz disputé et varié', () => {
  for (let k = 0; k < 200; k += 1) {
    const ordre = tirerOrdre(cartes, 10);
    assert.deepEqual([...ordre].sort(), cartes.map((c) => c.uid).sort());
    const quiz = ordre.slice(0, 10).map((u) => parUid.get(u)!);
    assert.ok(quiz.filter(estDispute).length >= DISPUTES_QUIZ);
    const themes = quiz.map((c) => c.theme);
    assert.ok(themes.every((t) => themes.filter((x) => x === t).length <= PAR_THEME), themes.join(', '));
  }
});

test('deux visiteurs n\'ont pas le même quiz ; un visiteur garde le sien', () => {
  const quiz = () => dansMonOrdre(cartes, 10).map((c) => c.uid).join();
  const premier = quiz();
  assert.equal(quiz(), premier);
  cles.clear();
  assert.notEqual(quiz(), premier);
});

test('qui avait commencé avant le tirage garde l\'ordre d\'origine', () => {
  cles.set('578e.quiz.v1', '{"i":4,"fini":false}');
  assert.deepEqual(dansMonOrdre(cartes, 10), cartes);
});

test('un vote retiré disparaît, un nouveau se range à la fin', () => {
  assert.deepEqual(accorder(['c', 'a', 'b'], ['a', 'b', 'd']), ['a', 'b', 'd']);
  const avant = dansMonOrdre(cartes.slice(1), 10).map((c) => c.uid);
  assert.deepEqual(dansMonOrdre(cartes, 10).map((c) => c.uid), [...avant, cartes[0].uid]);
});

test('la graine : gardée, sans effacer l\'ordre, et stable même si le stockage est refusé', () => {
  const ordre = dansMonOrdre(cartes, 10);
  const g = graine();
  assert.match(g, /^[0-9a-z]{2,14}$/);
  assert.equal(graine(), g);
  assert.deepEqual(dansMonOrdre(cartes, 10), ordre);
  cles.clear();
  refuse = true;
  const h = graine();
  assert.equal(graine(), h);
  const o = dansMonOrdre(cartes, 10);
  assert.deepEqual(dansMonOrdre(cartes, 10), o);
  assert.equal(graine(), h);
});
