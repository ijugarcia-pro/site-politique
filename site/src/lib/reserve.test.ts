import assert from 'node:assert/strict';
import { mkdirSync, mkdtempSync, readFileSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { test } from 'node:test';

// Un export d'essai : quatre fiches validées hors du quiz et des lots, et une déjà dans le quiz.
const lire = (nom: string) => JSON.parse(readFileSync(new URL(`../../../data/${nom}`, import.meta.url), 'utf-8'));
const quiz = lire('quiz.json') as { uid: string; numero: number }[];
const lots = lire('lots.json') as { cartes: { uid: string }[] }[];
const dossier = mkdtempSync(join(tmpdir(), 'reserve-'));
mkdirSync(join(dossier, 'site', 'scrutins'), { recursive: true });
const fiche = (cle: string, numero: number) => ({ cle, numero, theme: 'Santé', titre: `Titre ${numero}`,
  question: `Question ${numero} ?`, concretement: `Concrètement ${numero}.` });
const fiches = [fiche('E90004', 90004), fiche('E90001', 90001), fiche(quiz[0].uid, quiz[0].numero),
  fiche('E90003', 90003), fiche('E90002', 90002)];
writeFileSync(join(dossier, 'site', 'fiches.json'), JSON.stringify(fiches));
for (const f of fiches) writeFileSync(join(dossier, 'site', 'scrutins', `${f.cle}.json`), '{}');
process.env.EXPORT_DIR = dossier;
const { lotsDeVotes, lotsDuParcours, votesPoses } = await import('./donnees.ts');

test('une fiche validée entre dans les questions, une seule fois', () => {
  const uids = votesPoses().map((c) => c.uid);
  assert.equal(new Set(uids).size, uids.length);
  assert.equal(uids.length, quiz.length + lots.flatMap((l) => l.cartes).length + 4);
  assert.deepEqual(uids.slice(-4), ['E90001', 'E90002', 'E90003', 'E90004']);
});

test('trois fiches de plus forment un lot facultatif, la quatrième attend', () => {
  assert.equal(lotsDeVotes().length, lots.length + 1);
  assert.deepEqual(lotsDeVotes().at(-1)!.map((c) => c.uid), ['E90001', 'E90002', 'E90003']);
  assert.equal(lotsDuParcours(), 5);
});
