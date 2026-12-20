// Neo4j Browser : préfixer chaque bloc « CALL { ... } IN TRANSACTIONS » par :auto (cypher-shell : tel quel).
// Import des CSV de data/processed/ : copier ces fichiers dans le dossier import/ de Neo4j
// (ou adapter l'URL file:///). Alternative : python scripts/load_kg.py (pilote Python).

// Aircraft
LOAD CSV WITH HEADERS FROM 'file:///aircraft.csv' AS row
CALL { WITH row MERGE (n:Aircraft {code: row.code})
  SET n.name = row.name,
    n.engines = toInteger(row.engines),
    n.engine_model = row.engine_model,
    n.mtow_kg = toFloat(row.mtow_kg),
    n.oew_kg = toFloat(row.oew_kg),
    n.max_fuel_kg = toFloat(row.max_fuel_kg),
    n.mmo = toFloat(row.mmo),
    n.mach_cruise = toFloat(row.mach_cruise),
    n.ceiling_ft = toFloat(row.ceiling_ft),
    n.range_km = toFloat(row.range_km),
    n.pax_max = toInteger(row.pax_max),
    n.pax_typical = toInteger(row.pax_typical),
    n.runway_req_m = toFloat(row.runway_req_m),
    n.etops_min = toFloat(row.etops_min),
    n.oei_speed_kt = toFloat(row.oei_speed_kt),
    n.nat_hla = toBoolean(row.nat_hla),
    n.rvsm = toBoolean(row.rvsm),
    n.lto_fuel_kg = toFloat(row.lto_fuel_kg),
    n.taxi_min = toFloat(row.taxi_min),
    n.mach_options = row.mach_options,
    n.operator_region = row.operator_region,
    n.openap_code = row.openap_code } IN TRANSACTIONS OF 5000 ROWS;

// Airport
LOAD CSV WITH HEADERS FROM 'file:///airports.csv' AS row
CALL { WITH row MERGE (n:Airport {icao: row.icao})
  SET n.iata = row.iata,
    n.name = row.name,
    n.city = row.city,
    n.country = row.country,
    n.lat = toFloat(row.lat),
    n.lon = toFloat(row.lon),
    n.elevation_ft = toFloat(row.elevation_ft),
    n.type = row.type,
    n.runway_m = toFloat(row.runway_m),
    n.n_runways = toInteger(row.n_runways),
    n.eea = toBoolean(row.eea),
    n.utc_offset_hiver = toInteger(row.utc_offset_hiver),
    n.utc_offset_ete = toInteger(row.utc_offset_ete),
    n.min_turnaround_min = toInteger(row.min_turnaround_min) } IN TRANSACTIONS OF 5000 ROWS;

// Waypoint
LOAD CSV WITH HEADERS FROM 'file:///waypoints.csv' AS row
CALL { WITH row MERGE (n:Waypoint {id: row.id})
  SET n.lat = toFloat(row.lat),
    n.lon = toFloat(row.lon),
    n.u_hiver_330 = toFloat(row.u_hiver_330),
    n.v_hiver_330 = toFloat(row.v_hiver_330),
    n.u_hiver_350 = toFloat(row.u_hiver_350),
    n.v_hiver_350 = toFloat(row.v_hiver_350),
    n.u_hiver_370 = toFloat(row.u_hiver_370),
    n.v_hiver_370 = toFloat(row.v_hiver_370),
    n.u_hiver_390 = toFloat(row.u_hiver_390),
    n.v_hiver_390 = toFloat(row.v_hiver_390),
    n.u_ete_330 = toFloat(row.u_ete_330),
    n.v_ete_330 = toFloat(row.v_ete_330),
    n.u_ete_350 = toFloat(row.u_ete_350),
    n.v_ete_350 = toFloat(row.v_ete_350),
    n.u_ete_370 = toFloat(row.u_ete_370),
    n.v_ete_370 = toFloat(row.v_ete_370),
    n.u_ete_390 = toFloat(row.u_ete_390),
    n.v_ete_390 = toFloat(row.v_ete_390) } IN TRANSACTIONS OF 5000 ROWS;

// Airspace
LOAD CSV WITH HEADERS FROM 'file:///airspaces.csv' AS row
CALL { WITH row MERGE (n:Airspace {id: row.id})
  SET n.name = row.name,
    n.type = row.type,
    n.fl_min = toInteger(row.fl_min),
    n.fl_max = toInteger(row.fl_max),
    n.wkt = row.wkt } IN TRANSACTIONS OF 5000 ROWS;

// WeatherScenario
LOAD CSV WITH HEADERS FROM 'file:///weather_scenarios.csv' AS row
CALL { WITH row MERGE (n:WeatherScenario {id: row.id})
  SET n.name = row.name,
    n.season = row.season,
    n.date = row.date,
    n.description = row.description } IN TRANSACTIONS OF 5000 ROWS;

// WeatherZone
LOAD CSV WITH HEADERS FROM 'file:///weather_zones.csv' AS row
CALL { WITH row MERGE (n:WeatherZone {id: row.id})
  SET n.scenario = row.scenario,
    n.type = row.type,
    n.severity = toInteger(row.severity),
    n.fl_min = toInteger(row.fl_min),
    n.fl_max = toInteger(row.fl_max),
    n.valid_from = row.valid_from,
    n.valid_to = row.valid_to,
    n.description = row.description,
    n.wkt = row.wkt } IN TRANSACTIONS OF 5000 ROWS;

// Regulation
LOAD CSV WITH HEADERS FROM 'file:///regulations.csv' AS row
CALL { WITH row MERGE (n:Regulation {id: row.id})
  SET n.name = row.name,
    n.category = row.category,
    n.authority = row.authority,
    n.hard = toBoolean(row.hard),
    n.parameter = row.parameter,
    n.description = row.description } IN TRANSACTIONS OF 5000 ROWS;

// Constraint
LOAD CSV WITH HEADERS FROM 'file:///constraints.csv' AS row
CALL { WITH row MERGE (n:Constraint {id: row.id})
  SET n.source_type = row.source_type,
    n.source = row.source,
    n.name = row.name,
    n.type = row.type,
    n.subject = row.subject,
    n.attribute = row.attribute,
    n.operator = row.operator,
    n.value = row.value,
    n.unit = row.unit,
    n.hard = toBoolean(row.hard),
    n.description = row.description } IN TRANSACTIONS OF 5000 ROWS;

// Route
LOAD CSV WITH HEADERS FROM 'file:///routes.csv' AS row
CALL { WITH row MERGE (n:Route {id: row.id})
  SET n.type = row.type,
    n.name = row.name,
    n.aircraft = row.aircraft,
    n.pax = toInteger(row.pax),
    n.start_local = row.start_local,
    n.max_duration_h = toFloat(row.max_duration_h) } IN TRANSACTIONS OF 5000 ROWS;

// Leg
LOAD CSV WITH HEADERS FROM 'file:///legs.csv' AS row
CALL { WITH row MERGE (n:Leg {id: row.id})
  SET n.route = row.route,
    n.seq = toInteger(row.seq),
    n.number = row.number,
    n.origin = row.origin,
    n.dest = row.dest,
    n.sched_dep = row.sched_dep,
    n.sched_arr = row.sched_arr,
    n.pax = toInteger(row.pax) } IN TRANSACTIONS OF 5000 ROWS;

// Waypoint -[:AIRWAY]-> Waypoint
LOAD CSV WITH HEADERS FROM 'file:///airways.csv' AS row
CALL { WITH row MATCH (x:Waypoint {id: row.src}), (y:Waypoint {id: row.dst})
  MERGE (x)-[r:AIRWAY]->(y)
  SET r.dist_km = toFloat(row.dist_km), r.course_deg = toFloat(row.course_deg), r.airspaces = row.airspaces, r.weather = row.weather } IN TRANSACTIONS OF 5000 ROWS;

// Airport -[:CONNECTS_TO]-> Waypoint
LOAD CSV WITH HEADERS FROM 'file:///airport_waypoint.csv' AS row
CALL { WITH row MATCH (x:Airport {icao: row.airport}), (y:Waypoint {id: row.waypoint})
  MERGE (x)-[r:CONNECTS_TO]->(y)
  SET r.dist_km = toFloat(row.dist_km) } IN TRANSACTIONS OF 5000 ROWS;

// Waypoint -[:LOCATED_IN]-> Airspace
LOAD CSV WITH HEADERS FROM 'file:///waypoint_airspace.csv' AS row
CALL { WITH row MATCH (x:Waypoint {id: row.waypoint}), (y:Airspace {id: row.zone})
  MERGE (x)-[r:LOCATED_IN]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Waypoint -[:EXPOSED_TO]-> WeatherZone
LOAD CSV WITH HEADERS FROM 'file:///waypoint_weather.csv' AS row
CALL { WITH row MATCH (x:Waypoint {id: row.waypoint}), (y:WeatherZone {id: row.zone})
  MERGE (x)-[r:EXPOSED_TO]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// WeatherZone -[:PART_OF]-> WeatherScenario
LOAD CSV WITH HEADERS FROM 'file:///weatherzone_scenario.csv' AS row
CALL { WITH row MATCH (x:WeatherZone {id: row.id}), (y:WeatherScenario {id: row.scenario})
  MERGE (x)-[r:PART_OF]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Regulation -[:APPLIES_TO]-> Airspace
LOAD CSV WITH HEADERS FROM 'file:///regulation_airspace.csv' AS row
CALL { WITH row MATCH (x:Regulation {id: row.regulation}), (y:Airspace {id: row.airspace})
  MERGE (x)-[r:APPLIES_TO]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Regulation -[:APPLIES_TO]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///regulation_airport.csv' AS row
CALL { WITH row MATCH (x:Regulation {id: row.regulation}), (y:Airport {icao: row.airport})
  MERGE (x)-[r:APPLIES_TO]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Aircraft -[:SUBJECT_TO]-> Regulation
LOAD CSV WITH HEADERS FROM 'file:///aircraft_regulation.csv' AS row
CALL { WITH row MATCH (x:Aircraft {code: row.aircraft}), (y:Regulation {id: row.regulation})
  MERGE (x)-[r:SUBJECT_TO]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Route -[:SUBJECT_TO]-> Regulation
LOAD CSV WITH HEADERS FROM 'file:///route_regulation.csv' AS row
CALL { WITH row MATCH (x:Route {id: row.route}), (y:Regulation {id: row.regulation})
  MERGE (x)-[r:SUBJECT_TO]->(y)
  SET r.source = row.source } IN TRANSACTIONS OF 5000 ROWS;

// Regulation -[:IMPOSES]-> Constraint
LOAD CSV WITH HEADERS FROM 'file:///regulation_constraint.csv' AS row
CALL { WITH row MATCH (x:Regulation {id: row.regulation}), (y:Constraint {id: row.constraint})
  MERGE (x)-[r:IMPOSES]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// WeatherZone -[:IMPOSES]-> Constraint
LOAD CSV WITH HEADERS FROM 'file:///weatherzone_constraint.csv' AS row
CALL { WITH row MATCH (x:WeatherZone {id: row.zone}), (y:Constraint {id: row.constraint})
  MERGE (x)-[r:IMPOSES]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Aircraft -[:COMPATIBLE_WITH]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///aircraft_airport.csv' AS row
CALL { WITH row MATCH (x:Aircraft {code: row.aircraft}), (y:Airport {icao: row.airport})
  MERGE (x)-[r:COMPATIBLE_WITH]->(y)
  SET r.runway_margin_m = toFloat(row.runway_margin_m) } IN TRANSACTIONS OF 5000 ROWS;

// Route -[:HAS_LEG]-> Leg
LOAD CSV WITH HEADERS FROM 'file:///route_leg.csv' AS row
CALL { WITH row MATCH (x:Route {id: row.route}), (y:Leg {id: row.leg})
  MERGE (x)-[r:HAS_LEG]->(y)
  SET r.seq = toInteger(row.seq) } IN TRANSACTIONS OF 5000 ROWS;

// Route -[:OPERATED_BY]-> Aircraft
LOAD CSV WITH HEADERS FROM 'file:///route_aircraft.csv' AS row
CALL { WITH row MATCH (x:Route {id: row.id}), (y:Aircraft {code: row.aircraft})
  MERGE (x)-[r:OPERATED_BY]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Route -[:DEPARTS_FROM]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///route_departs.csv' AS row
CALL { WITH row MATCH (x:Route {id: row.route}), (y:Airport {icao: row.airport})
  MERGE (x)-[r:DEPARTS_FROM]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Leg -[:DEPARTS_FROM]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///legs.csv' AS row
CALL { WITH row MATCH (x:Leg {id: row.id}), (y:Airport {icao: row.origin})
  MERGE (x)-[r:DEPARTS_FROM]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Route -[:ARRIVES_AT]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///route_arrives.csv' AS row
CALL { WITH row MATCH (x:Route {id: row.route}), (y:Airport {icao: row.airport})
  MERGE (x)-[r:ARRIVES_AT]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Leg -[:ARRIVES_AT]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///legs.csv' AS row
CALL { WITH row MATCH (x:Leg {id: row.id}), (y:Airport {icao: row.dest})
  MERGE (x)-[r:ARRIVES_AT]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Leg -[:NEXT_LEG]-> Leg
LOAD CSV WITH HEADERS FROM 'file:///leg_next.csv' AS row
CALL { WITH row MATCH (x:Leg {id: row.leg}), (y:Leg {id: row.next})
  MERGE (x)-[r:NEXT_LEG]->(y) } IN TRANSACTIONS OF 5000 ROWS;

// Route -[:CALLS_AT]-> Airport
LOAD CSV WITH HEADERS FROM 'file:///route_stops.csv' AS row
CALL { WITH row MATCH (x:Route {id: row.route}), (y:Airport {icao: row.airport})
  MERGE (x)-[r:CALLS_AT]->(y)
  SET r.role = row.role, r.stay_min_h = toFloat(row.stay_min_h), r.stay_max_h = toFloat(row.stay_max_h), r.window_start_h = toFloat(row.window_start_h), r.window_end_h = toFloat(row.window_end_h), r.catalogue_seq = toInteger(row.catalogue_seq), r.note = row.note } IN TRANSACTIONS OF 5000 ROWS;
