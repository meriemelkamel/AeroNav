"""Catalogue des requêtes Cypher du projet (Neo4j 5).

Catégories :
  Fiche       : alimentent le tableau de bord (fiche avion, itinéraires...)
  Filtrage    : aéroports compatibles avec les caractéristiques techniques de l'avion
  Contraintes : contraintes applicables à un avion sur une route donnée
  Extraction  : données et contraintes fournies aux modèles d'optimisation
  Alertes     : zones réglementaires ou météorologiques sensibles
  Analyse     : statistiques sur le graphe
"""
from . import config as C

_LEG_COLS = """l.id AS leg, h.seq AS seq, l.number AS number, o.icao AS origin, d.icao AS dest,
       o.lat AS olat, o.lon AS olon, d.lat AS dlat, d.lon AS dlon, l.sched_dep AS sched_dep, l.sched_arr AS sched_arr,
       l.pax AS pax, l.status AS status, l.fl AS fl, l.mach AS mach, l.dist_km AS dist_km, l.block_min AS block_min,
       l.fuel_kg AS fuel_kg, l.co2_kg AS co2_kg, l.cost_eur AS cost_eur, l.turbulence_min AS turbulence_min,
       l.compliant AS compliant, l.opt_dep AS opt_dep, l.opt_arr AS opt_arr, l.delay_min AS delay_min, l.wkt AS wkt"""

Q = {
    # =============================================================== Fiche ===
    "aircraft_list": ("Fiche", "Types d'avion",
        "MATCH (a:Aircraft) RETURN a.code AS code, a.name AS name ORDER BY code"),
    "aircraft_card": ("Fiche", "Caractéristiques techniques d'un avion",
        """MATCH (a:Aircraft {code: $ac})
RETURN a.code AS code, a.name AS name, a.engines AS engines, a.engine_model AS engine_model, a.mtow_kg AS mtow_kg,
       a.oew_kg AS oew_kg, a.max_fuel_kg AS max_fuel_kg, a.mmo AS mmo, a.mach_cruise AS mach_cruise,
       a.ceiling_ft AS ceiling_ft, a.range_km AS range_km, a.pax_max AS pax_max, a.pax_typical AS pax_typical,
       a.runway_req_m AS runway_req_m, a.etops_min AS etops_min, a.oei_speed_kt AS oei_speed_kt, a.nat_hla AS nat_hla,
       a.rvsm AS rvsm, a.lto_fuel_kg AS lto_fuel_kg, a.taxi_min AS taxi_min, a.mach_options AS mach_options,
       a.openap_code AS openap_code"""),
    "routes_list": ("Fiche", "Itinéraires (Route) enregistrés dans le graphe",
        """MATCH (r:Route)-[:OPERATED_BY]->(a:Aircraft)
RETURN r.id AS id, r.type AS type, r.name AS name, a.code AS aircraft, r.pax AS pax, r.status AS status,
       r.fuel_kg AS fuel_kg, r.cost_eur AS cost_eur, r.compliant AS compliant ORDER BY type, id"""),
    "route_legs": ("Fiche", "Tronçons (Leg) d'un itinéraire, avec escales",
        f"""MATCH (r:Route {{id: $rid}})-[h:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(o:Airport), (l)-[:ARRIVES_AT]->(d:Airport)
RETURN {_LEG_COLS}
ORDER BY seq"""),
    "airport_info": ("Fiche", "Informations sur un aéroport",
        """MATCH (p:Airport {icao: $icao})
RETURN p.icao AS icao, p.iata AS iata, p.name AS name, p.city AS city, p.country AS country, p.lat AS lat,
       p.lon AS lon, p.runway_m AS runway_m, p.eea AS eea, p.type AS type, p.min_turnaround_min AS min_turnaround_min,
       p.utc_offset_hiver AS utc_offset_hiver, p.utc_offset_ete AS utc_offset_ete"""),
    # ============================================================ Filtrage ===
    "compatible_airports": ("Filtrage", "Aéroports compatibles avec les caractéristiques techniques de l'avion",
        """MATCH (a:Aircraft {code: $ac})-[k:COMPATIBLE_WITH]->(p:Airport)
RETURN p.icao AS icao, p.iata AS iata, p.name AS name, p.city AS city, p.country AS country, p.lat AS lat,
       p.lon AS lon, p.runway_m AS runway_m, k.runway_margin_m AS marge_piste_m, p.eea AS eea ORDER BY icao"""),
    "incompatible_route_airports": ("Filtrage", "Escales d'un itinéraire incompatibles avec son avion",
        """MATCH (r:Route {id: $rid})-[:OPERATED_BY]->(a:Aircraft), (r)-[:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM|ARRIVES_AT]->(p:Airport)
WHERE NOT EXISTS { MATCH (a)-[:COMPATIBLE_WITH]->(p) }
RETURN DISTINCT p.icao AS icao, p.name AS name, p.runway_m AS runway_m, a.runway_req_m AS piste_requise_m"""),
    # ========================================================= Contraintes ===
    "aircraft_regulations": ("Contraintes", "Réglementations auxquelles un avion est soumis",
        """MATCH (a:Aircraft {code: $ac})-[:SUBJECT_TO]->(r:Regulation)
RETURN r.id AS id, r.name AS name, r.category AS category, r.authority AS authority, r.hard AS hard,
       r.description AS description ORDER BY category, id"""),
    "aircraft_constraints": ("Contraintes", "Contraintes explicites imposées à un avion (Regulation -IMPOSES-> Constraint)",
        """MATCH (a:Aircraft {code: $ac})-[:SUBJECT_TO]->(r:Regulation)-[:IMPOSES]->(c:Constraint)
RETURN r.name AS regle, c.id AS id, c.name AS contrainte, c.type AS type, c.subject AS sujet, c.attribute AS attribut,
       c.operator AS operateur, c.value AS valeur, c.unit AS unite, c.hard AS dure ORDER BY type, id"""),
    "route_constraints": ("Contraintes", "Contraintes applicables à un avion sur une route donnée",
        """MATCH (r:Route {id: $rid})-[:OPERATED_BY]->(a:Aircraft)-[:SUBJECT_TO]->(g:Regulation)-[:IMPOSES]->(c:Constraint)
WHERE c.type <> 'ESPACE_INTERDIT'
RETURN 'Avion' AS origine, a.code AS element, g.name AS regle, c.id AS id, c.name AS contrainte, c.type AS type,
       c.operator AS operateur, c.value AS valeur, c.hard AS dure
UNION
MATCH (r:Route {id: $rid})-[e:SUBJECT_TO]->(g:Regulation)-[:IMPOSES]->(c:Constraint)
WHERE e.source IS NOT NULL
RETURN 'Itinéraire' AS origine, r.id AS element, g.name AS regle, c.id AS id, c.name AS contrainte, c.type AS type,
       c.operator AS operateur, c.value AS valeur, c.hard AS dure
UNION
MATCH (r:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM|ARRIVES_AT]->(p:Airport)<-[:APPLIES_TO]-(g:Regulation)-[:IMPOSES]->(c:Constraint)
RETURN 'Escale' AS origine, p.icao AS element, g.name AS regle, c.id AS id, c.name AS contrainte, c.type AS type,
       c.operator AS operateur, c.value AS valeur, c.hard AS dure
UNION
MATCH (r:Route {id: $rid})-[:CALLS_AT]->(p:Airport)<-[:APPLIES_TO]-(g:Regulation)-[:IMPOSES]->(c:Constraint)
RETURN 'Escale' AS origine, p.icao AS element, g.name AS regle, c.id AS id, c.name AS contrainte, c.type AS type,
       c.operator AS operateur, c.value AS valeur, c.hard AS dure
UNION
MATCH (r:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(s:Airspace)<-[:APPLIES_TO]-(g:Regulation)-[:IMPOSES]->(c:Constraint)
RETURN 'Espace aérien traversé' AS origine, s.id AS element, g.name AS regle, c.id AS id, c.name AS contrainte,
       c.type AS type, c.operator AS operateur, c.value AS valeur, c.hard AS dure
UNION
MATCH (r:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(z:WeatherZone)-[:IMPOSES]->(c:Constraint)
RETURN 'Zone météo traversée' AS origine, z.id AS element, z.description AS regle, c.id AS id, c.name AS contrainte,
       c.type AS type, c.operator AS operateur, c.value AS valeur, c.hard AS dure"""),
    "airport_constraints": ("Contraintes", "Règles et contraintes d'un aéroport",
        """MATCH (g:Regulation)-[:APPLIES_TO]->(p:Airport {icao: $icao})
OPTIONAL MATCH (g)-[:IMPOSES]->(c:Constraint)
RETURN g.id AS regle_id, g.name AS regle, c.name AS contrainte, c.type AS type, c.value AS valeur"""),
    "curfews": ("Contraintes", "Couvre-feux (contraintes COUVRE_FEU par aéroport)",
        """MATCH (g:Regulation)-[:APPLIES_TO]->(p:Airport), (g)-[:IMPOSES]->(c:Constraint)
WHERE c.type = 'COUVRE_FEU'
RETURN p.icao AS icao, c.id AS id, c.value AS plage"""),
    "circuit_rules": ("Contraintes", "Règles commerciales d'un circuit (fenêtre horaire de départ)",
        """MATCH (r:Route {id: $rid})-[:SUBJECT_TO]->(g:Regulation)-[:IMPOSES]->(c:Constraint)
WHERE g.category = 'CONTRAT'
RETURN DISTINCT c.id AS id, c.type AS type, c.value AS valeur"""),
    # ========================================================== Extraction ===
    "network_edges": ("Extraction", "Réseau de navigation (waypoints et segments) pour le solveur",
        """MATCH (w1:Waypoint)-[e:AIRWAY]->(w2:Waypoint)
RETURN w1.id AS src, w2.id AS dst, e.dist_km AS dist_km, e.airspaces AS airspaces, e.weather AS weather"""),
    "airport_access": ("Extraction", "Waypoints d'accès d'un aéroport",
        """MATCH (p:Airport {icao: $icao})-[c:CONNECTS_TO]->(w:Waypoint)
RETURN w.id AS waypoint, c.dist_km AS dist_km, p.lat AS lat, p.lon AS lon"""),
    "forbidden_waypoints": ("Extraction", "Waypoints interdits à un avion à un niveau de vol (raisonnement réglementaire)",
        """MATCH (a:Aircraft {code: $ac})-[:SUBJECT_TO]->(r:Regulation)-[:APPLIES_TO]->(s:Airspace)<-[:LOCATED_IN]-(w:Waypoint)
WHERE r.hard = true AND NOT r.id IN $disabled AND s.fl_min <= $fl AND s.fl_max >= $fl
  AND (r.category = 'FERMETURE' OR (r.parameter = 'nat_hla' AND a.nat_hla = false))
RETURN DISTINCT w.id AS waypoint, r.id AS regulation, s.name AS airspace"""),
    "forbidden_airspaces": ("Extraction", "Espaces aériens interdits à un avion à un niveau de vol",
        """MATCH (a:Aircraft {code: $ac})-[:SUBJECT_TO]->(r:Regulation)-[:APPLIES_TO]->(s:Airspace)
WHERE r.hard = true AND NOT r.id IN $disabled AND s.fl_min <= $fl AND s.fl_max >= $fl
  AND (r.category = 'FERMETURE' OR (r.parameter = 'nat_hla' AND a.nat_hla = false))
RETURN DISTINCT s.id AS airspace, r.id AS regulation"""),
    "weather_exposure": ("Extraction", "Waypoints exposés aux zones météo d'un scénario saisonnier",
        """MATCH (w:Waypoint)-[:EXPOSED_TO]->(z:WeatherZone)-[:PART_OF]->(s:WeatherScenario)
WHERE s.season = $season AND z.fl_min <= $fl AND z.fl_max >= $fl
RETURN w.id AS waypoint, z.id AS zone, z.type AS type, z.severity AS severity"""),
    "etops_alternates": ("Extraction", "Aérodromes de dégagement adéquats (ETOPS) : aéroports compatibles",
        """MATCH (a:Aircraft {code: $ac})-[:SUBJECT_TO]->(r:Regulation {id: 'REG_ETOPS'}), (a)-[:COMPATIBLE_WITH]->(p:Airport)
WHERE NOT r.id IN $disabled
RETURN p.icao AS icao, p.lat AS lat, p.lon AS lon, a.etops_min AS etops_min, a.oei_speed_kt AS oei_speed_kt"""),
    "rotation": ("Extraction", "Tronçons d'une rotation pour l'ordonnancement (horaires, escales, avion)",
        """MATCH (r:Route {id: $rid})-[h:HAS_LEG]->(l:Leg)-[:DEPARTS_FROM]->(o:Airport), (l)-[:ARRIVES_AT]->(d:Airport),
      (r)-[:OPERATED_BY]->(a:Aircraft)
RETURN l.id AS id, l.number AS number, h.seq AS seq, o.icao AS origin, d.icao AS dest, a.code AS aircraft,
       l.sched_dep AS sched_dep, l.sched_arr AS sched_arr, l.pax AS pax, o.min_turnaround_min AS turnaround_min,
       o.eea AS orig_eea, d.eea AS dest_eea
ORDER BY seq"""),
    "circuit_stops": ("Extraction", "Escales d'un circuit (durées de séjour, fenêtres)",
        """MATCH (r:Route {id: $rid})-[c:CALLS_AT]->(p:Airport), (r)-[:OPERATED_BY]->(a:Aircraft)
RETURN p.icao AS icao, p.name AS name, p.city AS city, p.lat AS lat, p.lon AS lon, p.eea AS eea,
       p.utc_offset_hiver AS utc_offset_hiver, p.utc_offset_ete AS utc_offset_ete, c.role AS role,
       c.stay_min_h AS stay_min_h, c.stay_max_h AS stay_max_h, c.window_start_h AS window_start_h,
       c.window_end_h AS window_end_h, c.catalogue_seq AS catalogue_seq, c.note AS note, a.code AS aircraft,
       r.pax AS pax, r.start_local AS start_local, r.max_duration_h AS max_duration_h
ORDER BY catalogue_seq"""),
    # ============================================================= Alertes ===
    "weather_zones": ("Alertes", "Zones météo du scénario saisonnier",
        """MATCH (z:WeatherZone)-[:PART_OF]->(s:WeatherScenario)
WHERE s.season = $season
RETURN z.id AS id, z.type AS type, z.severity AS severity, z.fl_min AS fl_min, z.fl_max AS fl_max,
       z.valid_from AS valid_from, z.valid_to AS valid_to, z.description AS description, z.wkt AS wkt"""),
    "airspaces": ("Alertes", "Espaces aériens réglementés et règles associées",
        """MATCH (s:Airspace) OPTIONAL MATCH (r:Regulation)-[:APPLIES_TO]->(s)
RETURN s.id AS id, s.name AS name, s.type AS type, s.fl_min AS fl_min, s.fl_max AS fl_max, s.wkt AS wkt,
       collect(r.id) AS regulations"""),
    "route_sensitive_zones": ("Alertes", "Zones réglementaires et météo sensibles traversées par un itinéraire",
        """MATCH (r:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(s:Airspace)
RETURN l.id AS leg, 'Espace aérien' AS categorie, s.id AS zone, s.name AS description, 0 AS severite
UNION
MATCH (r:Route {id: $rid})-[:HAS_LEG]->(l:Leg)-[:CROSSES]->(z:WeatherZone)
RETURN l.id AS leg, z.type AS categorie, z.id AS zone, z.description AS description, z.severity AS severite"""),
    "regulations": ("Contraintes", "Toutes les réglementations",
        """MATCH (r:Regulation) RETURN r.id AS id, r.name AS name, r.category AS category, r.authority AS authority,
       r.hard AS hard, r.parameter AS parameter, r.description AS description ORDER BY category, id"""),
    "seasons": ("Alertes", "Scénarios météorologiques et climatiques",
        """MATCH (s:WeatherScenario) RETURN s.id AS id, s.name AS name, s.season AS season, s.date AS date,
       s.description AS description ORDER BY id"""),
    # ============================================================= Analyse ===
    "stats_airspace_restrictions": ("Analyse", "Waypoints concernés par chaque règle de fermeture",
        """MATCH (r:Regulation)-[:APPLIES_TO]->(s:Airspace)<-[:LOCATED_IN]-(w:Waypoint)
RETURN r.id AS regulation, r.name AS name, count(DISTINCT w) AS n_waypoints ORDER BY n_waypoints DESC"""),
    "stats_airports_by_aircraft": ("Analyse", "Nombre d'aéroports compatibles par type d'avion",
        """MATCH (a:Aircraft)-[:COMPATIBLE_WITH]->(p:Airport) RETURN a.code AS aircraft, count(p) AS n_airports ORDER BY aircraft"""),
    "stats_constraints": ("Analyse", "Contraintes par type et par source",
        """MATCH (src)-[:IMPOSES]->(c:Constraint)
RETURN c.type AS type, c.hard AS dure, count(DISTINCT c) AS n_contraintes, count(*) AS n_liens ORDER BY type"""),
    "stats_legs": ("Analyse", "Tronçons optimisés : indicateurs et conformité",
        """MATCH (r:Route)-[:HAS_LEG]->(l:Leg)
WHERE l.status IS NOT NULL
RETURN r.id AS route, l.id AS leg, l.origin AS origin, l.dest AS dest, l.fl AS fl, l.mach AS mach,
       l.block_min AS block_min, l.fuel_kg AS fuel_kg, l.co2_kg AS co2_kg, l.turbulence_min AS turbulence_min,
       l.compliant AS compliant ORDER BY route, leg"""),
}


def waypoint_winds_query(fl: int, season: str = "hiver") -> str:
    """Vents d'un scénario saisonnier à un niveau de vol (le nom de propriété dépend du FL)."""
    fl = int(fl)
    assert fl in C.FLIGHT_LEVELS and season in C.SEASONS
    return f"MATCH (w:Waypoint) RETURN w.id AS id, w.lat AS lat, w.lon AS lon, w.u_{season}_{fl} AS u, w.v_{season}_{fl} AS v"


def q(name):
    return Q[name][2]
