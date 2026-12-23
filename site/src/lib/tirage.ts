// Ce qui rend ton parcours différent de celui du voisin, tiré au sort une seule fois dans ton
// navigateur et jamais envoyé (décision du 21 déc. 2026) :
// - la graine : elle départage les députés aussi proches de toi (lib/profil.ts) ;
// - l'ordre des votes : les 10 premiers forment ton quiz, les suivants tes lots de 3.
// Les deux sont tirés au hasard ; aucune ne dépend de tes réponses.
import { lireJSON } from './navigateur.ts';

const CLE = '578e.tirage.v1';

interface Tirage { graine?: string; ordre?: string[] }

// Si le navigateur refuse le stockage, le tirage tient au moins jusqu'à la fermeture de la page.
let memoire: Tirage = {};

const lireTirage = (): Tirage => lireJSON<Tirage | null>(CLE, null) ?? memoire;

function garder(t: Tirage): void {
  try { localStorage.setItem(CLE, JSON.stringify(t)); memoire = {}; } catch { memoire = t; }
}

export function graine(): string {
  const t = lireTirage();
  if (t.graine) return t.graine;
  const g = Array.from(crypto.getRandomValues(new Uint32Array(2)), (x) => x.toString(36)).join('');
  garder({ ...t, graine: g });
  return g;
}

export interface CarteATirer { uid: string; theme: string; decompte: { pour: number; contre: number } }

/** Un vote disputé : au moins 20 % des voix dans le camp qui perd. Un vote presque unanime ne dit
 *  pas qui vote comme toi. */
export const estDispute = ({ decompte: { pour, contre } }: Pick<CarteATirer, 'decompte'>): boolean =>
  Math.min(pour, contre) >= 0.2 * (pour + contre) && pour + contre > 0;

/** Le nombre de votes disputés visé dans le quiz ; les autres places sont ouvertes à tous. */
export const DISPUTES_QUIZ = 7;

/** Au plus deux votes d'un même thème dans le quiz. Chercher à chaque fois le thème le moins vu
 *  reposait deux fois plus souvent les votes des thèmes rares (mesuré le 22 déc. 2026). */
export const PAR_THEME = 2;

const melanger = <T>(liste: T[], alea: () => number): T[] => {
  const t = [...liste];
  for (let i = t.length - 1; i > 0; i -= 1) {
    const j = Math.floor(alea() * (i + 1));
    [t[i], t[j]] = [t[j], t[i]];
  }
  return t;
};

/** L'ordre des votes d'un visiteur : un quiz au hasard, d'abord des votes disputés, au plus deux
 *  par thème, puis tout le reste au hasard. */
export function tirerOrdre(cartes: CarteATirer[], quiz: number, alea: () => number = Math.random): string[] {
  const reste = melanger(cartes, alea);
  const choisis: CarteATirer[] = [];
  const parTheme = new Map<string, number>();
  while (choisis.length < Math.min(quiz, cartes.length)) {
    const disputes = choisis.filter(estDispute).length < DISPUTES_QUIZ ? reste.filter(estDispute) : [];
    const vivier = disputes.length ? disputes : reste;
    const vus = (c: CarteATirer) => parTheme.get(c.theme) ?? 0;
    const c = vivier.find((x) => vus(x) < PAR_THEME) ?? vivier[0];
    choisis.push(c);
    parTheme.set(c.theme, vus(c) + 1);
    reste.splice(reste.indexOf(c), 1);
  }
  return [...melanger(choisis, alea), ...reste].map((c) => c.uid);
}

/** L'ordre gardé, remis d'accord avec les votes d'aujourd'hui : les votes retirés du site
 *  disparaissent, les nouveaux se rangent à la fin. */
export function accorder(ordre: string[], uids: string[]): string[] {
  const connus = new Set(uids);
  const gardes = ordre.filter((u) => connus.has(u));
  const deja = new Set(gardes);
  return [...gardes, ...uids.filter((u) => !deja.has(u))];
}

/** Les votes dans l'ordre de ce visiteur. Qui avait commencé avant le tirage garde l'ordre
 *  d'origine : ses réponses et ses lots terminés restent à leur place. */
export function dansMonOrdre<T extends CarteATirer>(cartes: T[], quiz: number): T[] {
  const t = lireTirage();
  const uids = cartes.map((c) => c.uid);
  const commence = lireJSON<unknown>('578e.quiz.v1', null) !== null || lireJSON<unknown>('578e.lots.v1', null) !== null;
  const ordre = t.ordre ? accorder(t.ordre, uids) : commence ? uids : tirerOrdre(cartes, quiz);
  if (ordre.join() !== t.ordre?.join()) garder({ ...t, ordre });
  const parUid = new Map(cartes.map((c) => [c.uid, c]));
  return ordre.map((u) => parUid.get(u)!);
}
