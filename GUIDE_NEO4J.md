# Guide Neo4j : installation, données d'entrée, chargement, utilisation

Ce guide explique pas à pas ce qu'il faut installer, ce qu'il faut donner à Neo4j, et comment le projet
s'en sert.

---

## 1. Installer et démarrer Neo4j (une des 3 options)

**Option A : Neo4j Desktop (recommandée pour un projet étudiant)**
1. Télécharger Neo4j Desktop sur neo4j.com/download, puis l'installer.
2. Créer un projet, puis *Add → Local DBMS*. Choisir une version **5.x**, fixer un mot de passe et cliquer sur **Start**.
3. L'adresse de connexion est `bolt://localhost:7687` et l'utilisateur `neo4j`.

**Option B : Docker**
```bash
docker run -d --name neo4j -p 7474:7474 -p 7687:7687 \
  -e NEO4J_AUTH=neo4j/MonMotDePasse123 -v $PWD/data/processed:/import neo4j:5
```
Neo4j Browser est alors accessible sur http://localhost:7474.

**Option C : Neo4j AuraDB Free (dans le cloud, gratuit), utilisée pour ce projet**
Créer une instance sur console.neo4j.io et télécharger le fichier d'identifiants. Ses variables
(`NEO4J_URI=neo4j+s://…`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`, `NEO4J_DATABASE`) peuvent être copiées telles
quelles dans `.env`. Le graphe (environ 7 600 nœuds et 60 000 relations) tient dans les limites d'Aura Free.
La méthode 2 (`LOAD CSV` depuis le dossier import/) n'est pas disponible sur Aura : utiliser la méthode 1 (script Python).

> Aucun plugin n'est nécessaire (ni APOC, ni GDS).

## 2. Connecter le projet à Neo4j

```bash
cp .env.example .env      # sous Windows : copy .env.example .env
```
Puis remplir `.env` :
```
NEO4J_URI=bolt://localhost:7687
NEO4J_USER=neo4j
NEO4J_PASSWORD=MonMotDePasse123
```

## 3. Ce qu'on donne à Neo4j : les données d'entrée

Toutes les données d'entrée sont des fichiers que tu peux modifier, dans `data/inputs/` :

| Fichier | Contenu | Nœuds / relations créés |
|---|---|---|
| `aircraft.csv` | Types d'avion : code OpenAP, piste requise, ETOPS, NAT HLA, Mach possibles… | `Aircraft` |
| *(automatique)* `data/raw/airports.csv`, `runways.csv` | 804 aéroports réels OurAirports (`build_data.py --download`) | `Airport`, `Waypoint`, `AIRWAY`, `CONNECTS_TO` |
| `timezones.csv` | Décalage UTC hiver / été par pays | propriétés de `Airport` |
| `airspaces.json` | Espaces aériens réglementés (polygones lon/lat, niveaux) | `Airspace`, `LOCATED_IN` |
| `regulations.csv` | Réglementations (fermetures, ETOPS, couvre-feux, EU ETS, CE 261…) | `Regulation` |
| `regulation_targets.csv` | À quoi chaque règle s'applique (espace aérien, aéroport, groupe EEE / hors EEE) | `APPLIES_TO` |
| `aircraft_regulations.csv` | Règles auxquelles chaque avion est soumis | `(Aircraft)-[:SUBJECT_TO]->(Regulation)` |
| `constraints.csv` | **Contraintes explicites** (attribut, opérateur, valeur, unité, dure ou souple) | `Constraint`, `IMPOSES` |
| `weather_scenarios.csv` | Scénarios météo / climatiques (hiver, été) | `WeatherScenario` |
| `weather_zones.json` | Zones de turbulence / d'orages par scénario | `WeatherZone`, `PART_OF`, `EXPOSED_TO` |
| `winds_<saison>.csv` *(optionnel)* | Vents réels (lat, lon, fl, u_kt, v_kt), par exemple extraits d'ERA5 | propriétés `u_<saison>_<FL>` des `Waypoint` |
| `routes.csv` | Itinéraires : vols, rotation, circuit (avion, passagers, début, durée max) | `Route`, `OPERATED_BY` |
| `legs.csv` | Tronçons planifiés (origine, destination, horaires, passagers) | `Leg`, `HAS_LEG`, `DEPARTS_FROM`, `ARRIVES_AT`, `NEXT_LEG` |
| `circuit_stops.csv` | Escales d'un circuit (séjour min/max, fenêtre d'arrivée, ordre du catalogue) | `CALLS_AT` |
| `route_regulations.csv` | Règles propres à un itinéraire (contrat du circuit) | `(Route)-[:SUBJECT_TO]->(Regulation)` |

Le script `scripts/build_data.py` transforme ces entrées en fichiers CSV prêts à charger, un par type de
nœud et de relation, dans `data/processed/`.

## 4. Charger le graphe dans Neo4j (2 méthodes)

**Méthode 1, recommandée : script Python** (pilote officiel `neo4j`)
```bash
python scripts/build_data.py --download   # prépare data/processed/*.csv
python scripts/load_kg.py --reset         # vide la base puis charge tout (environ 1 min)
```
Le script affiche le nombre de nœuds et de relations par type. Les valeurs attendues sont environ
**804 Airport, 6 627 Waypoint, 51 334 AIRWAY, 27 Constraint, 7 Route, 11 Leg**.

**Méthode 2 : Cypher pur dans Neo4j Browser**
1. Copier `data/processed/*.csv` dans le dossier **import** de la base. Dans Neo4j Desktop, il s'ouvre par
   *… → Open folder → Import*.
2. Dans Neo4j Browser, exécuter `neo4j/01_schema.cypher` (contraintes d'unicité), puis `neo4j/02_import.cypher`.
   Il faut préfixer chaque bloc `CALL { … } IN TRANSACTIONS` par `:auto`. Avec cypher-shell, le fichier
   s'exécute tel quel :
   `cypher-shell -u neo4j -p MonMotDePasse123 -f neo4j/02_import.cypher`.

## 5. Vérifier dans Neo4j Browser

```cypher
// Nombre de nœuds par type
MATCH (n) RETURN labels(n)[0] AS type, count(*) AS n ORDER BY n DESC;

// Visualiser une rotation et ses escales
MATCH p = (r:Route {id: 'ROT_ORY_A320'})-[:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM|ARRIVES_AT]->(a:Airport) RETURN p;

// Règles et contraintes imposées à l'A320
MATCH p = (:Aircraft {code: 'A320'})-[:SUBJECT_TO]->(:Regulation)-[:IMPOSES]->(:Constraint) RETURN p;

// Aéroports compatibles avec l'A380 (piste)
MATCH (:Aircraft {code: 'A388'})-[k:COMPATIBLE_WITH]->(p:Airport) RETURN p.icao, p.name, k.runway_margin_m LIMIT 25;
```
Toutes les requêtes du projet (30) sont dans `neo4j/03_queries.cypher`, avec les paramètres d'exemple.

## 6. Optimiser et utiliser le tableau de bord

```bash
python scripts/run_experiments.py                # hiver : optimise tous les itinéraires et écrit les résultats dans Neo4j
python scripts/run_experiments.py --season ete   # été
python scripts/make_figures.py                   # figures (results/*.png)
uvicorn backend.main:app --port 8000             # API FastAPI
cd frontend && npm install && npm run dev        # tableau de bord React sur http://localhost:5173
```
Après optimisation, Neo4j contient en plus :
- les indicateurs dans chaque `Leg` (FL, Mach, carburant, CO₂, temps bloc, inconfort, horaires optimisés, conformité) ;
- `(Leg)-[:PASSES_THROUGH {seq}]->(Waypoint)` : la trajectoire ;
- `(Leg)-[:CROSSES]->(Airspace | WeatherZone)` : les zones traversées ;
- `(Leg)-[:SUBJECT_TO]->(Regulation)` et `(Route)-[:SUBJECT_TO]->(Regulation)` : les règles applicables ;
- les indicateurs agrégés dans chaque `Route`.

Exemple de requête après optimisation : **contraintes applicables à un avion sur une route donnée**
```cypher
:param rid => 'VOL_CDG_DXB'
// puis exécuter la requête « route_constraints » de neo4j/03_queries.cypher
```

## 7. Modifier ou ajouter des données

- **Un avion** : ajouter une ligne à `aircraft.csv`. Le `openap_code` doit exister dans OpenAP
  (`python -c "from openap import prop; print(prop.available_aircraft())"`). Ajouter aussi ses règles dans
  `aircraft_regulations.csv`.
- **Une règle** : une ligne dans `regulations.csv`, ses cibles dans `regulation_targets.csv`, et ses contraintes
  dans `constraints.csv` (`source_type=Regulation`, `source=<id>`).
- **Une zone météo** : une entrée dans `weather_zones.json` avec le `scenario` (`WS_HIVER` ou `WS_ETE`).
- **Une rotation ou un vol** : une ligne dans `routes.csv` et ses tronçons dans `legs.csv`.
- **Un circuit** : une ligne `CIRCUIT` dans `routes.csv` (`start_local`, `max_duration_h`), les escales dans
  `circuit_stops.csv` et le contrat dans `route_regulations.csv`.

Ensuite : `python scripts/build_data.py`, puis `python scripts/load_kg.py --reset`.

## 8. Dépannage

| Message | Cause et solution |
|---|---|
| `Neo4j n'est pas configuré` | Le fichier `.env` est absent : voir l'étape 2 |
| `AuthError` / `Unauthorized` | Mauvais mot de passe dans `.env` |
| `ServiceUnavailable` / `Connection refused` | La base n'est pas démarrée (bouton *Start*) ou le port 7687 est bloqué |
| `Couldn't load the external resource at: file:///…csv` (méthode 2) | Les CSV ne sont pas dans le dossier `import/` de la base |
| Chargement lent | Normal la première fois (51 000 segments) ; `--reset` repart d'une base vide |

> Mode test sans serveur (développement uniquement) : `KG_BACKEND=kuzu python scripts/load_kg.py` exécute
> les mêmes requêtes Cypher sur une base embarquée Kùzu (`pip install kuzu`). Ce mode m'a servi à tester le
> projet ; pour le rendu, il faut utiliser Neo4j.
