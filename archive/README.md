# Archive

Fichiers retirés du circuit lors du rangement du 5 décembre 2026. Rien n'a été supprimé : tout est ici, et
l'historique Git garde chaque version. Aucun workflow, aucune page ni l'app ne lisent ce dossier.

| Dossier | Contenu | Pourquoi |
|---|---|---|
| `doublons/data/` | 9 scripts Python déposés par erreur dans `data/` (versions du 7 nov. 2026) | Les workflows utilisent les versions de `scripts/`, plus récentes ou identiques |
| `doublons/farming/` | `maj_australie.py` déposé à la racine de `farming/` | Le workflow utilise `farming/scripts/maj_australie.py` |
| `inactifs/` | `maj_douanes.py` (douanes par API : Census, PxWeb) | Lancé par aucun workflow ; les douanes passent par `update_national_trade.py` et `update_world_imports.py` |
| `site_beta/` | `beta.html` et la couche de mise en page qui la générait | Essai de refonte par-dessus `production.html`, abandonné au profit d'une vraie refonte |
| `site_ancien/` | Ancienne maquette du site (copie du 9 nov. 2026) | Référence visuelle seulement |

Pour remettre un fichier en service : `git mv archive/<chemin> <destination>`, puis vérifier le workflow concerné.
