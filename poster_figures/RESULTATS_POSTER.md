# AeroNav — résultats et figures pour le poster

Résultats issus de `scripts/run_experiments.py` (hiver et été) et `scripts/make_figures.py`.
Captures du tableau de bord en résolution x2 dans `ui/`, figures matplotlib dans `resultats/`.

## Figures proposées par section

| Section du poster | Figure | Légende proposée |
|---|---|---|
| Thématique choisie | `ui/06_graphe_neo4j__01_types_de_n_uds_nombre_d_instances_et_rel.png` | Graphe de connaissances Neo4j : avions, aéroports, waypoints, espaces aériens, zones météo, règles et contraintes. |
| Description des données | `ui/01_accueil__01..04_*.png` (chiffres clés) | 804 aéroports réels, 21 règles / 27 contraintes, 12 zones météo, 6 627 waypoints (grille 1°). |
| Description des données | `ui/02_avion_A350__00_page_complete.png` | Fiche avion A350-900 : caractéristiques et aéroports compatibles (447). |
| Modèle 1 – routage | `resultats/carte_LFPG_KJFK_hiver.png` ou `ui/03_routes_CDG_JFK__01_panel.png` | Route météo-optimale Paris-CDG → New York-JFK (hiver) contre l'orthodromie. |
| Modèle 1 – routage | `resultats/pareto_FL_mach_LFPG_KJFK.png` | Balayage niveau de vol × Mach : meilleur couple FL390 / M0.85 (57,2 t). |
| Modèle 1 – contraintes | `resultats/carte_LFPG_OMDB.png` | Paris → Dubaï : contournement des espaces fermés (Iran, Irak, Syrie). |
| Modèle 2 – rotation | `ui/04_rotation__09_programme_de_la_journee.png` | Rotation A320 sur une journée : programme, plan optimisé (OR-Tools), Mach fixe 0,78 et déroutement après le couvre-feu. |
| Modèle 2 – rotation | `resultats/sensibilite_rotation.png` | Coût de la rotation selon le retard initial : optimisé contre Mach fixe. |
| Modèle 3 – circuit | `resultats/carte_circuit.png` ou `ui/05_circuit__08_carte_du_circuit.png` | Circuit méditerranéen ordonné par CP-SAT. |
| Validation | `ui/07_validation__01_violations_reglementaires.png` | Violations réglementaires sans et avec le graphe de connaissances. |
| Validation | `ui/07_validation__02_couplage_graphe_de_connaissances_ro.png` | Coût et conformité : solveurs seuls contre solveurs + graphe. |

## Résultats chiffrés (hiver sauf mention)

**Modèle 1 — routage météo-optimal (A350-900)**
- Paris-CDG → New York-JFK : −12,5 % de carburant (71,5 t → 62,5 t, soit −8,9 t), −28,2 t de CO₂, −62 min de temps bloc (536 → 474 min), −9 748 € ; meilleur couple FL390 / M0.85 → 57,2 t.
- Retour JFK → CDG : −0,3 % (jet-stream déjà favorable sur l'orthodromie).
- Été : CDG → JFK −0,6 %, JFK → CDG −2,9 % (−4,9 t de CO₂).
- Paris → Dubaï : la route de référence est déjà optimale (0 %) ; la route « confort » évite 47 min·sévérité de turbulence pour +0,73 t de carburant.
- A320 sur Paris → New York : vol refusé (aucune route conforme NAT HLA / ETOPS / rayon d'action).
- Temps de calcul : 25 à 36 s par vol.

**Modèle 2 — rotation A320 (PLNE, SCIP)**
- Sans retard : 30 282 € contre 30 436 € à Mach fixe 0,78.
- Retard de 25 min sur L5 : 33 553 € contre 74 024 € (le Mach fixe provoque un déroutement par couvre-feu) → −55 %.
- Retard de 10 min sur L6 : 31 199 € contre 71 436 €. Seuil de bascule ≈ 25 min (L5) et ≈ 10–14 min (L6).

**Modèle 3 — circuit d'escales (CP-SAT)**
- 7 escales, LFPO → LIRF → LGAV → HECA → DTTA → GMMX → LPPT → LFPO.
- 39,3 t de carburant contre 58,9 t dans l'ordre du catalogue (−33 %), 9 406 km contre 15 030 km, 124 t de CO₂ contre 186 t, 58 131 € contre 89 164 €.

**Apport du graphe de connaissances (couplage)**
- Sans le graphe, les mêmes solveurs produisent 14 violations réglementaires ; avec le graphe : 0.
- Paris → Dubaï : 3 violations (survol de l'Iran, de l'Irak et de la Syrie).
- A320 → JFK : 4 violations (réservoirs, rayon d'action, NAT HLA, MTOW) → vol refusé avec le graphe.
- Rotation : L5 +25 min, 71 826 € → 31 975 € ; L6 +10 min, 70 645 € → 30 649 € (déroutements évités).
- Circuit : 2 violations (plage horaire 08:00–20:00, couvre-feu) → 0.
