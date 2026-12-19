# Collecte complémentaire

Aucun lien vers les vues, le site, l’application ou les modèles. Les fichiers publics de data/bassins sont isolés et versionnés dans Git. Seules les données publiques et les références de documents entrent dans ce répertoire.

Depuis la racine du dépôt, utiliser Python 3.11+, curl et pdftotext.

    python3 -m unittest discover -s scripts/bassins
    python3 scripts/bassins/collect.py --core
    python3 scripts/bassins/collect.py --watch

Sans option les deux groupes tournent. GitHub Actions relève les deux groupes mardi et vendredi à 16 h 27 UTC et le premier groupe le jeudi à 7 h 17 UTC. Un lancement manuel est disponible. Le premier lancement sur la branche de test ne publie rien. Sur main les écritures sont limitées à data/bassins. Un échec prioritaire est signalé après sauvegarde des autres résultats.

## Interprétation

- status_core et status_watch contiennent les contrôles par source. Seule une observation datée permet de juger de la fraîcheur. checked indique la date de consultation UTC. Un statut failed conserve le fichier antérieur quand il existe. stale indique une série en retard. Une absence de fichier signifie qu'aucune lecture n'a été validée.
- ca_trade_YYYY reprend les exports nationaux CIMT (ODPFN016), année courante et précédente, en conservant les années archivées. Le dictionnaire products de chaque fichier donne dans l'ordre espèce, méthode de production, forme et conservation. Le champ whole est la rubrique hors filets, sans garantie de calibre ni poids éviscéré. Seul 03021411 porte explicitement les trois critères frais, atlantique et élevage. Ne pas attribuer les mélanges, la truite ou les codes résiduels à cette catégorie.
- ca_retail conserve le prix au kilo en CAD, sans espèce ni origine déduite. ca_production sépare les tonnes des milliers de CAD et préserve les cellules confidentielles vides. ca_ihn conserve les espèces déclarées, dont les poissons sauvages. ca_buoy reprend sept jours à partir de la dernière mesure de surface disponible, sans correction.
- no_YYYY_WW lit les publications NSC déposées par maj-sources-nouvelles. Les libellés de destination restent ceux du rapport, en norvégien. Les quatre formes de saumon sont isolées. Les rubriques de truite, cumuls annuels et autres produits sont exclus. Aucun plafonnement du nombre de pays. Si les huit colonnes ne sont pas lisibles, le libellé reste dans excluded, sans tonnage. Les totaux séparés ne doivent jamais être ajoutés aux lignes. Le rapport ne ventile pas tous les pays. Une semaine absente reste absente.
- gb_hmrc reprend les six rubriques britanniques déjà actualisées par maj-international. gb_seafish_formats sépare poids produit et équivalent vif sur douze mois glissants. Seules les lignes du classement par valeur de la période courante ayant une mesure non nulle sont reprises. gb_seafish est un contrôle des agrégats annuels glissants. Ces trois sources se recouvrent. Ni origine écossaise ni addition des séries. gb_mowi mesure uniquement la part contractuelle de cet opérateur en Écosse.
- Les relevés watch_* suivent le texte visible des publications par empreinte et les liens publics pertinents, sans republication de contenu. La fiche BCCh conserve aussi les métadonnées. Ces contrôles documentaires ne produisent ni volumes, ni taux de douane, ni mesures environnementales. Les contenus sous inscription restent hors collecte. La page graphique féroïenne périmée est exclue.
- Pour l’Islande, seule MAST est suivie dans cette extension. Les collectes antérieures restent indépendantes. L’API PxWeb expérimentale des Féroé conserve les dimensions natives et les codes de données manquantes. Aucune agrégation automatique des sous-totaux. Examiner la sélection, les unités et la période retournées avant toute utilisation.

Chaque fichier porte sa source. Pour les séries de flux, columns décrit les tableaux rows. Les révisions remplacent le relevé dans la copie courante et se retrouvent dans l'historique Git. Une modification de schéma doit être vérifiée sur le fichier officiel avant de changer le lecteur.

La série F068.B1.FLU.C13.0.C.N.Z.Z.Z.Z.6.0.D du Banco Central de Chile demande un jeton individuel de l’API BDE. Seul le secret GitHub Actions BCCH_TOKEN sur main active ce lecteur. Sans jeton, le statut needs_token est explicite et les métadonnées publiques restent suivies. Les flux sont exprimés en millions USD FOB aux dates publiées. Aucune conversion en tonnes ni ventilation géographique.

Les statistiques de commerce et les rapports sont des publications de tiers. Les données géographiques du Canada décrivent les provinces et États déclarés, sans présumer du site de production ni du consommateur final. Les liens suivis dans sources.json identifient les organismes. Les documents à accès restreint, tarifs applicables, agréments et coûts de transport ne sont jamais déduits des titres ou des empreintes.
