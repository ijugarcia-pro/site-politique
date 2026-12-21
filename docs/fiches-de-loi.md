# Les fiches de loi

Une fiche dit ce qu'une loi change et ce qu'en pensent ses défenseurs et ses opposants, sans prendre parti. Courte sur la page du vote, complète sur `/lois/<numéro>/`. **Rien ne s'affiche sans la validation de Julien.**

## Le trajet, chaque semaine

1. **Chaque nuit**, `pipeline/dossiers.py` réunit les sources des votes sur l'ensemble d'un texte des trois dernières semaines : texte voté, exposé des motifs, amendements adoptés en séance, prises de parole. Publié dans `/donnees/a-rediger.json`.
2. **Le lundi matin**, une routine rédige les brouillons, puis les relit d'un œil neuf. Ses consignes et le contrôle automatique vivent dans le dépôt du serveur (privé).
3. Le serveur refuse tout brouillon dont une citation n'est pas mot pour mot dans la source, dont un chiffre est inventé, ou dont un groupe a parlé sans être cité ni expliqué. Le nom, le groupe et l'adresse de chaque citation viennent des données de l'Assemblée, jamais de la rédaction.
4. **Julien valide, corrige ou écarte** dans son Dash. Les points discutables sont affichés en premier. Un argument trouvé hors de l'Assemblée est écarté tant qu'il ne l'a pas coché.
5. Le serveur dépose les fiches validées à `/donnees/fiches-validees.json`. Le workflow `fiches.yml` les recopie dans `data/fiches/validees.json` et relance `nuit.yml`.
6. `pipeline/fiches.py` contrôle chaque fiche une seconde fois (champs, longueurs, adresses). Une fiche abîmée est écartée et signalée dans le journal du build ; les autres passent.

Une fiche retirée dans le Dash disparaît du site par le même chemin.

## Où elles servent

- Page de la loi (`site/src/pages/lois/`), page du vote (onglet Comprendre), galerie (« Les lois expliquées »), dossiers par thème.
- Séance de la semaine : la carte d'un vote annoncé (`nature: "annonce"`). Tant qu'elle n'est pas validée, un vote passé déjà expliqué tient sa place (`remplacants`, `pipeline/semaine.py`).
- Elles ne changent pas les 37 votes du parcours (quiz et lots).
