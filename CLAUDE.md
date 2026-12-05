# Salmon Outlook — consignes pour Claude

Lire ce fichier avant toute modification. Le README.md date du début du projet (deux tableaux, Akvafakta seul) :
il décrit l'installation, pas l'architecture actuelle. C'est ce fichier qui fait foi.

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
  `beta.html` est **généré** (`scripts/build_beta.py` = production.html + `scripts/beta_layer.html`) : ne jamais
  l'éditer. `legacy/` = archive, ne pas toucher. `sw.js` + `manifest.webmanifest` = app installable (PWA) :
  changer `VERSION` dans `sw.js` à chaque modification de ce fichier, ou de la liste `SHELL`.
- `data/app/` : écrit par `build_app_views.py`. Un écran = une fonction + une ligne dans le manifeste, au format
  commun (headline, tiles, summary, charts, sections, links, method) ; l'app l'affiche sans mise à jour.
- `farming/` : sous-projet Canada / Australie / douanes, avec son propre README.
- `pdf/uke/` (Akvafakta hebdo, `Akvafakta 26-31.pdf`), `pdf/mane/` (mensuel, `2607_Akvafakta.pdf`), `xlsx/` :
  fichiers sources déposés.

## Workflows GitHub Actions

~33 workflows dans `.github/workflows/`. Conventions à reprendre pour tout nouveau workflow :
- `permissions: contents: write`, `timeout-minutes` explicite ;
- groupe de concurrence partagé (`maj-donnees` pour les mises à jour de données) pour ne pas se marcher dessus ;
- une étape par source avec `continue-on-error: true` : une source cassée ne bloque pas les autres ;
- commit seulement s'il y a un changement, message `Sujet (AAAA-MM-JJ)`, puis
  `for i in 1 2 3; do git pull -q --rebase && git push -q && break; sleep 10; done` ;
- cron sur une minute non ronde, et seulement aussi souvent que la source publie.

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
   `python3 scripts/smoke_test.py` (Playwright) ; régénérer `beta.html` avec `python3 scripts/build_beta.py`.
3. Lancer le script modifié en local quand la source est joignable, et vérifier le JSON produit.
4. Commits en français, au format `Zone : ce qui change` (ex. `Chili : cycles par barrio`) ; un sujet par commit.
5. Pousser sur `main` sauf demande contraire ; les workflows tournent en continu, donc `git pull --rebase` avant.
6. Résumer en fin de travail ce qui a changé côté site, côté app et côté workflows.
