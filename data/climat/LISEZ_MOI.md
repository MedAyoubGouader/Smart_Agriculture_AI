# Climat mensuel par gouvernorat

Un fichier par gouvernorat : `climat_<pcode>_<nom>.csv`, **une ligne par mois** (une colonne par variable).
Valeurs moyennes sur le territoire du gouvernorat. C'est le climat utilisé par le modèle céréales.

Fichiers générés le 29/12/2026 par `python manage.py exporter_climat` à partir de
`data/modelling/data/climat_mensuel.csv` : ne pas les modifier à la main (ils sont réécrits à chaque export).

## Colonnes

| colonne | sens | unité | source |
| --- | --- | --- | --- |
| `pcode`, `gouvernorat` | code du gouvernorat (clé de jointure avec la carte et l'historique) et nom | | |
| `annee`, `mois`, `nom_mois` | mois calendaire | | |
| `campagne` | campagne agricole du mois (septembre → août) | | |
| `pluie_mm` | Pluie du mois | mm | CHIRPS |
| `temp_moy_c` | Température moyenne | °C | NASA POWER |
| `temp_min_c` | Température minimale (minimum absolu du mois) | °C | NASA POWER |
| `temp_max_c` | Température maximale (maximum absolu du mois) | °C | NASA POWER |
| `humidite_air_pct` | Humidité relative de l'air | % | NASA POWER |
| `humidite_sol_0_1` | Humidité du sol dans la zone des racines (0 = sec, 1 = saturé) | 0 à 1 | NASA POWER |
| `rayonnement_kwh_m2_j` | Rayonnement solaire moyen par jour | kWh/m²/jour | NASA POWER |
| `vent_2m_m_s` | Vitesse moyenne du vent à 2 m | m/s | NASA POWER |

Une case vide = valeur non publiée. Les données NASA POWER s'arrêtent en 2025 ; la pluie CHIRPS va jusqu'au
dernier mois disponible de 2026.

Sources : **CHIRPS** (Climate Hazards Group, pluie estimée par satellite et stations, 1981 →) et
**NASA POWER** (températures, humidité, rayonnement, vent, humidité du sol, 1981 → 2025).

## Gouvernorats (normales 1991-2020)

| fichier | gouvernorat | période | pluie par an (mm) | température moyenne (°C) |
| --- | --- | --- | ---: | ---: |
| `climat_TN11_tunis.csv` | Tunis | 1981-2026 | 457 | 18.8 |
| `climat_TN12_ariana.csv` | Ariana | 1981-2026 | 454 | 18.8 |
| `climat_TN13_ben_arous.csv` | Ben Arous | 1981-2026 | 474 | 18.4 |
| `climat_TN14_manouba.csv` | Manouba | 1981-2026 | 485 | 18.8 |
| `climat_TN15_nabeul.csv` | Nabeul | 1981-2026 | 469 | 18.9 |
| `climat_TN16_zaghouan.csv` | Zaghouan | 1981-2026 | 450 | 18.4 |
| `climat_TN17_bizerte.csv` | Bizerte | 1981-2026 | 560 | 18.4 |
| `climat_TN21_beja.csv` | Béja | 1981-2026 | 566 | 17.2 |
| `climat_TN22_jendouba.csv` | Jendouba | 1981-2026 | 758 | 17.2 |
| `climat_TN23_le_kef.csv` | Le Kef | 1981-2026 | 483 | 16.1 |
| `climat_TN24_siliana.csv` | Siliana | 1981-2026 | 438 | 16.6 |
| `climat_TN31_sousse.csv` | Sousse | 1981-2026 | 361 | 19.4 |
| `climat_TN32_monastir.csv` | Monastir | 1981-2026 | 306 | 19.6 |
| `climat_TN33_mahdia.csv` | Mahdia | 1981-2026 | 282 | 19.6 |
| `climat_TN34_sfax.csv` | Sfax | 1981-2026 | 234 | 19.6 |
| `climat_TN41_kairouan.csv` | Kairouan | 1981-2026 | 307 | 18.7 |
| `climat_TN42_kasserine.csv` | Kasserine | 1981-2026 | 305 | 15.8 |
| `climat_TN43_sidi_bouzid.csv` | Sidi Bouzid | 1981-2026 | 202 | 19.1 |
| `climat_TN51_gabes.csv` | Gabès | 1981-2026 | 211 | 20.1 |
| `climat_TN52_medenine.csv` | Médenine | 1981-2026 | 167 | 20.6 |
| `climat_TN53_tataouine.csv` | Tataouine | 1981-2026 | 86 | 20.5 |
| `climat_TN61_gafsa.csv` | Gafsa | 1981-2026 | 150 | 18.7 |
| `climat_TN62_tozeur.csv` | Tozeur | 1981-2026 | 102 | 21.4 |
| `climat_TN63_kebili.csv` | Kébili | 1981-2026 | 94 | 20.8 |

Le climat annuel des modèles d'Ayoub (`data/modelling/data/climat_annuel_ayoub.csv`) n'est pas repris ici :
il est propre à ces modèles (autres sources de pluie, gouvernorat en nom, séparateur `;`).
