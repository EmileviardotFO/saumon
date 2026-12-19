# Salmon Outlook

Veille sur l'offre mondiale de saumon d'élevage et sur les marchés : Norvège, Chili, Écosse, Féroé, Islande,
Canada et Australie. Tout est calculé à partir de sources publiques et mis à jour automatiquement par GitHub
Actions. Le résultat est publié sur un site (GitHub Pages) et dans une app iPhone.

- **Site** : https://emileviardotfo.github.io/saumon/docs/production.html
- **App iPhone** : dépôt `EmileviardotFO/saumonios`, qui lit `data/app/`

## Organisation du dépôt

| Dossier | Contenu |
|---|---|
| `scripts/` | Un script par source ou par vue : `fetch_*`, `update_*` et `collect_*` récupèrent, `parse_*` lisent les PDF et Excel, `build_*` calculent, `notify_*` notifient. `sondes/` contient les essais de nouvelles sources. |
| `data/` | Les données produites, un JSON par vue. `data/app/` contient les écrans de l'app. Seuls `*_manual.json` et `data/manual/` sont saisis à la main. |
| `docs/` | Le site : `production.html` (page principale), pages par bassin, `sw.js` et `manifest.webmanifest` (site installable). |
| `farming/` | Sous-projet Canada, Australie et douanes (voir son README). |
| `pdf/`, `xlsx/` | Fichiers sources déposés : Akvafakta hebdo (`pdf/uke/`) et mensuel (`pdf/mane/`), biomasse, SSB, Chili. |
| `.github/workflows/` | Une trentaine de mises à jour automatiques, plus quelques outils manuels (sondes, tests). |
| `archive/` | Fichiers retirés du circuit, conservés (voir son README). |

`CLAUDE.md` décrit l'architecture, les conventions et les pièges des données de façon détaillée. C'est la
référence pour toute modification.

## Mises à jour automatiques

| Rythme | Workflows |
|---|---|
| Plusieurs fois par jour | AIS wellboats (toutes les 2 h), AIS Écosse, vues de l'app (toutes les 3 h), actualité (matin et après-midi) |
| Chaque jour | Biomasse norvégienne et SSB (lu seulement s'il y a du nouveau), wellboats Norvège, température de la mer, chlorophylle, algues, maladies, Summary, sources nouvelles, Subpesca, index de recherche, wellboats Écosse et Féroé (GFW), taille du stockage R2 |
| Chaque semaine | Marchés et Akvafakta (mercredi), Chili (lundi), wellboats Chili (lundi), Féroé HFS (mardi), Suisse (mercredi), point hebdo par bassin pour l'app (lundi) |
| Deux fois par semaine | International (Eurostat, statistiques nationales, Comtrade), BarentsWatch, exportations Canada |
| Au dépôt d'un fichier | `update.yml` (PDF Akvafakta), `update-biomasse.yml`, `import-ssb-excel.yml` |

Les travaux de mise à jour partagent un verrou (`maj-donnees`), récupèrent les derniers changements avant
d'enregistrer, et ne font un commit que si quelque chose a changé. Une source en panne ne bloque pas les autres.

**Vérifier** : onglet **Actions**. Une croix rouge donne le message d'erreur. Le plus souvent, une source a
changé sa mise en page.

## Déposer un fichier à la main

Akvafakta hebdomadaire dans `pdf/uke/` (nom d'origine, ex. `Akvafakta 26-31.pdf`), mensuel dans `pdf/mane/`
(ex. `2607_Akvafakta.pdf`). Le robot traite le fichier dans les minutes qui suivent. Un fichier déposé dans un
mauvais dossier par l'interface web est rangé automatiquement par `scripts/ranger_depots.sh`.

## Confidentialité

Le dépôt est **public**, sinon GitHub Pages n'est pas gratuit. Il ne contient que des sources publiques. Il ne
faut **jamais** y ajouter de données Hiddenfjord (volumes, prix, coûts, plans d'abattage, contrats), de noms de
clients ni de clés. Les clés sont dans *Settings → Secrets and variables → Actions*.

## Coût

Tout est gratuit, sauf quelques appels à l'API Claude (tri des actualités, points hebdo). Ils sont plafonnés à
8 $ par mois, tous scripts confondus (`scripts/claude_budget.py`). Au-delà, les scripts appliquent leurs règles
automatiques.

## Ruptures de série à connaître

- L'indice de prix passe de **NASDAQ à Sitagri en semaine 18 de 2025** (écart d'environ 84 g sur le poids moyen
  implicite). Le champ `src` indique la source de chaque semaine.
- Les mises à l'eau déclarées (`utsett`) divergent du bilan de masse : environ +12 % en 2018, +45 % en
  2024-2025.
