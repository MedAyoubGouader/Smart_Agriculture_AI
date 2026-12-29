# Historique officiel des rendements (données de la carte)

Un fichier par culture : `historique_<culture>.csv`, une ligne par **gouvernorat × année de récolte**.
Ce sont exactement les valeurs affichées sur la carte et dans la fiche région (rendements officiels
passés, jamais une prévision ni une estimation du modèle).

Fichiers générés le 29/12/2026 par `python manage.py exporter_historique` : ne pas les
modifier à la main (ils sont réécrits à chaque export).

## Colonnes

| colonne | sens |
| --- | --- |
| `culture`, `nom_culture` | code et nom de la culture |
| `pcode`, `gouvernorat` | code du gouvernorat (TN11…TN63, clé de jointure avec la carte) et son nom |
| `campagne`, `annee` | campagne agricole (septembre → août) et année de la récolte (2020 = 2019-2020) |
| `superficie_ha`, `production_t` | superficie (ha) et production (t), vides si la source ne les donne pas |
| `rendement_t_ha` | rendement = production / superficie (t/ha) |
| `source` | fichier ou organisme d'origine (DGEDA, CRDA…) |

## Cultures

| fichier | culture | catégorie | prévision | gouvernorats | années | valeurs | organismes |
| --- | --- | --- | --- | ---: | --- | ---: | --- |
| `historique_agrumes.csv` | Agrumes | Agrumes | historique seulement | 19 | 2010-2025 | 179 | CRDA, DGPA |
| `historique_abricot.csv` | Abricotier | Arboriculture fruitière | historique seulement | 4 | 2021-2025 | 12 | CRDA |
| `historique_pistache.csv` | Pistachier | Arboriculture fruitière | historique seulement | 4 | 2021-2025 | 11 | CRDA |
| `historique_pomme.csv` | Pommier | Arboriculture fruitière | historique seulement | 4 | 2018-2025 | 16 | CRDA |
| `historique_peche.csv` | Pêcher | Arboriculture fruitière | historique seulement | 4 | 2018-2025 | 17 | CRDA |
| `historique_raisin.csv` | Vigne (raisin) | Arboriculture fruitière | historique seulement | 4 | 2021-2025 | 10 | CRDA |
| `historique_ble_dur.csv` | Blé dur | Céréales | prévision régionale | 24 | 1980-2025 | 785 | CRDA, DGEDA |
| `historique_ble_tendre.csv` | Blé tendre | Céréales | prévision régionale | 19 | 1980-2022 | 540 | CRDA, DGEDA |
| `historique_orge.csv` | Orge | Céréales | prévision régionale | 23 | 1980-2025 | 820 | CRDA, DGEDA |
| `historique_triticale.csv` | Triticale | Céréales | prévision indicative | 12 | 1985-2025 | 277 | CRDA, DGEDA, agridata.tn |
| `historique_feve.csv` | Fève et féverole | Légumineuses | historique seulement | 6 | 2013-2025 | 33 | CRDA, agridata.tn |
| `historique_ail.csv` | Ail | Maraîchage | historique seulement | 5 | 2013-2025 | 26 | CRDA |
| `historique_melon.csv` | Melon | Maraîchage | historique seulement | 5 | 2013-2024 | 27 | CRDA, agridata.tn |
| `historique_pasteque.csv` | Pastèque | Maraîchage | historique seulement | 7 | 2005-2024 | 40 | CRDA, agridata.tn |
| `historique_piment.csv` | Piment | Maraîchage | historique seulement | 7 | 2010-2024 | 35 | CRDA, agridata.tn |
| `historique_pomme_de_terre.csv` | Pomme de terre | Maraîchage | prévision indicative | 18 | 2000-2024 | 211 | CRDA, DGEDA, agridata.tn |
| `historique_tomate.csv` | Tomate | Maraîchage | prévision indicative | 16 | 2000-2024 | 201 | CRDA, DGEDA, agridata.tn |
| `historique_olive_table.csv` | Olivier de table | Olivier | historique seulement | 4 | 2018-2025 | 15 | CRDA |
| `historique_olive_huile.csv` | Olivier à huile | Olivier | prévision indicative | 23 | 2006-2025 | 320 | CRDA, DGEDA, agridata.tn |
| `historique_dattes.csv` | Dattes | Palmier dattier | historique seulement | 5 | 1992-2025 | 125 | CRDA, DGEDA, agridata.tn |

## D'où viennent ces valeurs

- `data/modelling/data/` : fichiers fournis avec les modèles (`cereales_propre.csv` pour blé dur, blé tendre
  et orge 1980-2020 ; `historique_<culture>.csv` des autres cultures, détail par délégation, saison et
  régime). Les lignes avec une alerte (valeur douteuse) sont exclues.
- `data/processed/historique_cereales_crda.csv` : céréales après 2020, statistiques des CRDA
  (`python manage.py preparer_historique_crda`).
- Agrégation au gouvernorat : ligne du gouvernorat si elle existe, sinon somme des délégations ; somme des
  régimes (irrigué + sec) et des saisons ; rendement = production totale / superficie totale.

## Afficher ces données sur la carte (base locale)

La carte lit la base PostgreSQL, pas ces fichiers. Après un `git pull`, dans `backend/` :

```
pip install -r requirements.txt
python manage.py migrate
python manage.py charger_referentiels
python manage.py importer_historique
python manage.py importer_predictions
```

`importer_historique` relit les fichiers sources ci-dessus. Ces fichiers-ci peuvent aussi être importés
directement : `python manage.py importer_historique --dossier ../data/historique`.
