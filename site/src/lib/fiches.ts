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

export const lienLoi = (f: { numero: number }) => `/lois/${f.numero}/`;

/** Les espaces insécables du français : jamais un signe seul en début de ligne. */
export const espaces = (texte: string) => texte
  .replace(/ ([?!;])/g, '\u202f$1').replace(/ ([:»%€])/g, '\u00a0$1').replace(/« /g, '«\u00a0');
