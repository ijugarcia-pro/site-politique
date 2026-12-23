# Les fiches de loi

Une fiche dit ce qu'une loi change et ce qu'en pensent ses défenseurs et ses opposants, sans prendre parti. Courte sur la page du vote, complète sur `/lois/<numéro>/`. **Rien ne s'affiche sans la validation de Julien.**

## Le trajet, chaque semaine

1. **Chaque nuit**, `pipeline/dossiers.py` réunit les sources des votes des trois dernières semaines sur l'ensemble d'une loi ou d'une résolution, et des 25 amendements les plus disputés (au moins 100 votants, au moins un cinquième des voix dans le camp perdant, pas les suppressions d'article) : texte voté, exposé des motifs, amendements adoptés en séance, prises de parole. Le débat du jour du vote passe en premier : un groupe a pu changer d'avis depuis les lectures précédentes. Publié dans `/donnees/a-rediger.json`.
2. **Le lundi matin**, une routine rédige les brouillons, puis les relit d'un œil neuf. Ses consignes et le contrôle automatique vivent dans le dépôt du serveur (privé).
3. Le serveur refuse tout brouillon dont une citation n'est pas mot pour mot dans la source, dont un chiffre est inventé, ou dont un groupe a parlé sans être cité ni expliqué. Le nom, le groupe et l'adresse de chaque citation viennent des données de l'Assemblée, jamais de la rédaction.
4. **Julien valide, corrige ou écarte** dans son Dash. Les points discutables sont affichés en premier. Un argument trouvé hors de l'Assemblée est écarté tant qu'il ne l'a pas coché.
5. Le serveur dépose les fiches validées à `/donnees/fiches-validees.json`. Le workflow `fiches.yml` les recopie dans `data/fiches/validees.json` et relance `nuit.yml`.
6. `pipeline/fiches.py` contrôle chaque fiche une seconde fois (champs, longueurs, adresses). Une fiche abîmée est écartée et signalée dans le journal du build ; les autres passent.

Une fiche retirée dans le Dash disparaît du site par le même chemin.

## Où elles servent

- Page de la loi (`site/src/pages/lois/`), page du vote (onglet Comprendre), galerie (« Les lois expliquées »), dossiers par thème.
- Séance de la semaine : la carte d'un vote annoncé (`nature: "annonce"`). Tant qu'elle n'est pas validée, un vote passé déjà expliqué tient sa place (`remplacants`, `pipeline/semaine.py`).
- Questions du parcours : le vote d'une fiche validée entre seul dans la réserve du tirage au sort (`votesPoses`, `site/src/lib/donnees.ts`), et trois fiches de plus forment un lot facultatif. Retirer la fiche retire la question. `data/quiz.json` et `data/lots.json` ne changent pas.

## Trois sortes de votes

`type_texte` vient des données de l'Assemblée, jamais de la rédaction. La page l'explique avec une phrase fixe (`presentation`, `site/src/lib/fiches.ts`).

| Type | Ce que la page dit | Débats retenus |
|---|---|---|
| `loi` | ce que la loi change, ou « aurait changé » si elle est rejetée | tout l'examen du texte |
| `resolution` | un avis de l'Assemblée, qui n'oblige pas le gouvernement | tout l'examen du texte |
| `amendement` | un seul point d'un texte, pas le texte entier | la discussion de cet amendement, réponses du gouvernement comprises |

Un amendement n'a une fiche que si tout le monde peut avoir un avis dessus sans connaître le texte. La fiche sert aussi à comprendre un résultat inattendu : pourquoi un parti dont on se croyait loin a voté comme soi, et pour quelle raison.

## Ce que le texte est devenu

`dossier.devenir` (`pipeline/export_site.py`) dit si la loi a été publiée et si le Conseil constitutionnel en a écarté une partie, d'après le dossier de l'Assemblée. La page du vote et celle de la loi l'affichent avec des phrases fixes et le lien officiel. Une mesure entièrement écartée porte `ecartee: true` dans la fiche : la page la marque « Écarté ensuite par le Conseil constitutionnel ». Le dossier de l'Assemblée peut avoir quelques jours de retard sur la décision.

## Ce qui se voit d'emblée sur la page

L'explication courte, le résultat et la position des groupes, trois mesures, puis trois arguments par camp. À déplier : le contexte, les mots de la loi, les citations exactes et le reste. Un mot difficile s'explique dans `site/src/lib/mots.ts`.

## Une fiche validée corrige aussi la carte du parcours

Pour un vote du parcours, le titre, la question et l'explication de la fiche validée remplacent ceux de la carte, partout sur le site (`selonLaFiche`, `site/src/lib/donnees.ts`). Le thème de la carte ne change pas, et les réponses déjà données non plus.
