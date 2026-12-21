import assert from 'node:assert/strict';
import { test } from 'node:test';
import { CANDIDATS_MIN, classer, colonnes, comparer, hasard, initiales, niveau, partCommeToi,
  phraseAccord, phraseProches, precision, presenceRequise, profil, teinte, type Matrice } from './profil.ts';

const matrice: Matrice = {
  votes: ['V1', 'V2', 'V3', 'V4'],
  deputes: [
    { u: 'PA1', n: 'Alice Martin', g: 'PO1', e: 1, s: 'PPCP' },
    { u: 'PA2', n: 'Bruno Petit', g: 'PO1', e: 1, s: 'PP--' },
    { u: 'PA3', n: 'Chloé Durand', g: 'PO2', e: 1, s: 'CCPA' },
    { u: 'PA4', n: 'David Leroy', g: null, e: 0, s: 'PPCP' }, // ancien député
    { u: 'PA5', n: 'Emma Roux', g: 'PO2', e: 1, s: '----' },
  ],
  groupes: [
    { u: 'PO1', sigle: 'GA', libelle: 'Groupe A', s: 'PPCP' },
    { u: 'PO2', sigle: 'GB', libelle: 'Groupe B', s: 'CCPC' },
  ],
};
const reponses = { V1: 'pour', V2: 'pour', V3: 'contre', V4: 'pour' } as const;

test('précision', () => {
  assert.equal(precision(0), 0);
  assert.ok(Math.abs(precision(20) - (1 - Math.exp(-1))) < 1e-12);
  assert.ok(precision(25) > 0.7 && precision(25) < 0.72);
});

test('comparaison : identiques, contraires (abstention comprise), absents', () => {
  const mes = colonnes(matrice, reponses);
  assert.deepEqual(mes, [[0, 'P'], [1, 'P'], [2, 'C'], [3, 'P']]);
  assert.deepEqual(comparer('PP--', mes),
    { identiques: 2, contraires: 0, absents: 2, votes: 2, proximite: 4 / 6 });
  assert.deepEqual(comparer('CCPA', mes),
    { identiques: 0, contraires: 4, absents: 0, votes: 4, proximite: 2 / 8 });
  assert.deepEqual(comparer('----', mes),
    { identiques: 0, contraires: 0, absents: 4, votes: 0, proximite: 0.5 });
  assert.deepEqual(comparer('PPCP', []),
    { identiques: 0, contraires: 0, absents: 0, votes: 0, proximite: 0.5 });
});

const noms = (liste: { ligne: { n: string } }[]) => liste.map((c) => c.ligne.n);

test('jumeau, opposé et groupes', () => {
  const p = profil(matrice, reponses, 'g');
  assert.equal(p.reponses, 4);
  // Alice (4 sur 4) devant Bruno (2 sur 2, moins sûr) ; David, ancien député, exclu ; Emma,
  // toujours absente, n'est pas classée.
  assert.deepEqual(p.deputes.map((d) => d.ligne.u), ['PA1', 'PA2', 'PA3']);
  assert.equal(p.jumeau?.ligne.u, 'PA1');
  assert.deepEqual(noms(p.proches), ['Alice Martin']);
  assert.equal(p.oppose?.ligne.u, 'PA3');
  assert.deepEqual(p.groupes.map((g) => [g.ligne.sigle, g.identiques, g.votes]), [['GA', 4, 4], ['GB', 0, 4]]);
});

test('aucune réponse : pas de jumeau ni de groupe', () => {
  const p = profil(matrice, {}, 'g');
  assert.equal(p.jumeau, null);
  assert.equal(p.oppose, null);
  assert.deepEqual(p.proches, []);
  assert.deepEqual(p.groupes, []);
  assert.equal(p.precision, 0);
});

test('un seul vote identique suffit pour montrer un jumeau', () => {
  const p = profil(matrice, { V3: 'pour' }, 'g');
  // Seule Chloé a voté pour au vote 3 ; Alice contre, Bruno absent.
  assert.equal(p.jumeau?.ligne.u, 'PA3');
  assert.equal(p.jumeau?.identiques, 1);
  assert.equal(p.oppose?.ligne.u, 'PA1');
});

test('aucun vote identique : pas de jumeau', () => {
  const m: Matrice = { ...matrice, deputes: [{ u: 'PA1', n: 'Alice', g: null, e: 1, s: 'C' }],
    votes: ['V1'], groupes: [] };
  const p = profil(m, { V1: 'pour' }, 'g');
  assert.equal(p.jumeau, null);
  assert.equal(p.oppose?.ligne.u, 'PA1');
});

/** Une ligne de 20 votes : `id` comme toi (toujours « pour »), `ct` contre, le reste absent. */
const ligne = (id: number, ct: number) => 'P'.repeat(id) + 'C'.repeat(ct) + '-'.repeat(20 - id - ct);
const vingt = Array.from({ length: 20 }, (_, i) => `V${i + 1}`);
const tousPour = Object.fromEntries(vingt.map((v) => [v, 'pour'])) as Record<string, 'pour'>;
/** La salle : les députés donnés, plus assez de figurants assidus (la moitié des votes comme toi)
 *  pour que la présence minimale de 40 % s'applique vraiment. */
const salle = (lignes: [string, string, string?][]): Matrice => ({
  votes: vingt, groupes: [],
  deputes: [...lignes, ...Array.from({ length: CANDIDATS_MIN }, (_, k) => [`Figurant ${k}`, ligne(10, 10), 'PO9'] as const)]
    .map(([n, s, g], i) => ({ u: `PA${i}`, n, g: g ?? null, e: 1, s })),
});

test("une absence ne compte ni pour ni contre : l'exemple de la page « Comment c'est calculé »", () => {
  // A : 15 comme toi sur 18 (77 %) ; B : 9 sur 10 (79 %) ; à moins de 3 points, aussi proches.
  // C : 4 sur 4, mais trop peu présent (8 votes au moins sur 20).
  const m = salle([['A', ligne(15, 3)], ['B', ligne(9, 1)], ['C', ligne(4, 0)]]);
  const p = profil(m, tousPour, 'g');
  assert.deepEqual(noms(p.proches), ['A', 'B']);
  const tires = new Set(Array.from({ length: 40 }, (_, k) => profil(m, tousPour, `g${k}`).jumeau!.ligne.n));
  assert.deepEqual([...tires].sort(), ['A', 'B']);
});

test('la présence minimale : 40 % de tes votes, moins si trop peu de députés y arrivent', () => {
  const cent = (v: number) => Array.from({ length: CANDIDATS_MIN }, () => v);
  assert.equal(presenceRequise(20, cent(20)), 8);
  assert.equal(presenceRequise(10, cent(10)), 4);
  assert.equal(presenceRequise(20, [...cent(5), 20]), 5);
  assert.equal(presenceRequise(20, [20, 1]), 1);
  assert.equal(presenceRequise(20, []), 1);
});

test('le plus présent ne gagne plus : 9 sur 9 passe devant 15 sur 20', () => {
  const p = profil(salle([['Assidu', ligne(15, 5)], ['Accord total', ligne(9, 0)]]), tousPour, 'g');
  assert.equal(p.jumeau?.ligne.n, 'Accord total');
  assert.equal(p.proches.length, 1);
});

test('le tirage : stable pour un visiteur, réparti entre les visiteurs', () => {
  const dix = Array.from({ length: 10 }, (_, k) => [`Égal ${k}`, ligne(18, 2)] as [string, string]);
  const m = salle(dix);
  assert.equal(profil(m, tousPour, 'moi').proches.length, 10);
  const jumeau = profil(m, tousPour, 'moi').jumeau!.ligne.u;
  assert.equal(profil(m, tousPour, 'moi').jumeau!.ligne.u, jumeau);
  // Ton jumeau reste le tien quand un autre candidat disparaît.
  const autre = m.deputes.find((d) => d.n.startsWith('Égal') && d.u !== jumeau)!;
  assert.equal(profil({ ...m, deputes: m.deputes.filter((d) => d !== autre) }, tousPour, 'moi').jumeau!.ligne.u, jumeau);
  // 1 000 visiteurs aux mêmes réponses : chacun des dix sort à peu près une fois sur dix.
  const compte = new Map<string, number>();
  for (let k = 0; k < 1000; k += 1) {
    const u = profil(m, tousPour, `v${k}`).jumeau!.ligne.u;
    compte.set(u, (compte.get(u) ?? 0) + 1);
  }
  assert.equal(compte.size, 10);
  for (const n of compte.values()) assert.ok(n > 60 && n < 140, String(n));
});

test('le hasard est le même pour un même texte', () => {
  assert.equal(hasard('a:PA1'), hasard('a:PA1'));
  assert.notEqual(hasard('a:PA1'), hasard('b:PA1'));
});

test("l'opposé : le plus éloigné parmi les présents, jamais un député trop absent", () => {
  const p = profil(salle([['Absent', ligne(0, 0)], ['Proche', ligne(18, 1)],
    ['Loin', ligne(2, 12)], ['Rare', ligne(0, 7)]]), tousPour, 'g');
  assert.equal(p.jumeau?.ligne.n, 'Proche');
  assert.equal(p.oppose?.ligne.n, 'Loin');
  assert.ok(!noms(p.deputes).includes('Absent'));
  // Personne n'a voté contre toi : pas d'opposé.
  const seuls: Matrice = { votes: vingt, groupes: [], deputes: [['Un', 15], ['Deux', 3]]
    .map(([n, k], i) => ({ u: `PA${i}`, n: n as string, g: null, e: 1, s: ligne(k as number, 0) })) };
  assert.equal(profil(seuls, tousPour, 'g').oppose, null);
});

test("l'opposé : un autre groupe que le jumeau si possible, jamais un député aussi proche", () => {
  const m = salle([['Jumeau', ligne(20, 0), 'PO1'], ['Alice', ligne(0, 20), 'PO1'], ['Bruno', ligne(0, 20), 'PO2']]);
  for (let k = 0; k < 20; k += 1) assert.equal(profil(m, tousPour, `v${k}`).oppose?.ligne.n, 'Bruno');
  // Seul de son bord, il reste l'opposé même dans le groupe du jumeau.
  const n = salle([['Jumeau', ligne(20, 0), 'PO1'], ['Alice', ligne(0, 20), 'PO1']]);
  assert.equal(profil(n, tousPour, 'g').oppose?.ligne.n, 'Alice');
});

test('les groupes se classent par la même proximité', () => {
  const m: Matrice = { votes: vingt, deputes: [], groupes: [
    { u: 'PO1', sigle: 'GB', libelle: 'Groupe B', s: ligne(5, 10) },
    { u: 'PO2', sigle: 'GA', libelle: 'Groupe A', s: ligne(15, 3) },
    { u: 'PO3', sigle: 'GC', libelle: 'Groupe C', s: ligne(15, 1) },
  ] };
  assert.deepEqual(profil(m, tousPour, 'g').groupes.map((g) => g.ligne.sigle), ['GC', 'GA', 'GB']);
});

test('classer : sans nom, le sigle départage', () => {
  const lignes = [{ sigle: 'ZZ', s: 'PP' }, { sigle: 'AA', s: 'PP' }, { sigle: 'MM', s: 'P-' }];
  const mes: [number, string][] = [[0, 'P'], [1, 'P']];
  assert.deepEqual(classer(lignes, mes).map((c) => c.ligne.sigle), ['AA', 'ZZ', 'MM']);
});

test('les phrases : comme toi, absences, députés aussi proches', () => {
  const c = (s: string) => comparer(s, [[0, 'P'], [1, 'P'], [2, 'P'], [3, 'P']]);
  assert.equal(phraseAccord(c('PPPC'), 4), '3 votes comme toi sur 4');
  assert.equal(phraseAccord(c('PPC-'), 4), '2 votes comme toi sur 3, sans vote de sa part sur l’autre');
  assert.equal(phraseAccord(c('PC--'), 4), '1 vote comme toi sur 2, sans vote de sa part sur les 2 autres');
  assert.equal(phraseProches([1]), '');
  assert.equal(phraseProches([1, 2, 3]), '3 députés sont aussi proches de toi : en voici un, tiré au sort.');
});

test('part des députés qui ont voté comme toi', () => {
  // Vote 1 : trois pour (Alice, Bruno, David) et un contre (Chloé) parmi les exprimés.
  assert.equal(partCommeToi(matrice, 0, 'pour'), 75);
  assert.equal(partCommeToi(matrice, 0, 'contre'), 25);
  assert.equal(partCommeToi({ ...matrice, deputes: [] }, 0, 'pour'), null);
});

test('teintes et initiales', () => {
  assert.equal(teinte(null), '#FFFFFF');
  assert.equal(teinte(0.2), '#DFE3EB');
  assert.equal(teinte(0.6), '#A98BFF');
  assert.equal(teinte(0.9), '#6A3DF0');
  assert.equal(niveau(0.67).haut, true);
  assert.equal(niveau(0.66).haut, false);
  assert.equal(initiales('Charles de Courson'), 'CC');
  assert.equal(initiales('Jean-Luc Mélenchon'), 'JM');
  assert.equal(initiales('Marie-France Lorho'), 'ML');
});
