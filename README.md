# Tableau de bord d'aide à la navigation aérienne
### Graphe de connaissances Neo4j + recherche opérationnelle (NetworkX, OR-Tools) + API FastAPI + tableau de bord React

Ce projet transpose à l'aérien le sujet « aide à la navigation maritime pour un paquebot ». On garde la même
démarche, terme à terme : navire → **avion**, port d'escale → **aéroport**, route → **itinéraire**,
leg → **tronçon entre deux escales**.

Les données sont structurées dans **Neo4j** sous forme de graphe de connaissances. Il représente explicitement
les avions, les aéroports, les itinéraires et leurs tronçons, les zones météo, les réglementations **et les
contraintes associées**. Quatre modèles de recherche opérationnelle s'appuient sur ce graphe. Un tableau de
bord interactif sert à la décision.

👉 **Installation de Neo4j, données à fournir, chargement : voir [GUIDE_NEO4J.md](GUIDE_NEO4J.md).**

---

## 1. Lancement

**Prérequis :** Python 3.10 ou plus, Node.js 18 ou plus, une base Neo4j 5 (Desktop, Docker ou **AuraDB**).

```bash
# 1. Python : dépendances et connexion Neo4j
pip install -r requirements.txt
#    Identifiants : cp .env.example .env, puis le remplir (.env n'est jamais versionné)

# 2. Graphe de connaissances et optimisation
python scripts/build_data.py --download      # données d'entrée -> CSV pour Neo4j
python scripts/load_kg.py --reset            # construction du graphe dans Neo4j (environ 1 à 3 min sur Aura)
python scripts/run_experiments.py            # optimisation de tous les itinéraires (hiver), résultats écrits dans Neo4j
python scripts/run_experiments.py --season ete
python scripts/make_figures.py               # figures PNG (rapport)

# 3. API FastAPI (terminal 1)
uvicorn backend.main:app --reload --port 8000      # documentation : http://localhost:8000/docs

# 4. Tableau de bord React (terminal 2)
cd frontend
npm install
npm run dev                                         # http://localhost:5173
```

**Production (serveur Node.js) :** `cd frontend && npm run build && npm start`, puis ouvrir http://localhost:3000.
Express sert l'application compilée et relaie `/api` vers FastAPI ; l'adresse se règle avec `API_URL`.

**Un seul conteneur (site + API) :** `docker build -t aeronav . && docker run -p 7860:7860 --env-file .env aeronav`, puis
ouvrir http://localhost:7860. C'est la version déployée sur Render. `AERONAV_CTX_CACHE` (1 dans l'image, 16 par défaut) fixe le nombre de graphes
de routage gardés en mémoire, environ 110 Mo chacun.

### Fonctionnement sans Neo4j

Si Neo4j ne répond pas (arrêt, instance Aura en pause, coupure réseau, `.env` absent), l'API bascule sur un graphe
local en mémoire (`src/localkg.py`), construit depuis `data/processed/` et `data/local/state.json`. Il exécute les mêmes
requêtes Cypher : solveurs, tableau de bord et explorateur fonctionnent à l'identique. La bascule est signalée dans le
journal du serveur. Une reconnexion est tentée toutes les 60 s ; les enregistrements faits entre-temps
(`data/local/pending.jsonl`) sont alors rejoués dans Neo4j. `scripts/load_kg.py` exige toujours une vraie base Neo4j.

## Architecture applicative

```
 Navigateur ──> React (Vite, React Router, Tailwind, Lucide, Leaflet, Recharts)
                   │  /api  (proxy Vite en dév., Express en prod.)
                   ▼
              FastAPI (backend/) ──> modèles RO (src/)  NetworkX · OR-Tools SCIP · OR-Tools CP-SAT
                   │                         │
                   └──── Cypher ───> Neo4j AuraDB <── écriture des résultats (Leg, Route, CROSSES…)
```

| Routeur FastAPI | Points d'accès |
|---|---|
| `system` | `GET /api/health` (connexion, nombre de nœuds), `GET /api/meta` (avions, saisons, règles, scénarios, itinéraires) |
| `aircraft` | `GET /api/aircraft`, `GET /api/aircraft/{code}` (fiche, règles, contraintes, aéroports compatibles) |
| `network` | `GET /api/airports`, `GET /api/airports/{icao}`, `GET /api/map/layers` (espaces, zones météo, vent) |
| `itineraries` | `GET /api/itineraries`, `GET /api/itineraries/{id}` (tronçons, contraintes, zones sensibles, escales) |
| `optimize` | `POST /api/optimize/flight`, `/flight/save`, `/sweep`, `/rotation`, `/circuit` |
| `graph` | `GET /api/graph/schema`, `GET /api/graph/queries`, `POST /api/graph/query` (catalogue, lecture seule) |
| `validation` | `GET /api/validation?season=` |

| Page React (React Router) | Contenu |
|---|---|
| `/` Accueil | Présentation, indicateurs du graphe, résultats clés, modules |
| `/aircraft/:code` Avions | Fiche avion, contraintes, réglementations, carte des aéroports compatibles |
| `/routes` Routes | Modèle 1 : scénarios, carte, indicateurs, alertes, conformité, profil de vent, Pareto, FL × Mach, enregistrement dans Neo4j |
| `/rotation` Rotation | Modèle 2 : aléas, créneau ATC, indicateurs, carte des escales, Gantt avec couvre-feu, sensibilité |
| `/circuit` Circuit | Modèle 3 : ordre optimisé contre catalogue, carte numérotée, itinéraire jour par jour |
| `/graph` Graphe | Schéma Neo4j, relations, explorateur des 30 requêtes Cypher |
| `/validation` Validation | Couplage avec et sans graphe, résultats des 3 modèles, hiver et été |

Le panneau **Paramètres** (saison, prix, règles actives, évitement des orages) s'applique à toutes les pages.

---

## 2. Correspondance avec la description du projet

| Description du projet | Réalisation |
|---|---|
| Type de véhicule et caractéristiques techniques | `Aircraft` (A320, A350-900, A380) : données OpenAP (masses, Mach, plafond, rayon d'action, moteurs) + `data/inputs/aircraft.csv` (piste requise, ETOPS, NAT HLA) |
| Ports d'escale | `Airport` : 804 aéroports réels (OurAirports), piste, pays, EEE, fuseau horaire, temps d'escale minimal |
| Réglementation internationale **et locale** | 21 `Regulation`. Internationales : OACI NAT HLA, RVSM, ETOPS, CORSIA, zones de conflit EASA. Européennes : EU ETS, CE 261, Eurocontrol. Locales : couvre-feux d'Orly et de Francfort. Compagnie / contrat : temps d'escale, conditions du circuit |
| Conditions météorologiques **et climatiques** | 2 `WeatherScenario` saisonniers (hiver : jet-stream fort ; été : jet-stream faible, orages convectifs) ; vents à 4 niveaux de vol sur 6 627 `Waypoint` ; 12 `WeatherZone` (turbulence, orages) |
| Performances : consommation, temps de trajet, confort | Consommation OpenAP + traînée d'onde, intégration de la masse, réserves, temps bloc, CO₂, indice d'inconfort (minutes × sévérité de turbulence) |
| Outil d'aide à la décision qui optimise les choix de navigation | Choix de la route, du niveau de vol, du Mach, des horaires, de l'ordre des escales |
| Représenter **explicitement** navires, ports, routes, zones météo, réglementations **et contraintes associées** | Nœuds `Aircraft, Airport, Route, Leg, WeatherScenario, WeatherZone, Airspace, Regulation, **Constraint**` (27 contraintes explicites : attribut, opérateur, valeur, unité, dure ou souple) |
| Nœuds Ship, Port, Regulation, WeatherZone, Route, Leg | `Aircraft`, `Airport`, `Regulation`, `WeatherZone`, `Route` (itinéraire), `Leg` (tronçon entre deux escales) |
| Relations DEPARTS_FROM, ARRIVES_AT, CROSSES, SUBJECT_TO, APPLIES_TO | `(Leg/Route)-[:DEPARTS_FROM / ARRIVES_AT]->(Airport)`, `(Leg)-[:CROSSES]->(Airspace / WeatherZone)`, `(Aircraft / Route / Leg)-[:SUBJECT_TO]->(Regulation)`, `(Regulation)-[:APPLIES_TO]->(Airspace / Airport)`, plus `IMPOSES`, `COMPATIBLE_WITH`, `HAS_LEG`, `NEXT_LEG`, `CALLS_AT`, `PASSES_THROUGH`, `PART_OF`… |
| Interroger les contraintes applicables à un navire sur une route donnée | Requête `route_constraints` (UNION de 6 chemins : avion, itinéraire, escales, escales du circuit, espaces traversés, zones météo traversées) |
| Filtrer les ports compatibles avec ses caractéristiques techniques | `(Aircraft)-[:COMPATIBLE_WITH {runway_margin_m}]->(Airport)` ; requêtes `compatible_airports` et `incompatible_route_airports` |
| Identifier les zones réglementaires ou météorologiques sensibles | `route_sensitive_zones`, `weather_exposure`, `forbidden_airspaces`, alertes du tableau de bord |
| Requêtes Cypher qui extraient les données des modèles et alimentent le tableau de bord | 30 requêtes cataloguées (`src/queries.py`, `neo4j/03_queries.cypher`) : Fiche, Filtrage, Contraintes, Extraction, Alertes, Analyse |
| Modèle : routage météo-optimal | **Modèle 1** : plus court chemin multi-objectif sous contraintes (NetworkX) + choix du niveau de vol et du Mach |
| Modèle : ordonnancement des escales sous contraintes de temps | **Modèle 3** : circuit multi-escales (TSP avec fenêtres de temps) avec OR-Tools CP-SAT |
| Modèle : arbitrage vitesse / consommation / horaires | **Modèle 2** : programme linéaire en nombres entiers (PLNE) sur une rotation, avec OR-Tools SCIP |
| Modèle : vérification de conformité réglementaire | **Modèle 4** : contrôle de chaque nœud `Constraint` sur les routes calculées |
| Multi-objectif : carburant, durée, émissions, sécurité, satisfaction des passagers | Somme pondérée normalisée et fronts de Pareto (CO₂ / inconfort, durée / carburant) ; sécurité = orages en contrainte dure ou en objectif ; satisfaction = retards, indemnisations, confort, horaires de départ |
| OR-Tools / NetworkX en interaction avec Neo4j | Neo4j → Cypher → solveurs → résultats réécrits dans Neo4j (`src/pipeline.py`) |
| Tableau de bord connecté à Neo4j et aux solveurs | React (7 pages, React Router) ↔ API FastAPI (7 routeurs) ↔ Neo4j et solveurs |
| Fiche navire | Page « Avions » : caractéristiques, contraintes, aéroports compatibles |
| Carte des routes et escales | Cartes Leaflet des pages « Routes », « Rotation » et « Circuit » |
| Indicateurs de performance | Carburant, CO₂, coût, temps bloc, inconfort, ponctualité, déroutements, indemnisations |
| Alertes météo et réglementaires | Tableaux d'alertes et de conformité, avertissements sur l'orthodromie |
| Scénarios d'optimisation comparables | 6 scénarios + un scénario personnalisé, saison, règles activables, Mach fixe vs optimisé, catalogue vs optimisé |
| Validation sur cas réalistes ; intérêt du couplage graphe + RO | `run_experiments.py` : 5 vols, 1 rotation, 1 circuit, 2 saisons, et une expérience **avec / sans le graphe** (§5) |

---

## 3. Schéma du graphe

```
(Route)-[:HAS_LEG {seq}]->(Leg)-[:NEXT_LEG]->(Leg)
(Route)-[:OPERATED_BY]->(Aircraft)          (Route)-[:CALLS_AT {séjour, fenêtre}]->(Airport)
(Route|Leg)-[:DEPARTS_FROM|ARRIVES_AT]->(Airport)
(Leg)-[:CROSSES]->(Airspace|WeatherZone)    (Leg)-[:PASSES_THROUGH {seq}]->(Waypoint)
(Aircraft|Route|Leg)-[:SUBJECT_TO]->(Regulation)-[:APPLIES_TO]->(Airspace|Airport)
(Regulation|WeatherZone)-[:IMPOSES]->(Constraint)
(Aircraft)-[:COMPATIBLE_WITH {runway_margin_m}]->(Airport)
(WeatherZone)-[:PART_OF]->(WeatherScenario)
(Waypoint)-[:AIRWAY]->(Waypoint)   (Airport)-[:CONNECTS_TO]->(Waypoint)
(Waypoint)-[:LOCATED_IN]->(Airspace)   (Waypoint)-[:EXPOSED_TO]->(WeatherZone)
```

## 4. Modèles de recherche opérationnelle

**Modèle 1 : routage météo-optimal** (`src/routing.py`, NetworkX)
- **Graphe** : grille de waypoints à 1°, voisinage à 16, arcs orientés (le vent rend les coûts dépendants du sens).
- **Coût d'un arc**, pour FL et Mach donnés :
  - vitesse sol GS = √(TAS² − vent_travers²) + vent_arrière ;
  - temps t = d / GS ;
  - carburant = FF(masse, M, FL) · t ;
  - CO₂ = 3,16 × carburant ;
  - coût € = carburant + CO₂ (EU ETS ou CORSIA) + temps ;
  - inconfort = sévérité · t.
- **Contraintes dures, déduites par Cypher** :
  - waypoints **et segments** dans un espace interdit à l'avion ;
  - NAT HLA si l'avion n'est pas approuvé ;
  - ETOPS : distance au dégagement compatible ≤ t_ETOPS × vitesse sur un moteur ;
  - orages.
- **Objectif** : min Σ_k w_k f_k / f_k^ref. Résolu par Dijkstra pour chaque couple (FL, Mach).
- **Précision** :
  - lissage « any-angle » après Dijkstra : les waypoints successifs sont reliés par des segments
    orthodromiques directs si le raccourci est légal (intersection exacte avec les polygones interdits ou
    orageux, rayon ETOPS vérifié tous les 25 km) et pas plus coûteux selon les mêmes poids, vent compris.
    Le détour dû à la grille disparaît (Paris → New York : orthodromie 5 834 km, route de distance minimale 5 835 km) ;
  - chaque segment final est intégré tous les 25 km : vent (vitesse sol), part du temps passé en zone de
    turbulence ou d'orage ; le vent des arcs de la grille est intégré par la règle de Simpson ;
  - masse intégrée par pas de 5 min, quelle que soit la longueur des segments ;
  - montée et descente explicites au-dessus de 3 000 ft (profils OpenAP WRAP : CAS puis Mach constants,
    vitesses verticales types) au lieu d'une croisière fictive ; un niveau de vol plus élevé coûte donc
    davantage de carburant de montée ;
  - les tracés suivent l'orthodromie de chaque segment (point tous les ~100 km).
- **Pareto** : par sommes pondérées et par énumération des couples FL × Mach.

**Modèle 2 : arbitrage vitesse / consommation / horaires** (`src/schedule.py`, PLNE OR-Tools SCIP)
- **Variables** : Mach par tronçon (binaires), départs et arrivées, réduction du temps d'escale, retards,
  indicateurs CE 261 et déroutement.
- **Contraintes** :
  - horaires programmés et retards subis ;
  - créneau ATC ;
  - temps d'escale minimal ;
  - couvre-feux lus dans les nœuds `Constraint`.
- **Objectif** : carburant + CO₂ + retards + indemnisations + déroutements.

**Modèle 3 : ordonnancement des escales sous contraintes de temps** (`src/circuit.py`, OR-Tools CP-SAT)
- **Problème** : circuit hamiltonien (`AddCircuit`) entre la base et les escales (`CALLS_AT`). Les coûts sont
  **asymétriques** (vent), calculés par le modèle 1 avec un Dijkstra par escale.
- **Contraintes** :
  - durée de séjour minimale et maximale ;
  - fenêtre d'arrivée (événement à Athènes) ;
  - départs entre 08:00 et 20:00 locales (`C_DEP_WINDOW`), avec gestion des fuseaux horaires ;
  - couvre-feux ;
  - durée maximale du circuit.
- **Objectif** : coût des vols + poids × inconfort (+ poids × durée).

**Modèle 4 : vérification de conformité** (`src/compliance.py`)
Chaque `Constraint` applicable est évaluée sur la route calculée : conforme, non conforme, coût appliqué, ou
renvoyée au modèle 2 ou 3. Le résultat est écrit dans `Leg.compliant`.

## 5. Principaux résultats

| Cas (hiver) | Résultat |
|---|---|
| A350 Paris-CDG → New York-JFK | Route météo-optimale : **−12,5 % de carburant** (−8,9 t, −28,2 t de CO₂) et −62 min par rapport à la route de distance minimale (quasi orthodromique). À FL390, la consommation descend à 57,2 t |
| Même vol en été | Jet-stream faible : le gain tombe à **−0,6 %**, ce qui montre l'effet des conditions climatiques |
| A350 / A380 CDG → Dubaï | L'orthodromie viole 3 contraintes (Syrie, Irak, Iran) ; la route optimisée est conforme. La route « confort » évite 47 min·sévérité de turbulence pour +0,73 t |
| A320 CDG → JFK | **Aucune route conforme** (NAT HLA, ETOPS 60 min) : le vol est refusé et le graphe explique pourquoi |
| Rotation A320 (6 tronçons), sans perturbation | Mach 0,76 sur 5 tronçons, 0,80 sur le dernier pour tenir l'horaire : 30,3 k€ contre 30,4 k€ à Mach fixe |
| Rotation, retard de 25 min sur ORY→TUN | **33,6 k€ contre 74,0 k€** : à Mach fixe, l'avion est dérouté (couvre-feu d'Orly) ; l'optimisation l'évite. Au-delà d'environ 25 min, le déroutement devient inévitable |
| Circuit Méditerranée 8 jours (A320) | Ordre optimisé (Rome → Athènes → Le Caire → Tunis → Marrakech → Lisbonne) : **39,3 t contre 58,9 t** pour l'ordre du catalogue (**−33 %**), en respectant toutes les fenêtres horaires |

Les montées et descentes explicites allongent chaque tronçon court d'environ 5 min et 0,4 t (A320) : le
seuil de retard rattrapable avant le couvre-feu d'Orly passe d'environ 35 à 25 min sur ORY→TUN et à 10 min
sur le dernier tronçon. Les cas de l'expérience B sont choisis sous ces seuils.

**Intérêt du couplage graphe + RO** (`results/validation_couplage.csv`) : on fait tourner les mêmes solveurs
**sans** les contraintes issues du graphe.
- **Paris → Dubaï** : la route trouvée traverse l'Iran, l'Irak et la Syrie (3 violations).
- **A320 → New York** : une route est proposée, mais elle viole 4 contraintes (NAT HLA, rayon d'action,
  carburant, masse).
- **Rotation** : sans les couvre-feux, deux perturbations sur quatre (L5 +25 min, L6 +10 min) se terminent par un déroutement, soit
  environ **+40 k€** à chaque fois.
- **Circuit** : le planning obtenu contient 2 violations (départ hors plage, arrivée pendant le couvre-feu).

Avec le graphe, toutes les solutions sont conformes : le graphe apporte les contraintes, la RO apporte
l'optimalité.

## 6. Données, hypothèses, limites

- **Données réelles** : aéroports et pistes (OurAirports), performances des avions (OpenAP, TU Delft).
- **Météo** : par défaut, un champ de vent analytique réaliste pour chaque saison. On peut le remplacer par de
  **vraies données ERA5 ou GFS** en déposant `data/inputs/winds_<saison>.csv`. Les zones de turbulence et
  d'orages sont des scénarios.
- **Réglementation** : les polygones sont simplifiés. Les statuts des zones de conflit sont des hypothèses de
  scénario (bulletins CZIB de l'EASA), à vérifier à la date de l'étude ; ils sont activables dans le tableau de bord.
- **Économie** (barre latérale) : kérosène 0,80 €/kg, CO₂ 75 €/t (EU ETS) ou 15 €/t (CORSIA),
  coût horaire 35 €/min, retard 100 €/min, déroutement 40 k€.
- **Limites** :
  - réseau de grille à 1° pour la recherche (le lissage supprime l'essentiel du détour, sans garantir
    l'optimum continu) ;
  - profils de montée et de descente types (OpenAP WRAP), sans vent pendant ces phases ;
  - niveau de vol constant pendant le vol ;
  - Pareto par sommes pondérées (seulement les points supportés).
- **Pistes d'amélioration** :
  - ERA5 et trajectoires réelles OpenSky ;
  - FL variable (montée par paliers) ;
  - ε-contrainte ;
  - extension à une flotte (affectation des avions).

## 7. Arborescence

```
data/inputs/      DONNÉES D'ENTRÉE MODIFIABLES (voir GUIDE_NEO4J.md §3)
data/raw/         OurAirports (téléchargé)
data/processed/   CSV générés pour Neo4j (un par type de nœud / relation)
neo4j/            01_schema.cypher, 02_import.cypher (LOAD CSV), 03_queries.cypher (30 requêtes)
src/              config, geo, weather, performance, kg (Neo4j), queries,
                  routing (M1), schedule (M2), circuit (M3), compliance (M4), pipeline
scripts/          build_data, load_kg, run_experiments, make_figures, export_cypher
backend/          API FastAPI (main.py, core.py, schemas.py, routers/)
frontend/         tableau de bord React + serveur Node.js (server.js)
results/          résultats de validation (CSV, PNG), hiver et été
```
