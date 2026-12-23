// Les mots de l'Assemblée et du droit, expliqués simplement sur la page d'une loi (docs/fiches-de-loi.md).
// Définitions fixes, relues une fois pour toutes : elles ne viennent jamais du rédacteur d'une fiche.
// Pur, sans lecture de fichier : testé dans mots.test.ts.
export interface Mot { mot: string; sens: string; cherche: RegExp }

export const MOTS: Mot[] = [
  { mot: 'Amendement', cherche: /\bamendements?\b/i, sens: 'Une proposition pour changer un point précis d’un texte pendant sa discussion.' },
  { mot: 'Commission mixte paritaire', cherche: /commission mixte|accord entre (les )?députés et (les )?sénateurs/i, sens: 'Sept députés et sept sénateurs réunis pour écrire une version commune quand les deux assemblées ne sont pas d’accord.' },
  { mot: 'Conseil constitutionnel', cherche: /conseil constitutionnel/i, sens: 'L’institution qui vérifie qu’une loi respecte la Constitution. Elle peut en retirer des passages avant sa publication.' },
  { mot: 'Conseil d’État', cherche: /conseil d[’']état/i, sens: 'Il conseille le gouvernement sur ses projets de loi et juge les litiges avec l’administration.' },
  { mot: 'Décret', cherche: /\bdécrets?\b/i, sens: 'Une règle prise par le gouvernement, sans vote, pour préciser comment une loi s’applique.' },
  { mot: 'Dérogation', cherche: /\bdérogations?\b|\bdéroger\b/i, sens: 'Une autorisation de ne pas suivre la règle générale, dans un cas prévu.' },
  { mot: 'Loi organique', cherche: /lois? organiques?/i, sens: 'Une loi qui précise la Constitution. Elle passe toujours devant le Conseil constitutionnel.' },
  { mot: 'Néonicotinoïdes', cherche: /néonicotinoïdes?/i, sens: 'Une famille d’insecticides qui agissent sur le système nerveux des insectes.' },
  { mot: 'Ordonnance', cherche: /\bordonnances?\b/i, sens: 'Une règle écrite par le gouvernement dans un domaine réservé à la loi, avec l’autorisation du Parlement.' },
  { mot: 'PFAS', cherche: /\bPFAS\b/, sens: 'Des produits chimiques très résistants, aussi appelés « polluants éternels », car ils se dégradent très peu.' },
  { mot: 'Première lecture', cherche: /première lecture/i, sens: 'Le premier examen d’un texte par une assemblée. Il peut encore être modifié et voté à nouveau ensuite.' },
  { mot: 'Promulgation', cherche: /promulgu|promulgation/i, sens: 'La signature du président de la République, qui rend la loi officielle.' },
  { mot: 'Résolution', cherche: /\brésolutions?\b/i, sens: 'Un texte qui exprime l’avis de l’Assemblée, sans créer de règle ni obliger personne.' },
  { mot: 'Rétention administrative', cherche: /rétention administrative/i, sens: 'Le fait de garder une personne étrangère dans un lieu fermé, le temps d’organiser son départ.' },
  { mot: 'Scrutin de liste', cherche: /scrutin de liste/i, sens: 'Une élection où l’on vote pour une équipe entière, pas pour une seule personne.' },
  { mot: 'Zone tendue', cherche: /zones? tendues?/i, sens: 'Un secteur où il y a nettement plus de demandes de logement que de logements disponibles.' },
];

/** Les mots à expliquer présents dans ces textes, par ordre alphabétique. */
export const motsDe = (textes: (string | null | undefined)[]): Mot[] => {
  const tout = textes.filter(Boolean).join('\n');
  return MOTS.filter((m) => m.cherche.test(tout));
};
