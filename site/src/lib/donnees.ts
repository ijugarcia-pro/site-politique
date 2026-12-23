// Lecture, au build, des JSON produits par le pipeline (export/). Rien n'est inventé ici :
// si un fichier manque, le build échoue, et rien n'est publié.
import { existsSync, readdirSync, readFileSync } from 'node:fs';
import type { ArgumentLoi, Devenir, PositionArgument, TypeTexte } from './fiches.ts';
import type { Matrice } from './profil.ts';
import { avancement, type Avancement } from './seances.ts';
import { resolve } from 'node:path';

const EXPORT = process.env.EXPORT_DIR ?? resolve(process.cwd(), '..', 'export');

function lire<T>(chemin: string, commande: string): T {
  const complet = resolve(EXPORT, chemin);
  if (!existsSync(complet)) {
    throw new Error(`Données manquantes : export/${chemin}. Lancer d'abord : ${commande}`);
  }
  return JSON.parse(readFileSync(complet, 'utf-8')) as T;
}

export type Position = 'pour' | 'contre' | 'abstention' | 'non_votant' | 'absent';
export type Decompte = Record<Position, number>;

export interface Groupe {
  uid: string;
  sigle: string;
  libelle: string;
  couleur: string | null;
  non_inscrits: boolean;
  membres: number;
  decompte?: Decompte;
  dissidents?: number;
  position?: string | null;
}

export interface Siege {
  depute?: string;
  nom?: string;
  groupe?: string;
  vote?: Position;
  dissident?: boolean;
  mise_au_point?: string;
  vacant?: boolean;
}

export interface Composition {
  date: string;
  groupes: Groupe[];
  sieges: Siege[];
}

/** Une grande étape du parcours d'un texte (lecture, commission mixte paritaire…). */
export interface Etape {
  code: string;
  libelle: string;
  debut: string | null;
  fin: string | null;
  ce_vote: boolean;
}

export interface Dossier {
  uid: string;
  titre: string;
  procedure: string | null;
  lien: string;
  parcours: Etape[];
  /** Ce que le texte est devenu après le vote (pipeline/export_site.py, `devenir`). */
  devenir?: Devenir | null;
}

/** L'entrée d'un vote dans l'index (export/site/scrutins.json). */
export interface ResumeScrutin {
  uid: string;
  numero: number;
  date: string;
  titre: string;
  sort: string;
  categorie: string;
  solennel: boolean;
  motion_censure: boolean;
  decompte: Decompte;
  requis: number | null;
  voix_pour_inverser: number | null;
  dissidents: number;
  dossier: string | null;
}

/** Un vote complet (export/site/scrutins/{uid}.json). */
export interface Scrutin extends Omit<ResumeScrutin, 'dossier'> {
  type_vote: string;
  publie: { pour: number; contre: number; abstention: number; non_votant: number };
  lien: string;
  dossier: Dossier | null;
  groupes: Groupe[];
  sieges: Siege[];
}

export interface Etat {
  genere_le: string;
  controle_le: string;
  dernier_scrutin: { uid: string; numero: number; date: string; titre: string };
  scrutins: { total: number; publies: number; mis_de_cote: number };
  deputes_en_exercice: number;
  scrutins_mis_de_cote: { uid: string; numero: number; raison: string }[];
  controles: { numero: number; nom: string; reussi: boolean; bloquant: boolean;
    details: string[] }[];
  sources: { id: string; nom: string; producteur: string; licence: string; url: string;
    requise: boolean; version: string | null; recuperee_le: string | null;
    echecs_consecutifs: number }[];
}

const EXPORT_SITE = 'uv run python -m pipeline.export_site';

export const composition = () => lire<Composition>('site/composition.json', EXPORT_SITE);
/** Les votes qui ont une page, du plus récent au plus ancien. */
export const scrutins = () => lire<ResumeScrutin[]>('site/scrutins.json', EXPORT_SITE);
export const scrutin = (uid: string) => lire<Scrutin>(`site/scrutins/${uid}.json`, EXPORT_SITE);
/** Adresse de la page d'un vote : son numéro, comme sur le site de l'Assemblée. */
export const lienVote = (s: { numero: number }) => `/votes/${s.numero}/`;
export const etat = () => lire<Etat>('etat.json', 'uv run python -m pipeline.etat');

export const LIBELLES: Record<Position, string> = {
  pour: 'pour', contre: 'contre', abstention: 'abstention', non_votant: 'non-votant',
  absent: 'absent',
};

const MOIS = ['janvier', 'février', 'mars', 'avril', 'mai', 'juin', 'juillet', 'août',
  'septembre', 'octobre', 'novembre', 'décembre'];

/** « 2026-07-21 » → « 21 juillet 2026 » ; avec une heure : « … à 12 h 26 », heure de Paris. */
export function dateLisible(iso: string | null): string {
  if (!iso) return 'inconnue';
  if (iso.length === 10) {
    const [a, m, j] = iso.split('-').map(Number);
    return `${j} ${MOIS[m - 1]} ${a}`;
  }
  const parties = Object.fromEntries(new Intl.DateTimeFormat('fr-FR', {
    timeZone: 'Europe/Paris', year: 'numeric', month: 'numeric', day: 'numeric',
    hour: 'numeric', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(new Date(iso)).map((p) => [p.type, p.value]));
  return `${Number(parties.day)} ${MOIS[Number(parties.month) - 1]} ${parties.year} à `
    + `${Number(parties.hour)} h ${parties.minute}`;
}

/** Les titres officiels commencent par une minuscule (« l'ensemble du projet de loi… »). */
export const majuscule = (texte: string) => texte.charAt(0).toUpperCase() + texte.slice(1);

/** Un député de la législature (export/site/deputes.json). */
export interface Depute {
  uid: string;
  civilite: string | null;
  prenom: string;
  nom: string;
  tri: string;
  departement: string;
  num_departement: string;
  num_circo: number;
  circo: string;
  en_exercice: boolean;
  debut: string;
  fin: string | null;
  cause_fin: string | null;
  place: number | null;
  groupe: string | null;
  sigle: string | null;
  groupe_libelle: string | null;
}

export interface Chiffres {
  scrutins: number;
  pour: number;
  contre: number;
  abstention: number;
  non_votant: number;
  absent: number;
  contre_groupe: number;
}

/** La fiche d'un député (export/site/deputes/{uid}.json). */
export interface FicheDepute extends Depute {
  lien: string;
  mandats: { debut: string; fin: string | null; cause_fin: string | null; circo: string }[];
  groupes: { uid: string; sigle: string; libelle: string; debut: string; fin: string | null }[];
  chiffres: { tous: Chiffres; solennels: Chiffres };
  votes: { uid: string; numero: number; vote: Position; groupe: string | null;
    position_groupe: string | null; dissident?: boolean; mise_au_point?: string }[];
}

export const deputes = () => lire<Depute[]>('site/deputes.json', EXPORT_SITE);
export const ficheDepute = (uid: string) =>
  lire<FicheDepute>(`site/deputes/${uid}.json`, EXPORT_SITE);
export const lienDepute = (d: { uid: string }) => `/deputes/${d.uid}/`;

/** Les fichiers d'un sous-dossier de l'export (cp/, contours/), ou aucun s'il manque : la
 *  recherche par code postal est facultative. */
export function fichiersExport(sousDossier: string): string[] {
  const dossier = resolve(EXPORT, 'site', sousDossier);
  if (!existsSync(dossier)) return [];
  return readdirSync(dossier).filter((f) => f.endsWith('.json')).map((f) => f.slice(0, -5));
}

export const lireExport = (chemin: string) => readFileSync(resolve(EXPORT, 'site', chemin), 'utf-8');

/** « Prénom Nom ». */
export const nomComplet = (d: { prenom: string; nom: string }) => `${d.prenom} ${d.nom}`;

export interface Reperes {
  participation: number;
  solennels: number;
  contreGroupe: number;
}

let reperes: Reperes | null = null;

/** Les médianes des députés en exercice, pour situer les chiffres d'une fiche : sur tous les
 *  scrutins, peu de députés votent les amendements, et un taux seul induirait en erreur.
 *  Calculées une fois par build. */
export function medianes(): Reperes {
  if (reperes) return reperes;
  const mediane = (xs: number[]) => {
    const t = [...xs].sort((a, b) => a - b);
    const m = Math.floor(t.length / 2);
    return t.length % 2 ? t[m] : (t[m - 1] + t[m]) / 2;
  };
  const part = (c: Chiffres) => (c.scrutins ? (100 * (c.pour + c.contre + c.abstention)) / c.scrutins : 0);
  const fiches = deputes().filter((d) => d.en_exercice).map((d) => ficheDepute(d.uid));
  reperes = {
    participation: Math.round(mediane(fiches.map((f) => part(f.chiffres.tous)))),
    solennels: Math.round(mediane(fiches.map((f) => part(f.chiffres.solennels)))),
    contreGroupe: Math.round(mediane(fiches.map((f) => f.chiffres.tous.contre_groupe))),
  };
  return reperes;
}

/** Une question du quiz d'entrée (data/quiz.json, choix de Julien, t20). */
export interface QuestionQuiz {
  uid: string;
  numero: number;
  theme: string;
  question: string;
  concretement: string;
}

/** Les 10 votes du quiz, versionnés dans le dépôt (et non produits par le pipeline). */
export function questionsQuiz(): QuestionQuiz[] {
  const chemin = resolve(process.cwd(), '..', 'data', 'quiz.json');
  return (JSON.parse(readFileSync(chemin, 'utf-8')) as QuestionQuiz[]).map(selonLaFiche);
}

/** Une fiche validée fait foi pour les mots de la carte (quiz et lots) : une formulation corrigée
 *  dans le Dash l'est partout. Le thème de la carte reste, il sert au choix des questions. */
function selonLaFiche<T extends QuestionQuiz>(c: T): T {
  const f = ficheDuVote(c.uid);
  return f ? { ...c, question: f.question, concretement: f.concretement, ...('titre' in c ? { titre: f.titre } : {}) } : c;
}

/** Une carte de vote (pipeline/cartes.py) : thème, titre court, question, « Concrètement ». */
export interface CarteVote extends QuestionQuiz {
  titre: string;
}

interface LotDeVotes { lot: number; facultatif?: boolean; cartes: CarteVote[] }

function lireLots(): LotDeVotes[] {
  const chemin = resolve(process.cwd(), '..', 'data', 'lots.json');
  const lots = (JSON.parse(readFileSync(chemin, 'utf-8')) as LotDeVotes[]).map((l) => ({ ...l, cartes: l.cartes.map(selonLaFiche) }));
  const taille = lots[0].cartes.length;
  const nouveaux = votesDesFiches([...questionsQuiz(), ...lots.flatMap((l) => l.cartes)]);
  for (let k = 0; k + taille <= nouveaux.length; k += taille) {
    lots.push({ lot: lots.length + 1, facultatif: true, cartes: nouveaux.slice(k, k + taille) });
  }
  return lots;
}

/** Les votes que les fiches validées ajoutent aux questions (décision du 22 déc. 2026) : valider
 *  une fiche dans le Dash suffit, sans toucher à data/lots.json. Les plus anciens d'abord. */
function votesDesFiches(deja: { uid: string }[]): CarteVote[] {
  const connus = new Set(deja.map((c) => c.uid));
  return [...fichesDeLoi()].reverse().filter((f) => !connus.has(f.cle)).map((f) =>
    ({ uid: f.cle, numero: f.numero, theme: f.theme, titre: f.titre, question: f.question, concretement: f.concretement }));
}

/** Tous les votes qui peuvent être posés : le quiz, les lots, puis chaque vote dont la fiche est
 *  validée. C'est la réserve du tirage au sort (lib/tirage.ts). Un ou deux votes peuvent attendre
 *  la fiche suivante pour former un lot ; ils sont déjà dans la réserve du quiz. */
export function votesPoses(): CarteVote[] {
  const quiz = questionsQuiz() as CarteVote[];
  const lots = lireLots().flatMap((l) => l.cartes);
  return [...quiz, ...lots, ...votesDesFiches([...quiz, ...lots])];
}

/** Les lots de 3 votes qui suivent le quiz (data/lots.json, choix de Julien, puis les fiches
 *  validées), dans l'ordre de passage : ceux du parcours (t43), puis les lots facultatifs, pour
 *  affiner (t47). */
export const lotsDeVotes = (): CarteVote[][] => lireLots().map((l) => l.cartes);

/** Le nombre de lots du parcours : les premiers de data/lots.json ; les suivants sont
 *  facultatifs, proposés après eux sans jamais être imposés. */
export const lotsDuParcours = (): number => lireLots().filter((l) => !l.facultatif).length;

export const matrice = () => lire<Matrice>('site/matrice.json', EXPORT_SITE);

/** Un vote de la séance de la semaine (pipeline/semaine.py). */
export interface VoteSemaine {
  cle: string;
  type: 'annonce' | 'passe';
  date: string;
  debut: string | null;
  objet: string;
  nature: 'ensemble' | 'partie' | null;
  dossier_uid: string | null;
  dossier: string | null;
  statut: 'à venir' | 'voté' | 'retiré';
  carte: { theme: string; titre: string; question: string; concretement: string } | null;
  scrutin: { uid: string; numero: number } | null;
}

export interface Semaine {
  lundi: string;
  vacances: boolean;
  votes: VoteSemaine[];
  /** Les semaines passées ; `tranches` : clé du vote annoncé → scrutin qui l'a tranché. */
  historique: { lundi: string; vacances: boolean; tranches?: Record<string, string> }[];
}

export const semaine = () =>
  lire<Semaine>('site/semaine.json', 'uv run python -m pipeline.semaine');

/** Une fiche de loi validée (export/site/fiches.json, contrôlée par pipeline/fiches.py). */
export interface FicheLoi {
  cle: string;
  numero: number;
  type_texte?: TypeTexte;
  date: string;
  theme: string;
  titre: string;
  question: string;
  concretement: string;
  resume: string;
  suite?: string | null;
  version_texte?: string | null;
  texte_url?: string | null;
  dossier_url?: string | null;
  cartes: { titre: string; texte: string; article: string; extrait: string; ecartee?: true }[];
  arguments: ArgumentLoi[];
  groupes_sans_argument?: string[];
  hors_assemblee?: { position: PositionArgument; resume: string; citation: string; auteur: string;
    editeur: string; date?: string | null; url: string }[];
  validee_le: string;
}

let fiches: FicheLoi[] | null = null;

/** Les fiches de loi validées par Julien dans le Dash (pipeline/fiches.py), la plus récente
 *  d'abord, si leur vote a sa page. Aucune fiche : le site s'affiche sans elles. */
export function fichesDeLoi(): FicheLoi[] {
  if (!existsSync(resolve(EXPORT, 'site/fiches.json'))) return [];
  fiches ??= lire<FicheLoi[]>('site/fiches.json', EXPORT_SITE)
    .filter((f) => existsSync(resolve(EXPORT, `site/scrutins/${f.cle}.json`)))
    .sort((a, b) => b.numero - a.numero);
  return fiches;
}

export const ficheDuVote = (uid: string): FicheLoi | null =>
  fichesDeLoi().find((f) => f.cle === uid) ?? null;

/** Les votes qui ont une carte, avec son thème et sa question : fiches de loi, quiz, lots, séances passées et
 *  séance en cours (VDEF, dossiers par thème, tes réponses). Seuls ces votes ont un thème ;
 *  lib/paliers.ts ne garde que les 12 thèmes de la liste fermée. */
export interface CarteDeVote { uid: string; theme: string; question: string; concretement: string }

export function cartesQuestions(): CarteDeVote[] {
  const lois = fichesDeLoi().map((f) => ({ ...f, uid: f.cle }));
  const sortie: CarteDeVote[] = [...lois, ...questionsQuiz(), ...lotsDeVotes().flat()]
    .map((c) => ({ uid: c.uid, theme: c.theme, question: c.question, concretement: c.concretement }));
  const sem = semaine();
  for (const v of sem.votes) {
    if (v.carte && v.scrutin) {
      sortie.push({ uid: v.scrutin.uid, theme: v.carte.theme, question: v.carte.question, concretement: v.carte.concretement });
    }
  }
  const dossier = resolve(process.cwd(), '..', 'data', 'seances');
  for (const h of sem.historique) {
    const fichier = resolve(dossier, `${h.lundi}.json`);
    if (!h.tranches || !existsSync(fichier)) continue;
    const { cartes } = JSON.parse(readFileSync(fichier, 'utf-8')) as
      { cartes?: Record<string, { theme?: string; question?: string; concretement?: string }> };
    for (const [cle, uid] of Object.entries(h.tranches)) {
      const carte = cartes?.[cle];
      if (carte?.theme) sortie.push({ uid, theme: carte.theme, question: carte.question ?? '', concretement: carte.concretement ?? '' });
    }
  }
  return sortie;
}

/** La carte de chaque vote qui en a une (la première trouvée : fiches de loi, quiz, lots, puis séances). */
export function cartesParVote(): Map<string, CarteDeVote> {
  const m = new Map<string, CarteDeVote>();
  for (const c of cartesQuestions()) if (!m.has(c.uid)) m.set(c.uid, c);
  return m;
}

/** Les votes qui ont une carte, avec son thème (voir cartesQuestions). */
export const cartesThemes = (): { uid: string; theme: string }[] =>
  cartesQuestions().map(({ uid, theme }) => ({ uid, theme }));

/** Le scrutin s'il a sa page exportée (un scrutin mis de côté par les contrôles n'en a pas). */
export const scrutinPublie = (uid: string): Scrutin | null =>
  existsSync(resolve(EXPORT, `site/scrutins/${uid}.json`)) ? scrutin(uid) : null;

/** Un vote de la séance est jugé quand son scrutin est publié : le verdict peut le montrer. */
export const voteJuge = (v: VoteSemaine): boolean =>
  v.statut === 'voté' && !!v.scrutin && existsSync(resolve(EXPORT, `site/scrutins/${v.scrutin.uid}.json`));

/** Où en est le verdict de la séance (les votes retirés de l'agenda ne comptent pas). */
export const avancementSeance = (sem: Semaine): Avancement =>
  avancement(sem.votes.filter((v) => v.statut !== 'retiré')
    .map((v) => ({ juge: voteJuge(v), date: v.date, debut: v.debut })));

const JOURS = ['dimanche', 'lundi', 'mardi', 'mercredi', 'jeudi', 'vendredi', 'samedi'];

/** Quand les députés votent : « le mardi 13 octobre à 15 h » (heure de Paris, celle de
 *  l'agenda). */
export function quandVote(v: Pick<VoteSemaine, 'date' | 'debut'>): string {
  const jour = JOURS[new Date(`${v.date}T12:00:00Z`).getUTCDay()];
  const date = dateLisible(v.date).replace(/ \d{4}$/, '');
  if (!v.debut) return `le ${jour} ${date}`;
  const [h, m] = v.debut.slice(11, 16).split(':');
  return `le ${jour} ${date} à ${Number(h)} h${m !== '00' ? ` ${m}` : ''}`;
}

/** La question d'un vote de la séance : celle de sa carte, sinon une question fermée tirée de
 *  l'objet officiel (« Faut-il adopter la proposition de loi … ? »), sans rien inventer. */
export function questionSeance(v: VoteSemaine): { titre: string; question: string; concretement: string } {
  if (v.carte) return v.carte;
  const objet = v.objet.replace(/^Vote solennel sur\s+/i, '').replace(/\s*\((première|deuxième|nouvelle) lecture\)/i, '')
    .replace(/\.$/, '').trim();
  return {
    titre: v.dossier ?? majuscule(objet),
    question: `Faut-il adopter ${objet} ?`,
    concretement: 'Le résumé de ce texte n\'est pas encore rédigé : il est présenté par son titre '
      + `officiel.${v.dossier ? ` Dossier législatif : « ${v.dossier} ».` : ''}`,
  };
}
