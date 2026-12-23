// Le contrôle de diversité du jumeau (décision du 21 déc. 2026) : des visiteurs simulés répondent
// aux vrais votes de la réserve (quiz, lots et fiches validées), avec le vrai calcul du site
// (lib/profil.ts, lib/tirage.ts). Si un même député, ou un même groupe politique, revient trop
// souvent, une alerte est écrite ; le pipeline de nuit en fait une issue GitHub. Le site continue de se publier : c'est une alerte, pas un blocage.
//   node scripts/diversite-jumeau.mjs [matrice.json] [--alerte=fichier.md]
// Les visiteurs simulés suivent la position majoritaire d'un groupe tiré au sort 85 fois sur 100,
// et répondent au hasard sinon. Ce sont des visiteurs inventés : aucune réponse réelle n'est
// connue, puisqu'aucune ne quitte le navigateur. Pour les groupes, les visiteurs répondent à pile
// ou face, sans aucune préférence : chaque groupe devrait alors donner à peu près autant de
// jumeaux qu'il a de députés (décision du 22 déc. 2026). Un écart vient du choix des votes. Le tirage est fixe : même matrice, même résultat.
import { existsSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { hasard, profil } from '../src/lib/profil.ts';
import { tirerOrdre } from '../src/lib/tirage.ts';

/** Au-delà, un député revient trop souvent (en part des visiteurs simulés). */
const SEUIL_PREMIER = 0.05;
const SEUIL_CINQ = 0.2;
/** Au-delà, un groupe sort trop, ou trop peu : l'écart entre sa part des jumeaux et des sièges. */
const SEUIL_GROUPE = 0.1;
const VISITEURS = 2000;
const FIDELITE = 0.85;

const racine = resolve(import.meta.dirname, '..', '..');
const options = process.argv.slice(2);
const alerte = options.find((o) => o.startsWith('--alerte='))?.slice(9);
const matrice = JSON.parse(readFileSync(options.find((o) => !o.startsWith('--'))
  ?? resolve(racine, 'export', 'site', 'matrice.json'), 'utf-8'));
const lire = (nom) => JSON.parse(readFileSync(resolve(racine, 'data', nom), 'utf-8'));
const quiz = lire('quiz.json');
const lots = lire('lots.json');
const parcours = quiz.length + lots.filter((l) => !l.facultatif).flatMap((l) => l.cartes).length;
const colonne = new Map(matrice.votes.map((u, k) => [u, k]));
const fiches = resolve(racine, 'export', 'site', 'fiches.json');
const connus = new Set([...quiz, ...lots.flatMap((l) => l.cartes)].map((c) => c.uid));
const nouveaux = (existsSync(fiches) ? JSON.parse(readFileSync(fiches, 'utf-8')) : [])
  .map((f) => ({ uid: f.cle, theme: f.theme })).filter((f) => !connus.has(f.uid));
const cartes = [...quiz, ...lots.flatMap((l) => l.cartes), ...nouveaux].filter((c) => colonne.has(c.uid)).map((c) => {
  let pour = 0, contre = 0;
  for (const d of matrice.deputes) {
    const l = d.s[colonne.get(c.uid)];
    if (l === 'P') pour += 1; else if (l === 'C') contre += 1;
  }
  return { uid: c.uid, theme: c.theme, decompte: { pour, contre } };
});
const nom = new Map(matrice.deputes.map((d) => [d.u, d.n]));
const groupes = new Map(matrice.groupes.map((g) => [g.u, g.libelle]));

const mesurer = (nbVotes, fidelite = FIDELITE) => {
  const jumeaux = new Map(), opposes = new Map(), parGroupe = new Map();
  const proches = [];
  let accord = 0, presence = 0;
  for (let v = 0; v < VISITEURS; v += 1) {
    let k = 0;
    const alea = () => hasard(`visiteur ${v} tirage ${k += 1}`) / 2 ** 32;
    const groupe = matrice.groupes[Math.floor(alea() * matrice.groupes.length)];
    const reps = Object.fromEntries(tirerOrdre(cartes, quiz.length, alea).slice(0, nbVotes).map((u) => {
      const l = groupe.s[colonne.get(u)];
      const suit = (l === 'P' || l === 'C') && alea() < fidelite;
      return [u, (suit ? l === 'P' : alea() < 0.5) ? 'pour' : 'contre'];
    }));
    const p = profil(matrice, reps, `visiteur ${v}`);
    if (!p.jumeau) continue;
    jumeaux.set(p.jumeau.ligne.u, (jumeaux.get(p.jumeau.ligne.u) ?? 0) + 1);
    parGroupe.set(p.jumeau.ligne.g, (parGroupe.get(p.jumeau.ligne.g) ?? 0) + 1);
    if (p.oppose) opposes.set(p.oppose.ligne.u, (opposes.get(p.oppose.ligne.u) ?? 0) + 1);
    proches.push(p.proches.length);
    accord += p.jumeau.identiques / p.jumeau.votes;
    presence += p.jumeau.votes / p.reponses;
  }
  const palmares = (m) => {
    const t = [...m].sort((a, b) => b[1] - a[1]);
    return { differents: t.length, premier: (t[0]?.[1] ?? 0) / VISITEURS, nom: nom.get(t[0]?.[0]) ?? '',
      cinq: t.slice(0, 5).reduce((s, x) => s + x[1], 0) / VISITEURS };
  };
  proches.sort((a, b) => a - b);
  return { parGroupe, trouves: proches.length, jumeau: palmares(jumeaux), oppose: palmares(opposes), proches: proches[proches.length >> 1],
    accord: accord / proches.length, presence: presence / proches.length };
};

const pc = (x) => `${(100 * x).toFixed(1).replace('.', ',')} %`;
// La troisième étape reste à 37 votes, l'ancienne réserve entière. Aller jusqu'au bout d'une réserve
// qui grandit ferait répondre tout le monde aux mêmes votes : la simulation, qui n'a que quelques
// profils de visiteurs, retomberait alors forcément sur les mêmes députés.
const lignes = [];
let trop = false;
for (const [titre, n] of [['Après le quiz', quiz.length], ['Après le parcours', parcours], ['Après quatre lots facultatifs', Math.min(parcours + 12, cartes.length)]]) {
  const m = mesurer(n);
  for (const [qui, x] of [['jumeau', m.jumeau], ['opposé', m.oppose]]) {
    const rouge = x.premier > SEUIL_PREMIER || x.cinq > SEUIL_CINQ;
    trop ||= rouge;
    lignes.push(`${rouge ? '✗' : '✓'} ${titre} (${n} votes), ${qui} : ${x.differents} députés différents ; `
      + `le plus fréquent, ${x.nom}, ${pc(x.premier)} ; les cinq premiers, ${pc(x.cinq)}`);
  }
  lignes.push(`  ${m.proches} députés aussi proches (médiane) ; même vote que le jumeau ${pc(m.accord)} du temps, `
    + `sur ${pc(m.presence)} des votes tranchés`);
}
// Les groupes : des visiteurs sans préférence, après le quiz puis après le parcours.
const sieges = new Map();
for (const d of matrice.deputes) sieges.set(d.g, (sieges.get(d.g) ?? 0) + 1);
for (const [titre, n] of [['Après le quiz', quiz.length], ['Après le parcours', parcours]]) {
  const m = mesurer(n, 0);
  const ecarts = [...groupes].map(([u, libelle]) => {
    const part = (m.parGroupe.get(u) ?? 0) / m.trouves, attendu = (sieges.get(u) ?? 0) / matrice.deputes.length;
    return { libelle, part, attendu, ecart: part - attendu };
  }).sort((a, b) => b.ecart - a.ecart);
  const rouge = ecarts.some((e) => Math.abs(e.ecart) > SEUIL_GROUPE);
  trop ||= rouge;
  lignes.push(`${rouge ? '✗' : '✓'} ${titre}, réponses à pile ou face, jumeaux par groupe (part des sièges) : `
    + ecarts.map((e) => `${e.libelle} ${pc(e.part)} (${pc(e.attendu)})`).join(' ; '));
}
console.log(lignes.join('\n'));
if (alerte) {
  rmSync(alerte, { force: true });
  if (trop) {
    writeFileSync(alerte, `Dans la simulation, un même député revient trop souvent, ou un groupe sort trop ou trop peu `
      + `(seuils : ${pc(SEUIL_PREMIER)} pour un député, ${pc(SEUIL_CINQ)} pour les cinq premiers, `
      + `${Math.round(100 * SEUIL_GROUPE)} points d'écart avec sa part des sièges pour un groupe).\n\n`
      + `${lignes.join('\n')}\n\nLe site continue de se publier. Le remède habituel : valider dans le Dash des `
      + `fiches de votes qui divisent, sur des sujets où les groupes ne s'opposent pas toujours pareil.\n`);
  }
}
// Lancé à la main, un dépassement se voit au code de sortie ; la nuit, c'est l'alerte qui parle.
if (trop && !alerte) process.exitCode = 1;
