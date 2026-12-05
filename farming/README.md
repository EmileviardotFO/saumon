# Suivi salmonicole : Canada, Australie, douanes

## Contenu
| Chemin | Rôle |
|---|---|
| `farming_canada_australie.xlsx` | Classeur unique (onglets Canada + `AU_`). |
| `farming/scripts/maj_australie.py` | Australie : page EPA (mortalités, pas d'API) et portail NRE (production). |
| `farming/scripts/ingest_bc.py` | Canada / BC : adresses et dates lues dans le catalogue open.canada.ca ; `COLS` à renseigner après `inspect`. |
| `archive/inactifs/maj_douanes.py` + `data/douanes_config.json` | Douanes par API (Census, PxWeb). **Archivé** : lancé par aucun workflow. |
| `donnees_au/`, `donnees_douanes/`, `donnees_ca/` | CSV datés (historique, révisions) + journaux. `donnees_douanes/fraicheur.csv` = dernier mois réellement disponible par source. |
| `.github/workflows/maj-international.yml` | Lance `maj_australie.py` et `ingest_bc.py` (dans `farming/`), lundi et jeudi. |

## Ce qui reste manuel
1. Douanes par API : script archivé (voir `archive/README.md`) ; à remettre en service seulement si besoin.
2. **Une fois** : `COLS` dans `farming/scripts/ingest_bc.py` (Canada), puis décommenter l'étape *build* du workflow.
3. **Facultatif** : clé gratuite du Census en secret GitHub `CENSUS_KEY`.
4. **Au fil de l'eau** : lire les courriels GitHub. `--strict` fait échouer un passage en cas de retard, de révision ou de lecture anormale.
5. **Chine et Chili** : hors automatisation pour l'instant (voir la clé `manuel` de la configuration).

## Si une source casse
- Australie : la page EPA est lue comme du texte ; un changement de mise en page donne « aucune ligne trouvée » dans le journal.
- PxWeb : une erreur 404 veut dire que le chemin de la table a changé ; copier l'adresse « API » affichée sous la table sur le site.
- Les serveurs de GitHub peuvent être refusés par certains sites gouvernementaux : lancer alors le script depuis un poste (cron).

## Intégration dans le dépôt
Les scripts vivent dans `farming/scripts/` ; ils sont lancés par `maj-international.yml` (répertoire de travail
`farming/`), qui partage le verrou `maj-donnees` avec les autres mises à jour. Un `maj_australie.py` ou `ingest_bc.py`
déposé par erreur dans `scripts/` est remis à sa place par `scripts/ranger_depots.sh`.
