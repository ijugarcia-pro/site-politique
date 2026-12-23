// Les fiches de loi (docs/fiches-de-loi.md) : comment leurs arguments se rangent à l'écran.
// Pur, sans lecture de fichier : testé dans fiches.test.ts.
export type PositionArgument = 'pour' | 'contre' | 'insuffisant' | 'abstention';

export interface ArgumentLoi {
  position: PositionArgument;
  resume: string;
  citation: string;
  depute: string;
  nom: string;
  sigle: string;
  date: string;
  url: string;
}

/** Les positions, dans l'ordre de la page : les deux camps d'abord. */
export const POSITIONS: { id: PositionArgument; titre: string; court: string; point: string }[] = [
  { id: 'pour', titre: 'Pour le texte', court: 'Pour', point: 'pour' },
  { id: 'contre', titre: 'Contre le texte', court: 'Contre', point: 'contre' },
  { id: 'insuffisant', titre: 'Le texte ne va pas assez loin', court: 'Pas assez loin', point: 'absent' },
  { id: 'abstention', titre: 'Pourquoi s’abstenir', court: 'Abstention', point: 'abstention' },
];

export const position = (id: PositionArgument) => POSITIONS.find((p) => p.id === id)!;

/** Les arguments rangés par position ; une position sans argument n'apparaît pas. */
export const parPosition = <T extends { position: PositionArgument }>(liste: T[]) =>
  POSITIONS.map((p) => ({ ...p, arguments: liste.filter((a) => a.position === p.id) }))
    .filter((p) => p.arguments.length);

/** Deux arguments pour la page du vote : le premier pour, et le premier de l'autre bord (contre,
 *  sinon « pas assez loin », sinon abstention). Un texte sans opposant n'en a qu'un. */
export function extraits<T extends { position: PositionArgument }>(liste: T[]): T[] {
  return [liste.find((a) => a.position === 'pour'), parPosition(liste).find((p) => p.id !== 'pour')?.arguments[0]]
    .filter((a) => a !== undefined);
}

export type TypeTexte = 'loi' | 'resolution' | 'amendement';

/** Comment la page présente chaque sorte de vote. Ces phrases ne viennent jamais du rédacteur. */
export function presentation(type: TypeTexte | null | undefined, adopte: boolean): { change: string; precision: string | null } {
  if (type === 'resolution') {
    return { change: 'Ce que la résolution demande', precision: 'Une résolution exprime l’avis de l’Assemblée. Ce n’est pas une loi : elle n’oblige pas le gouvernement à agir.' };
  }
  if (type === 'amendement') {
    return { change: adopte ? 'Ce que l’amendement change' : 'Ce que l’amendement aurait changé', precision: 'Un amendement modifie un point d’un texte en discussion. Ce vote porte sur ce seul point, pas sur le texte entier.' };
  }
  return { change: adopte ? 'Ce que la loi change' : 'Ce que la loi aurait changé', precision: null };
}

/** Ce que le texte est devenu après le vote, d'après le dossier officiel de l'Assemblée. */
export interface Devenir {
  conseil: { date: string; conclusion: string | null; partielle: boolean; reserve: boolean; lien: string | null } | null;
  loi: { date: string; numero: string | null; lien: string | null } | null;
  relu: boolean;
}

/** Les phrases qui disent la suite du texte, avec leur source. Une loi votée peut être changée ou
 *  en partie écartée ensuite : sans ces phrases, la page ferait croire que tout s'applique. */
export function suites(d: Devenir | null | undefined, dateLisible: (iso: string) => string): { texte: string; lien: string | null; source: string }[] {
  if (!d) return [];
  const sortie = [];
  if (d.conseil) {
    const jugement = d.conseil.partielle
      ? (d.loi ? 'a écarté une partie du texte, contraire à la Constitution' : 'a écarté tout ou partie du texte, contraire à la Constitution')
      : `a jugé le texte conforme à la Constitution${d.conseil.reserve ? ', en précisant comment l’appliquer' : ''}`;
    sortie.push({ texte: `Le ${dateLisible(d.conseil.date)}, le Conseil constitutionnel ${jugement}.`, lien: d.conseil.lien, source: 'Lire la décision' });
  }
  if (d.loi) {
    sortie.push({ texte: `Le texte est devenu la loi${d.loi.numero ? ` n° ${d.loi.numero}` : ''} du ${dateLisible(d.loi.date)}.${d.relu ? ' Il a encore été débattu après ce vote : la version finale peut être différente.' : ''}`,
      lien: d.loi.lien, source: 'Lire la loi' });
  }
  return sortie;
}

/** Ce qui se voit d'emblée et ce qui se déplie. Même nombre pour chaque camp : aucun n'est mieux
 *  montré que l'autre. Un seul élément restant ne se cache pas. */
export function coupe<T>(liste: T[], visibles = 3): { vus: T[]; reste: T[] } {
  return liste.length <= visibles + 1 ? { vus: liste, reste: [] } : { vus: liste.slice(0, visibles), reste: liste.slice(visibles) };
}

export const lienLoi = (f: { numero: number }) => `/lois/${f.numero}/`;

/** Les espaces insécables du français : jamais un signe seul en début de ligne. */
export const espaces = (texte: string) => texte
  .replace(/ ([?!;])/g, '\u202f$1').replace(/ ([:»%€])/g, '\u00a0$1').replace(/« /g, '«\u00a0');
