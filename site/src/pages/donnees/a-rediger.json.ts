// Les dossiers des votes à expliquer (pipeline/dossiers.py : texte voté, exposé des motifs,
// prises de parole), lus chaque lundi par la rédaction des fiches de loi (docs/fiches-de-loi.md).
// Que des documents publics de l'Assemblée. Pas de dossier réuni : une liste vide.
import { lireExport } from '../../lib/donnees.ts';

export function GET() {
  let corps = '{"produit_le":null,"votes":[],"seance":null}';
  try { corps = lireExport('a-rediger.json'); } catch { /* facultatif */ }
  return new Response(corps, { headers: { 'Content-Type': 'application/json' } });
}
