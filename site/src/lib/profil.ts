// Ton hémicycle, calculé dans le navigateur à partir de tes réponses et de la matrice des votes
// (export/site/matrice.json, une lettre par vote : P pour, C contre, A abstention, - absent ou
// hors mandat). Aucune réponse ne quitte le navigateur. Règles (CLAUDE.md, décision du 21 déc.
// 2026 « Un jumeau tiré au sort parmi les plus proches ») :
// - N = tes réponses pour ou contre sur des votes de la matrice ;
// - pour chaque député (ou groupe) : identiques (même vote), contraires (vote inverse ou
//   abstention), absents = N − identiques − contraires (absent, non-votant ou hors mandat) ;
// - une absence ne compte ni pour ni contre : la proximité se mesure sur les seuls votes où le
//   député a pris position, (identiques + 2) / (identiques + contraires + 4) ; les + 2 et + 4
//   évitent qu'un député passe devant avec deux ou trois votes ;
// - pour être jumeau ou opposé, il faut avoir pris position sur 40 % de tes votes au moins ;
// - tous les députés à 3 points du plus proche sont « aussi proches » ; le jumeau est tiré au
//   sort parmi eux, avec la graine gardée dans ton navigateur (lib/tirage.ts) : il ne bouge
//   pas tant que tes réponses ne changent pas ; même règle, à l'envers, pour l'opposé (à 8
//   points du plus éloigné) ;
// - précision : 1 − e^(−N / 20).
// Aucun axe gauche-droite : seulement des votes réels.

export type Reponse = 'pour' | 'contre';

export interface LigneDepute {
  u: string;
  n: string;
  g: string | null;
  e: number;
  s: string;
}

export interface LigneGroupe {
  u: string;
  sigle: string;
  libelle: string;
  s: string;
}

export interface Matrice {
  votes: string[];
  deputes: LigneDepute[];
  groupes: LigneGroupe[];
}

export interface Comparaison {
  /** Même vote que toi. */
  identiques: number;
  /** Vote inverse du tien, ou abstention. */
  contraires: number;
  /** N − identiques − contraires : absent, non-votant ou hors mandat. */
  absents: number;
  /** Les votes où il a pris position : identiques + contraires. */
  votes: number;
  /** (identiques + 2) / (votes + 4), entre 0 et 1 : classe les députés et donne les niveaux. */
  proximite: number;
}

const LETTRE: Record<Reponse, string> = { pour: 'P', contre: 'C' };

export const precision = (n: number) => 1 - Math.exp(-n / 20);

/** Le nombre de votes tranchés à partir duquel la place est dite fiable (précision de 71 %) :
 *  ceux du quiz et des lots du parcours (data/quiz.json, data/lots.json ; lots.test.ts vérifie
 *  que les deux restent d'accord). Les lots facultatifs affinent au-delà. */
export const VOTES_FIABLES = 25;

/** Tes réponses, traduites en [indice du vote dans la matrice, lettre]. */
export function colonnes(matrice: Pick<Matrice, 'votes'>,
  reponses: Record<string, Reponse>): [number, string][] {
  const sortie: [number, string][] = [];
  matrice.votes.forEach((uid, i) => {
    const r = reponses[uid];
    if (r) sortie.push([i, LETTRE[r]]);
  });
  return sortie;
}

export function comparer(ligne: string, mes: [number, string][]): Comparaison {
  let identiques = 0;
  let contraires = 0;
  for (const [i, lettre] of mes) {
    const sienne = ligne[i];
    if (sienne === lettre) identiques += 1;
    else if (sienne === 'P' || sienne === 'C' || sienne === 'A') contraires += 1;
  }
  const votes = identiques + contraires;
  return { identiques, contraires, absents: mes.length - votes, votes,
    proximite: (identiques + 2) / (votes + 4) };
}

export interface Classe<T> extends Comparaison {
  ligne: T;
}

const nomDe = (l: { n?: string; sigle?: string }) => l.n ?? l.sigle ?? '';

/** Du plus proche au plus lointain, puis le plus de votes identiques, puis le nom. Seules les
 *  lignes qui ont pris position au moins une fois sur tes votes sont classées. */
export function classer<T extends { s: string; n?: string; sigle?: string }>(lignes: T[],
  mes: [number, string][]): Classe<T>[] {
  return lignes
    .map((ligne) => ({ ligne, ...comparer(ligne.s, mes) }))
    .filter((c) => c.votes > 0)
    .sort((a, b) => b.proximite - a.proximite || b.identiques - a.identiques
      || nomDe(a.ligne).localeCompare(nomDe(b.ligne), 'fr'));
}

/** La part de tes votes où un député doit avoir pris position pour être jumeau ou opposé. */
export const PRESENCE_MIN = 0.4;
/** Si moins de députés que cela y arrivent (votes peu suivis), le minimum baisse d'autant. */
export const CANDIDATS_MIN = 100;
/** Les députés à 3 points du plus proche sont dits aussi proches. */
export const MARGE = 0.03;
/** Les plus éloignés sont moins nombreux : une marge plus large évite de montrer toujours les mêmes. */
export const MARGE_OPPOSE = 0.08;

/** Le nombre de votes où il faut avoir pris position, pour N votes tranchés. */
export function presenceRequise(n: number, votes: number[]): number {
  const cible = Math.ceil(PRESENCE_MIN * n);
  const tries = [...votes].sort((a, b) => b - a);
  return Math.max(1, Math.min(cible, tries[CANDIDATS_MIN - 1] ?? tries[tries.length - 1] ?? 1));
}

/** Un nombre au hasard, toujours le même pour un même texte (FNV-1a, puis brassage). */
export function hasard(texte: string): number {
  let h = 0x811c9dc5;
  for (let i = 0; i < texte.length; i += 1) h = Math.imul(h ^ texte.charCodeAt(i), 0x01000193);
  h = Math.imul(h ^ (h >>> 16), 0x85ebca6b);
  h = Math.imul(h ^ (h >>> 13), 0xc2b2ae35);
  return (h ^ (h >>> 16)) >>> 0;
}

/** Le tirage : chaque député a son numéro pour cette graine, le plus grand gagne. Un député tiré
 *  le reste donc tant qu'il est parmi les candidats, même si les autres changent. */
function tirer(candidats: Classe<LigneDepute>[], graine: string): Classe<LigneDepute> | null {
  let gagnant: Classe<LigneDepute> | null = null;
  let plus = -1;
  for (const c of candidats) {
    const x = hasard(`${graine}:${c.ligne.u}`);
    if (x > plus) { gagnant = c; plus = x; }
  }
  return gagnant;
}

export interface Profil {
  /** N : tes réponses pour ou contre sur des votes de la matrice. */
  reponses: number;
  precision: number;
  deputes: Classe<LigneDepute>[];
  groupes: Classe<LigneGroupe>[];
  jumeau: Classe<LigneDepute> | null;
  /** Les députés aussi proches de toi, jumeau compris, par ordre alphabétique. */
  proches: Classe<LigneDepute>[];
  oppose: Classe<LigneDepute> | null;
}

/** `graine` : celle du navigateur (lib/tirage.ts), la même sur toutes les pages. */
export function profil(matrice: Matrice, reponses: Record<string, Reponse>, graine: string): Profil {
  const mes = colonnes(matrice, reponses);
  const deputes = classer(matrice.deputes.filter((d) => d.e === 1), mes);
  const groupes = classer(matrice.groupes, mes);
  const requis = presenceRequise(mes.length, deputes.map((d) => d.votes));
  const assidus = deputes.filter((d) => d.votes >= requis);

  // Le plus proche doit avoir voté au moins une fois comme toi.
  const communs = assidus.filter((d) => d.identiques > 0);
  const proches = communs.filter((d) => d.proximite >= communs[0].proximite - MARGE - 1e-9)
    .sort((a, b) => nomDe(a.ligne).localeCompare(nomDe(b.ligne), 'fr'));
  const jumeau = tirer(proches, graine);

  // Ton opposé : au moins un vote contraire, jamais un député aussi proche que ton jumeau ; dans
  // un autre groupe que lui si possible (décision du 2 nov. 2026, Q3).
  const contraires = assidus.filter((d) => d.contraires > 0 && !proches.includes(d));
  const plancher = contraires.length ? contraires[contraires.length - 1].proximite : 0;
  const lointains = contraires.filter((d) => d.proximite <= plancher + MARGE_OPPOSE + 1e-9);
  const ailleurs = lointains.filter((d) => !jumeau || d.ligne.g !== jumeau.ligne.g);
  const oppose = tirer(ailleurs.length ? ailleurs : lointains, `${graine}:oppose`);
  return { reponses: mes.length, precision: precision(mes.length), deputes, groupes, jumeau,
    proches, oppose };
}

/** « 7 votes comme toi sur 8, sans vote de sa part sur les 2 autres », pour n votes tranchés. */
export function phraseAccord(c: Comparaison, n: number): string {
  const debut = `${c.identiques} vote${c.identiques > 1 ? 's' : ''} comme toi sur ${c.votes}`;
  const autres = n - c.votes;
  return autres ? `${debut}, sans vote de sa part sur ${autres > 1 ? `les ${autres} autres` : 'l’autre'}` : debut;
}

/** « 9 députés sont aussi proches de toi : en voici un, tiré au sort. », ou rien s'il est seul. */
export const phraseProches = (proches: unknown[]): string =>
  (proches.length > 1 ? `${proches.length} députés sont aussi proches de toi : en voici un, tiré au sort.` : '');

/** La part des députés qui ont pris position sur un vote et voté comme toi (pour l'écran de
 *  révélation et la story « à contre-courant »). */
export function partCommeToi(matrice: Matrice, indice: number, reponse: Reponse): number | null {
  let exprimes = 0;
  let pareils = 0;
  for (const d of matrice.deputes) {
    const l = d.s[indice];
    if (l !== 'P' && l !== 'C') continue;
    exprimes += 1;
    if (l === LETTRE[reponse]) pareils += 1;
  }
  return exprimes ? Math.round((100 * pareils) / exprimes) : null;
}

/** Les quatre niveaux de l'hémicycle personnel : plus un siège est foncé, plus ce député vote
 *  comme toi, d'après sa proximité (une absence ne compte ni pour ni contre ; un député qui a peu
 *  voté reste au milieu). Le dernier, « presque toujours », est celui que compte le chiffre au
 *  centre de l'hémicycle. */
export const NIVEAUX = [
  { jusqua: 0.35, couleur: '#DFE3EB', libelle: 'Rarement comme toi', haut: false },
  { jusqua: 0.5, couleur: '#D9CCFF', libelle: 'Parfois', haut: false },
  { jusqua: 0.67, couleur: '#A98BFF', libelle: 'Souvent', haut: false },
  { jusqua: Infinity, couleur: '#6A3DF0', libelle: 'Presque toujours', haut: true },
];
/** Les mêmes niveaux dans la salle éclairée (palier 2) : de l'éteint au blanc chaud d'une lampe,
 *  sans couleur de parti (VDEF § 6). */
export const INTENSITES = ['#3A3D45', '#6E6B66', '#A9A49B', '#F4EDE2'];
/** Aucun vote exprimé sur tes votes : un siège blanc, cerclé de gris. */
export const SANS_VOTE_COMMUN = '#DFE3EB';

export const niveau = (proximite: number) => NIVEAUX.find((t) => proximite < t.jusqua)!;

export function teinte(part: number | null): string {
  return part === null ? '#FFFFFF' : niveau(part).couleur;
}

/** « Prénom Nom » → « PN » (le premier mot qui n'est pas une particule pour le nom). */
export function initiales(nom: string): string {
  const PARTICULES = new Set(['de', 'du', 'des', 'la', 'le', "d'"]);
  const [prenom, ...reste] = nom.split(' ');
  const famille = reste.flatMap((m) => m.split('-')).find((m) => !PARTICULES.has(m.toLowerCase()))
    ?? reste[0] ?? '';
  return (prenom.charAt(0) + famille.charAt(0)).toUpperCase();
}
