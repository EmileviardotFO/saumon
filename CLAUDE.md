# Salmon Outlook — consignes pour Claude

Lire ce fichier avant toute modification. Le README.md est la présentation courte ; ce fichier fait foi pour
l'architecture et les conventions. Le garder à jour quand l'architecture change.

## Ce qu'est le projet

Outil personnel de veille sur l'offre mondiale de saumon d'élevage (Norvège, Chili, Écosse, Féroé, Islande,
Canada, Australie) et les marchés. Objectif : **produire ses propres estimations d'offre** et se passer des
analystes payants (Kontali, Pareto…). Utilisateurs : Emile et quelques collègues.

Philosophie, à respecter dans chaque évolution :
- prédire, puis **remettre le modèle en question** à chaque nouvelle donnée ; s'adapter au rythme récent plutôt
  que de s'appuyer sur l'historique long ;
- prévisions « cartésiennes », fondées sur le stock réel (biomasse, nombre de poissons, croissance / TGC,
  température par zone), publiées sans engagement puis affinées à chaque registre ;
- tout automatique : aucune saisie manuelle si une source peut être lue ;
- **gratuit** : pas de nouvelle API payante, pas de passages planifiés inutiles (caler les passages sur les
  dates de publication des sources).

## Confidentialité — règle absolue

Le dépôt est **public** (GitHub Pages gratuit). Rien de confidentiel n'y entre, ni dans le code, ni dans les
données, ni dans les messages de commit : aucune donnée Hiddenfjord (volumes, prix clients, coûts, plans
d'abattage, contrats), aucun nom de client, aucune clé. Les clés vont dans les secrets GitHub.
Seules des sources publiques sont assemblées ici ; la valeur est dans l'assemblage et l'analyse.

## Architecture

```
sources publiques ──> scripts/*.py ──> data/*.json ──> docs/*.html          (site, GitHub Pages)
   (API, PDF, AIS,      (un script                └──> data/app/*.json      (app iPhone, dépôt saumonios)
    pages web)           par source/vue)
```

- `scripts/` : `fetch_*` / `update_*` / `collect_*` récupèrent, `parse_*` lisent les PDF/Excel, `build_*`
  calculent une vue, `notify_*` envoient les notifications (ntfy, secret `NTFY_TOPIC`), `probe_*` / `sondes/`
  sont des essais de sources. `smoke_test.py` contrôle le site. `claude_budget.py` plafonne les appels à Claude.
- `data/` : un JSON par vue. `data/data.json` = cœur Akvafakta. Fichiers saisis à la main, les **seuls** à éditer
  à la main : `*_manual.json` et `data/manual/`. Tous les autres JSON sont générés : on corrige le script, pas
  le JSON (exception : correction ponctuelle d'une valeur source aberrante, documentée dans le commit).
- `docs/` : `production.html` = l'application principale (un seul fichier, ~2 Mo, interface **en anglais**),
  qui charge `data/*.json` par `fetch` avec des données embarquées en secours (bandeau « Hors ligne »).
  Pages par bassin à côté (`chili.html`, `scotland*.html`, `outlook.html`, `fenetre.html`, `sea-temperature.html`).
  `sw.js` + `manifest.webmanifest` = site installable (PWA) :
  changer `VERSION` dans `sw.js` à chaque modification de ce fichier, ou de la liste `SHELL`.
- `data/app/` : écrit par `build_app_views.py`. Un écran = une fonction + une ligne dans le manifeste, au format
  commun (headline, tiles, summary, charts, sections, links, method) ; l'app l'affiche sans mise à jour.
- `farming/` : sous-projet Canada / Australie / douanes, avec son propre README.
- `pdf/uke/` (Akvafakta hebdo, `Akvafakta 26-31.pdf`), `pdf/mane/` (mensuel, `2607_Akvafakta.pdf`), `xlsx/` :
  fichiers sources déposés.
- `archive/` : fichiers retirés du circuit (doublons, ancien site, essai `beta`), conservés et lus par rien.
  Ne rien supprimer : archiver ici avec une ligne dans `archive/README.md`. Les données collectées (`data/`)
  ne sont jamais supprimées.

## Refonte du site (en cours)

Direction voulue par Emile : un vrai site, épuré, **proche du design de l'app iPhone**, pour passer de l'un à
l'autre sans se perdre (mêmes écrans, même ordre, mêmes noms, mêmes repères visuels). Le site est surtout lu
sur **ordinateur** : il doit exploiter la largeur (plusieurs blocs côte à côte) tout en restant lisible sur
téléphone. Piste naturelle : construire le site sur les mêmes vues que l'app (`data/app/manifest.json` et le
format commun des écrans). Maquettes à faire valider avant de coder ; `production.html` reste en ligne tant que
le nouveau site n'est pas validé.

État au 5 décembre 2026 :
- Charte validée par Emile : fond « Sand » (`#ebe4d6`, cartes `rgba(251,247,239,.95)`, filets `#dbd0bd`), blocs
  teintés par sujet, **graphiques dans une seule encre** (`#0d5a44`, l'an passé en gris `#d5d8d0`), menu de gauche
  repliable, onglets en verre avec bulle qui glisse, animations courtes (150–450 ms) coupées si
  `prefers-reduced-motion`. Polices : Inter Tight (titres, chiffres) et Inter.
- `docs/site/index.html` = version 0 du nouveau site : un seul fichier sans dépendance, qui lit
  `data/app/manifest.json` et affiche chaque écran du format commun (mêmes écrans que l'app). Adresse de la forme
  `#/categorie/ecran` (lien partageable, bouton retour). On l'affine ensuite onglet par onglet d'après les maquettes.
- Menu : drapeaux en gris, en couleur seulement pour le bassin ouvert ; pictogrammes au trait pour le reste.
- Graphiques : barres verticales pour le temps, **barres horizontales avec les noms** (fermiers, pays, causes) et
  variation sur un an quand les libellés ne sont pas des dates. Les graphiques de détail de l'app (`details`)
  s'ouvrent au survol des bulles (« i ») ; les pages « Now » reprennent l'activité des wellboats du bassin.
- Recherche (touche `/`) : cherche dans **tout**, pas seulement les pages. `scripts/build_search_index.py` écrit
  `data/search.json` (chiffres, bulles, graphiques, lignes de tableaux, phrases, actualités des écrans, plus les
  registres : agréments Mattilsynet, sites et MTB, usines agréées Chine). Il est appelé à la fin de
  `build_app_views.py`. Un nouveau registre à rendre cherchable = une fonction de plus dans ce script.
  Une recherche du type « week 44 2025 » ou « semaine 43 » ouvre la **fiche de la semaine** (clé `weeks` du même
  fichier : SSB, Akvafakta, BarentsWatch, comparés à la même semaine un an plus tôt).
  Autres fiches de la recherche : **registres reliés** (clé `ents` : « N169 » → établissement → fermier → ses sites
  → relevés de la zone ; nom de ferme ou « site 11399 » → fermier, poux du site sur 12 semaines ; « zone 9 ») et
  **pays / mois** (`data/search_months.json`, chargé à la demande : « china september », « france »,
  « octobre 2025 », « chile september » → imports déclarés par le pays, exports norvégiens, exports déclarés par les
  autres bassins ; depuis 2018 quand la source remonte jusque-là : Eurostat 2021, autres bassins et HMRC 2023).
- **Pages pays / bassin / mois** : `#/data/<code>/<aaaa-mm>/<produit>` (ex. `#/data/US/2026-09/2`, `#/data/CL`,
  `#/data/NO/2025-10`), construites à la volée depuis `data/search_months.json` : insight, bulles par produit
  (cliquables), barres horizontales par pays (volume, prix), 13 mois, regard croisé Norvège et autres bassins.
  La recherche d'un pays ou d'un mois y mène (bouton et touche Entrée).
- Logo du site : `docs/site/logo.png`, l'icône verte de l'app (dépôt saumonios, `AppIcon.png`).

## Recolte en Ecosse vue des registres et des wellboats

`build_scotland_harvest_model.py` : chaque cycle termine (releves de poux) = capacite SEPA x part habituelle du fermier,
reparti sur les mois ou l'on voit des voyages ferme -> usine (`data/scotland_wellboat_trips.json`, collecte chaque semaine
par `fetch_gb_wellboat_trips.py`), cale sur les recoltes publiees (`data/scotland_harvest_manual.json`, a completer a la
main chaque trimestre). Publie seulement pour les fermiers dont le test a l'aveugle tient (Mowi, Scottish Sea Farms).

## Avant chaque registre norvegien

`build_register_preview.py` (a la main, pas de cron) : met les dernieres previsions 5 kg+ / 6 kg+ en face des volumes
hebdomadaires SSB et ecrit ce que le registre suivant doit montrer -> `data/register_preview.json`, plus une copie figee
dans `data/manual/register_preview/` a comparer au realise. Il relit les trois methodes existantes sans les changer.

## Workflows GitHub Actions

~33 workflows dans `.github/workflows/`. Conventions à reprendre pour tout nouveau workflow :
- `permissions: contents: write`, `timeout-minutes` explicite ;
- groupe de concurrence partagé (`maj-donnees` pour les mises à jour de données) pour ne pas se marcher dessus ;
- une étape par source avec `continue-on-error: true` : une source cassée ne bloque pas les autres ;
- commit seulement s'il y a un changement, message `Sujet (AAAA-MM-JJ)`, puis
  `for i in 1 2 3; do git pull -q --rebase && git push -q && break; sleep 10; done` ;
- cron sur une minute non ronde, et seulement aussi souvent que la source publie ;
- les workflows qui acceptent des dépôts via l'interface web commencent par `bash scripts/ranger_depots.sh`
  (un seul script, ne pas recopier son contenu dans les workflows).

Douanes islandaises (Hagstofa, UTA02801, dans `data/national_trade.json`) : `maj-islande-douanes` relit la seule
source Islande (`update_national_trade.py --only IS`) chaque jour du 27 au 6, autour de la publication mensuelle.

Outils manuels (pas de cron) : `sonde-ponctuelle` (lance un script de `scripts/sondes/`), `probe-barentswatch`,
`test-notification`, `test-ssb`, `pdfs-chili` / `pdfs-chili-nettoyage`. Secrets Global Fishing Watch réellement
lus : `GGLOBALFISHING_KEY` (avec deux G) et `GFW_TOKEN`.

## Code — conventions

- Python 3.11, **bibliothèque standard** autant que possible (Playwright seulement pour les pages qui l'exigent
  et pour le test de fumée).
- En tête de chaque script, une docstring en français : ce qu'il lit, ce qu'il écrit, comment le lancer.
  Commentaires en français **sans accents** dans le code (c'est l'usage du dépôt).
- Scripts **idempotents** (relancer ne duplique rien) et **tolérants** : si une source manque ou change de
  format, on saute cette partie, on l'écrit dans le journal (`ATTENTION …`) et on écrit le reste.
- Appels à l'API Claude : uniquement après `claude_budget.allowed()`, Haiku par défaut, et toujours une règle
  automatique de repli. Plafond 8 $/mois tous scripts confondus. Ne pas ajouter d'appel sans nécessité.

## Interface — règles de présentation

- **Graphiques en barres** de préférence aux courbes.
- Pensé d'abord pour l'**iPhone (390 px de large)** : tout doit se lire sans zoom.
- Une question par page, **la réponse en première ligne**, les détails dans des tiroirs repliés.
  Conclusions et projections nettes (« sharp »), pas de texte de remplissage.
- Montrer le nombre de poissons et la température par zone quand c'est pertinent.
- Avant une refonte visuelle, proposer des maquettes et attendre la validation.

## Pièges connus dans les données

- Indice de prix : passage de **NASDAQ à Sitagri en semaine 18 de 2025** (écart ~84 g sur le poids moyen
  implicite) ; le champ `src` indique la source de chaque semaine.
- `utsett` (mises à l'eau déclarées) diverge du bilan de masse : +12 % en 2018, +45 % en 2024-2025.
- Akvafakta change de mise en page de temps en temps ; les pièges sont documentés dans `parse_akvafakta.py`.
  Le tableau des pays du mensuel s'arrête à « Totalsum ».
- Part 6 kg+ du marché spot (Sitagri / Sjømat Norge) : n'inclut ni Lerøy, ni SalMar, ni Nordlaks.
- Les sources ne sont pas toujours cohérentes (ex. 50 M de smolts déclarés en déc. 2022 avec un stock en baisse) :
  signaler l'anomalie plutôt que la lisser en silence.

## Façon de travailler

1. Pour tout changement qui touche plusieurs fichiers ou un workflow : **proposer un plan d'abord**.
2. Après une modification de `docs/production.html` ou d'un script qui l'alimente :
   `python3 scripts/smoke_test.py` (Playwright).
3. Lancer le script modifié en local quand la source est joignable, et vérifier le JSON produit.
4. Commits en français, au format `Zone : ce qui change` (ex. `Chili : cycles par barrio`) ; un sujet par commit.
5. Pousser sur `main` sauf demande contraire ; les workflows tournent en continu, donc `git pull --rebase` avant.
6. Résumer en fin de travail ce qui a changé côté site, côté app et côté workflows.
