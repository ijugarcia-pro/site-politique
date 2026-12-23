# Site Politique · Vote

Site qui rend accessibles les votes de l'Assemblée nationale : chaque semaine, l'utilisateur tranche 3 vrais votes avant les députés (scrutins solennels annoncés à l'agenda), puis découvre le verdict ; ses réponses dessinent son hémicycle (groupe le plus proche, jumeau parmi les 577, précision).

## Décisions fixées
- Direction visuelle : VDEF « La salle est le menu » (décision du 22 oct. 2026, remplace « La Séance ») : pas de pages au sens classique, on se déplace dans la salle de l'Assemblée en 3D (pendant un vote, sur des images fixes, voir plus bas) ; trois vues font la navigation (La tribune · La salle · Ta place ; au téléphone, barre du bas Tribune · Salle · Ta place · Galerie), tout le reste s'ouvre en feuilles blanches posées sur la salle (à droite, à gauche, en bas, ou pleine page sur la salle floutée). Un seul thème clair ; Bricolage Grotesque (titres, chiffres, issues) et Figtree (tout le reste), auto-hébergées, jamais de capitales forcées ; encre #121212, texte #3A3A3A, secondaire #5E5E5E, surfaces #F2F2F2, filets #E7E7E7, fond derrière la salle #2A211B, aucune autre couleur ; pour #2F7BFF, contre #FF6A3D, abstention #FFC531, absent #8A8A8A plein, non-votant en contour. Un écran, une idée ; trois niveaux de lecture (L'essentiel · Comprendre · Fouiller) ; un seul hémicycle par écran (la salle 3D : en perspective avec les menus ; « Voir les députés » (l'œil) passe en vue du dessus, sans menus, la seule où l'on choisit un siège ; le vote, le dévoilement et le verdict se font sur des images fixes de la salle, sièges peints en 2D, sans 3D ; le 2D reste le repli sans WebGL) ; chaque chiffre a sa phrase. Paliers liés au nombre de votes tranchés (10 : ta place ; 25 : la salle éclairée ; 40 : ton bilan ; 3 votes sur un thème : son dossier), jamais au contenu d'une réponse ; pas de points, pas de classement, pas de couleur de parti, pas de dorure dans l'interface (la salle 3D garde le velours rouge et les dorures du Palais Bourbon, porte G2 du 2 nov. 2026 ; maquette : docs/design-salle-dessus/). Contrat : docs/design-vdef/VDEF.md (captures et maquettes dans docs/design-vdef/) ; prompt : docs/PROMPT-VDEF.md.
- Nom du site : « Vote » (décision du 3 nov. 2026, remplace « Le 578e siège »). Adresse : https://vote.garcia-lab.cloud depuis le 21 déc. 2026 (serveur de Julien) ; https://vote-assemblee.pages.dev reste publiée en parallèle (projet Cloudflare vote-assemblee). L'ancienne, le578esiege.pages.dev (projet Cloudflare renommé « vote » par Julien), reste en ligne sans redirection, et le pipeline ne la publie plus. Les clés du stockage local (`578e.*`) ne changent pas.
- Mode de vote hybride : « Vote avant eux » pour les scrutins solennels (connus à l'avance par l'agenda) ; « Et toi, qu'aurais-tu voté ? » pour tous les autres votes.
- Données publiques : pipeline de nuit (GitHub Actions) → Python + DuckDB → JSON statiques → Cloudflare Pages. Pas de base de données dans ce chemin. Un build en échec ne publie rien.
- Calculs personnels dans le navigateur ; réponses en localStorage par défaut (les opinions politiques sont des données sensibles au sens du RGPD).
- Supabase uniquement pour les comptes facultatifs, suivis, alertes, signalements et agrégats consentis. E-mails via Brevo.
- **Zéro euro** : le projet ne doit rien coûter. Aucun appel à l'API Anthropic, aucun service payant ; chaque service reste dans son offre gratuite. Avant toute dépense, même minime, demander à Julien.
- Vulgarisation (question, « Concrètement », 3 cartes « Ce que ça change ») rédigée pendant la session Claude Code hebdomadaire de Julien. Elle est publiée seulement si les 7 contrôles passent (docs/vulgarisation-controles.md) et si Julien l'a validée ; sinon le vote est affiché sans cartes.

## Sources
- Open data de l'Assemblée nationale, 17e législature (Licence ouverte) : scrutins, députés/mandats/organes, historique des mandats, agenda, dossiers législatifs, textes et amendements. Scrutins : https://data.assemblee-nationale.fr/static/openData/repository/17/loi/scrutins/Scrutins.json.zip
- data.gouv.fr : codes postaux, communes → circonscriptions, contours des circonscriptions.
- Projet voisin à étudier pour ses pièges : https://github.com/denvi44/kivotkoi

## Règles de données
- Clés = identifiants officiels (PA… pour les députés, PO… pour les groupes), jamais les noms.
- Un député occupe exactement une case par scrutin : pour, contre, abstention, non-votant, absent.
- Les absents ne sont pas listés dans les fichiers : on les reconstitue depuis les appartenances aux groupes à la date du vote. Non-votant ≠ absent.
- Motions de censure exclues des calculs d'accord (seuls les « pour » y sont publiés). Mise au point affichée, calcul sur le vote officiel.
- Dissident : vote opposé à la position majoritaire de son groupe ; jamais pour les non-inscrits ; une abstention n'est pas une dissidence.
- Voix pour inverser un résultat : P − R + 1 si adopté, R − P si rejeté (P = voix pour, R = suffrages requis publiés avec le scrutin).
- Jumeau (décision du 21 déc. 2026, `site/src/lib/profil.ts`) : sur tes N réponses pour ou contre, chaque député a voté comme toi (identiques), autrement (contraires : vote inverse ou abstention) ou pas du tout. Une absence ne compte ni pour ni contre : proximité = (identiques + 2) / (identiques + contraires + 4). Il faut avoir pris position sur 40 % des N votes (moins si moins de 100 députés y arrivent). Tous les députés à 3 points du premier sont « aussi proches » ; le jumeau est tiré au sort parmi eux avec la graine du navigateur (`lib/tirage.ts`), la même sur toutes les pages. Opposé : même règle à l'autre bout, à 8 points du plus éloigné, dans un autre groupe que le jumeau si possible. Groupes : classés par la même proximité. Rien sous 10 votes tranchés (décision du 2 nov. 2026). Chiffres affichés « X votes comme toi sur ceux où ce député s'est prononcé » ; niveaux de la salle éclairée sur la proximité. Précision V1 : 1 − e^(−N/20).
- Questions : chaque visiteur a son ordre de votes, tiré au sort une fois (`lib/tirage.ts`) dans la réserve (`votesPoses`) : data/quiz.json, data/lots.json et chaque fiche validée. 10 pour le quiz (au moins 7 votes disputés, au plus 2 par thème), le reste en lots de 3. Le tirage ne dépend jamais des réponses.
- Diversité du jumeau : `site/scripts/diversite-jumeau.mjs` rejoue des visiteurs simulés chaque nuit ; au-delà de 5 % pour un député ou de 20 % pour les cinq premiers, une issue GitHub s'ouvre (alerte, pas blocage). De même si, pour des réponses à pile ou face, la part des jumeaux d'un groupe s'écarte de plus de 10 points de sa part des sièges.
- Aucun axe gauche-droite : seulement des taux d'accord sur des votes réels.

## Arborescence
- pipeline/ : ingestion, normalisation, contrôles, calculs, export (Python)
- scripts/ : scripts ponctuels d'exploration et de mesure
- data/raw/ : archives téléchargées (non versionnées)
- data/mesures/ : mesures versionnées (délai de publication…)
- docs/ : décisions, rapports, inventaires, planning (docs/PLANNING.md)
- tests/ : tests pytest
- site/ : le site (Astro) ; site/src/components/vdef/ : les composants de la VDEF (barres, feuilles, cartes, Trancher, PageService…) ; site/src/salle3d/ : la salle 3D (three, chargée à la demande ; decor.ts : le décor ; cadrage-haut.ts : le Dessus ; visee.ts : le siège visé en 2D ; etiquettes.ts : les étiquettes sans collision ; projection.ts pose un siège sur l'image fixe au build) ; site/scripts/ : inventaire, captures (`frames.mjs`, `--gpu` pour la vraie carte graphique), planches site / maquette, contrôles de la typographie, des contrastes et de la souris, matières et images fixes (Playwright) ; site/public/salle3d/ : matières précalculées et images fixes ; site/public/_redirects : redirections de Cloudflare Pages

## Planning
docs/PLANNING.md est la source de vérité : il dit quoi faire, dans quel ordre, et quand une tâche est terminée.
- **En début de session**, toujours le relire, en plus de ce fichier et de docs/decisions.md. Repère dans le § 2 la tâche à faire, vérifie que ses dépendances sont cochées, puis lis sa fiche (« À faire », livrable, critère de fin, « Ne pas faire »). Si on te demande « la suite », c'est la première tâche non cochée dont les dépendances sont faites ; s'il s'agit d'une tâche 👤 de Julien, prépare-la (voir la fiche) plutôt que de la sauter. Ne passe jamais une porte ◆ sans accord explicite de Julien.
- **En fin de session**, toujours le mettre à jour, avant le commit final :
  - cocher la tâche dans le § 2, avec la date, ou noter son état si elle n'est pas finie (par exemple : livrée, en attente de fusion) ;
  - ajouter dans sa fiche une ligne « Réalisé (date) » : livrables réels et chemins s'ils diffèrent de la fiche, écarts au critère de fin, ce qui reste à faire ;
  - corriger la date de « Dernière mise à jour » en tête du fichier, et les sections de référence (§ 4) si la réalité a changé ;
  - puis résumer à Julien : fait, échoué, non vérifié, tâche suivante.
- Ne réécris pas les fiches des tâches à venir de ton propre chef : signale les incohérences à Julien.

## Façon de travailler
- Une tâche du planning = une session. Commence par relire ce fichier, docs/decisions.md et docs/PLANNING.md.
- Tout le pipeline est testé avec pytest ; ne jamais publier des données qui échouent aux contrôles.
- Commandes : `uv sync` pour installer, `uv run pytest` pour tester, `uv run ruff check .` pour le style, `uv run python -m scripts.<nom>` pour lancer un script.
- Images fixes de la salle : `node scripts/images-fixes.mjs <build> --gpu` depuis `site/` (par défaut, la vue haute du dévoilement `fond-revelation`) ; à relancer à chaque changement de la salle (lumières, matières, géométrie), sur la vraie carte graphique.
- Matières de la salle : `node scripts/matieres.mjs` depuis `site/` (depuis docs/design-salle-dessus/, images versionnées). Le masque des sièges du dévoilement se génère avec `images-fixes.mjs`.
- Contrôles de la salle depuis `site/`, chacun sur un build : `scripts/survol.mjs` (survol, carte, doigt), `scripts/seuil-jumeau.mjs` (aucun jumeau sous 10 votes), `scripts/etiquettes.mjs <sortie>`, `scripts/perf-dessus.mjs`, `scripts/audit-salle.mjs` (ce que coûte chaque élément de la salle, carte graphique comprise), et `scripts/recette.mjs <sortie>` (le parcours complet, sur trois appareils). Le serveur local sert `site/dist` : `npx astro build` depuis `site/` pour voir un changement.
- Mesure du gel (lot 0 du cadrage MVP) : `node scripts/perf-navigation.mjs <build> --json=<fichier>` depuis `site/` (variantes `normal,instant,leger,instant-leger,sans-webgl,q0,q1`, processeur ×4, vraie carte graphique ; `?qualite=0|1|2` force le palier de rendu de la salle) ; seuils et mesures avant / après dans docs/rapport-perf-30-oct.md.
- Site : `npm test` (calculs du navigateur, géométrie de la salle, stockage local), `npm run build`, puis `npm run test:inventaire` (chaque attribut `data-*` garde sa place et son type ; le JavaScript initial ne s'alourdit pas) ; `npm run test:inventaire` lance aussi le contrôle typographique (seulement Bricolage Grotesque et Figtree, jamais de capitales forcées, bloquant) ; `npm run test:contrastes` mesure les contrastes AA des 62 écrans ; `npm run test:souris -- --gpu` vérifie que le glisser tourne la salle (tribune, salle, ta place). Sans réseau : `uv run python -m scripts.export_essai <dossier>` puis `EXPORT_DIR=<dossier> npm run build`. Captures : `node scripts/frames.mjs ../captures-vdef --gpu`, planches : `node scripts/planches.mjs ../captures-vdef <sortie>`. Toute nouvelle clé du stockage local doit être annoncée sur /confidentialite/ et effacée par /calcul/ (test).
- Textes en français, ton neutre et factuel. Toute donnée de maquette doit être marquée comme illustrative.
- Une décision structurante prise en session = une entrée datée dans docs/decisions.md.
- Avant d'installer quoi que ce soit hors du projet (outil global, service payant), demande-moi.
