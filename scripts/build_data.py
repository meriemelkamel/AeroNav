"""Étape 1 — Préparation des données pour le graphe de connaissances Neo4j.

ENTRÉES (à fournir / modifier) :
  data/raw/airports.csv, runways.csv   OurAirports (téléchargés avec --download)
  data/inputs/aircraft.csv             hypothèses opérationnelles par type d'avion (+ OpenAP)
  data/inputs/airspaces.json           espaces aériens réglementés (polygones)
  data/inputs/regulations.csv          réglementations
  data/inputs/regulation_targets.csv   à quoi s'applique chaque règle (APPLIES_TO)
  data/inputs/aircraft_regulations.csv règles auxquelles chaque avion est soumis (SUBJECT_TO)
  data/inputs/constraints.csv          contraintes explicites imposées par les règles / la météo (IMPOSES)
  data/inputs/weather_scenarios.csv    scénarios météo / climatiques (hiver, été)
  data/inputs/weather_zones.json       zones de turbulence / d'orages par scénario
  data/inputs/winds_<saison>.csv       (optionnel) vents réels ERA5 / GFS
  data/inputs/routes.csv, legs.csv     itinéraires planifiés (Route) et tronçons (Leg)
  data/inputs/circuit_stops.csv        escales des circuits (ordonnancement)
  data/inputs/route_regulations.csv    règles propres à un itinéraire (ex. contrat du circuit)
  data/inputs/timezones.csv            décalages horaires par pays

SORTIES : data/processed/*.csv (un fichier par type de nœud / relation) -> scripts/load_kg.py
Usage : python scripts/build_data.py [--download]
"""
import sys, json, argparse, urllib.request
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import numpy as np
import pandas as pd
from shapely.geometry import Polygon
from shapely import contains_xy, linestrings, STRtree
from openap import prop

from src import config as C
from src.geo import haversine_km, bearing_deg, wp_id
from src.weather import wind_uv

OURAIRPORTS = "https://raw.githubusercontent.com/davidmegginson/ourairports-data/main/{}.csv"
I = C.INPUTS


def download():
    C.RAW.mkdir(parents=True, exist_ok=True)
    for f in ["airports", "runways"]:
        print("téléchargement", f)
        urllib.request.urlretrieve(OURAIRPORTS.format(f), C.RAW / f"{f}.csv")


def build_aircraft():
    inp = pd.read_csv(I / "aircraft.csv")
    rows = []
    for _, h in inp.iterrows():
        a = prop.aircraft(h.openap_code)
        rows.append(dict(
            code=h.code, name=a["aircraft"], engines=int(a["engine"]["number"]),
            engine_model=a["engine"]["default"], mtow_kg=float(a["mtow"]), oew_kg=float(a["oew"]),
            max_fuel_kg=float(a["mfc"]), mmo=float(a["mmo"]), mach_cruise=float(a["cruise"]["mach"]),
            ceiling_ft=float(a["ceiling"]) / 0.3048, range_km=float(a["cruise"]["range"]),
            pax_max=int(a["pax"]["max"]), pax_typical=int(a["pax"]["high"]),
            runway_req_m=float(h.runway_req_m), etops_min=float(h.etops_min), oei_speed_kt=float(h.oei_speed_kt),
            nat_hla=bool(h.nat_hla), rvsm=bool(h.rvsm), lto_fuel_kg=float(h.lto_fuel_kg), taxi_min=float(h.taxi_min),
            mach_options=str(h.mach_options), operator_region=h.operator_region, openap_code=h.openap_code))
    return pd.DataFrame(rows)


def build_airports():
    a = pd.read_csv(C.RAW / "airports.csv", keep_default_na=False, na_values=[""])
    r = pd.read_csv(C.RAW / "runways.csv")
    r = r[r.closed == 0]
    a["runway_m"] = a.ident.map(r.groupby("airport_ident").length_ft.max() * 0.3048)
    a["n_runways"] = a.ident.map(r.groupby("airport_ident").size()).fillna(0).astype(int)
    m = a[a.type.isin(["large_airport", "medium_airport"]) & (a.scheduled_service == "yes")
          & a.latitude_deg.between(C.LAT_MIN, C.LAT_MAX) & a.longitude_deg.between(C.LON_MIN, C.LON_MAX)
          & (a.runway_m >= 1800) & a.ident.str.fullmatch(r"[A-Z]{4}")]
    tz = pd.read_csv(I / "timezones.csv").set_index("country")
    out = pd.DataFrame(dict(
        icao=m.ident, iata=m.iata_code.fillna(""), name=m.name, city=m.municipality.fillna(""),
        country=m.iso_country, lat=m.latitude_deg.round(5), lon=m.longitude_deg.round(5),
        elevation_ft=m.elevation_ft.fillna(0), type=m.type, runway_m=m.runway_m.round(0),
        n_runways=m.n_runways, eea=m.iso_country.isin(C.EEA)))
    default = (out.lon / 15).round().astype(int)
    out["utc_offset_hiver"] = out.country.map(tz.utc_offset_hiver).fillna(default).astype(int)
    out["utc_offset_ete"] = out.country.map(tz.utc_offset_ete).fillna(default).astype(int)
    out["min_turnaround_min"] = np.where(out.type == "large_airport", 40, 35)
    return out.reset_index(drop=True)


def build_waypoints():
    lats = np.arange(C.LAT_MIN, C.LAT_MAX + 1e-9, C.GRID_STEP)
    lons = np.arange(C.LON_MIN, C.LON_MAX + 1e-9, C.GRID_STEP)
    LA, LO = np.meshgrid(lats, lons, indexing="ij")
    df = pd.DataFrame(dict(lat=LA.ravel(), lon=LO.ravel()))
    df.insert(0, "id", [wp_id(a, o) for a, o in zip(df.lat, df.lon)])
    for season in C.SEASONS:
        for fl in C.FLIGHT_LEVELS:
            u, v = wind_uv(df.lat.values, df.lon.values, fl, season)
            df[f"u_{season}_{fl}"] = np.round(u, 1); df[f"v_{season}_{fl}"] = np.round(v, 1)
    return df


def build_airways(wp):
    idx = {(round(a), round(o)): i for a, o, i in zip(wp.lat, wp.lon, wp.id)}
    offsets = [(0, 1), (1, -2), (1, -1), (1, 0), (1, 1), (1, 2), (2, -1), (2, 1)]  # voisinage à 16 (non orienté)
    rows = [(i, idx[(a + da, o + do)], a, o, a + da, o + do)
            for (a, o), i in idx.items() for da, do in offsets if (a + da, o + do) in idx]
    e = pd.DataFrame(rows, columns=["src", "dst", "lat1", "lon1", "lat2", "lon2"])
    e["dist_km"] = haversine_km(e.lat1, e.lon1, e.lat2, e.lon2).round(2)
    e["course_deg"] = bearing_deg(e.lat1, e.lon1, e.lat2, e.lon2).round(1)
    return e


def segment_crossings(e, zones):
    """Pour chaque segment : zones (polygones) intersectées, séparées par « ; »."""
    lines = linestrings([[(a, b), (c, d)] for a, b, c, d in zip(e.lon1, e.lat1, e.lon2, e.lat2)])
    polys = [Polygon(p) for _, p in zones]; ids = [i for i, _ in zones]
    li, pi = STRtree(polys).query(lines, predicate="intersects")
    out = [[] for _ in range(len(e))]
    for a, b in zip(li, pi):
        out[a].append(ids[b])
    return [";".join(sorted(x)) for x in out]


def zone_membership(wp, zones):
    rows = []
    for zid, poly in zones:
        inside = contains_xy(Polygon(poly), wp.lon.values, wp.lat.values)
        rows += [(w, zid) for w in wp.id.values[inside]]
    return pd.DataFrame(rows, columns=["waypoint", "zone"])


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--download", action="store_true")
    if ap.parse_args().download or not (C.RAW / "airports.csv").exists():
        download()
    C.PROC.mkdir(parents=True, exist_ok=True)

    aircraft = build_aircraft()
    airports = build_airports()
    wp = build_waypoints()
    airways = build_airways(wp)
    asp_in = json.load(open(I / "airspaces.json", encoding="utf-8"))
    wz_in = json.load(open(I / "weather_zones.json", encoding="utf-8"))
    asp_zones = [(z["id"], z["polygon"]) for z in asp_in]
    wz_zones = [(z["id"], z["polygon"]) for z in wz_in]
    airways["airspaces"] = segment_crossings(airways, asp_zones)
    airways["weather"] = segment_crossings(airways, wz_zones)
    airways = airways[["src", "dst", "dist_km", "course_deg", "airspaces", "weather"]]

    conn = []
    for _, r in airports.iterrows():
        d = haversine_km(r.lat, r.lon, wp.lat.values, wp.lon.values)
        conn += [(r.icao, wp.id.iat[j], round(float(d[j]), 2)) for j in np.argsort(d)[:4]]
    conn = pd.DataFrame(conn, columns=["airport", "waypoint", "dist_km"])

    airspaces = pd.DataFrame([dict(id=z["id"], name=z["name"], type=z["type"], fl_min=z["fl_min"], fl_max=z["fl_max"],
                                   wkt=Polygon(z["polygon"]).wkt) for z in asp_in])
    wzones = pd.DataFrame([dict(id=z["id"], scenario=z["scenario"], type=z["type"], severity=z["severity"],
                                fl_min=z["fl_min"], fl_max=z["fl_max"], valid_from=z["valid_from"], valid_to=z["valid_to"],
                                description=z["description"], wkt=Polygon(z["polygon"]).wkt) for z in wz_in])
    scenarios = pd.read_csv(I / "weather_scenarios.csv")
    regs = pd.read_csv(I / "regulations.csv")
    cons = pd.read_csv(I / "constraints.csv", keep_default_na=False)

    # APPLIES_TO : Regulation -> Airspace / Airport
    tg = pd.read_csv(I / "regulation_targets.csv")
    reg_as = tg[tg.target_type == "Airspace"][["regulation", "target"]].rename(columns={"target": "airspace"})
    rows = [(r.regulation, r.target) for r in tg[tg.target_type == "Airport"].itertuples()]
    for r in tg[tg.target_type == "AirportGroup"].itertuples():
        sel = airports.icao[airports.eea] if r.target == "EEA" else airports.icao[~airports.eea]
        rows += [(r.regulation, i) for i in sel]
    reg_ap = pd.DataFrame(rows, columns=["regulation", "airport"])
    # IMPOSES : Regulation / WeatherZone -> Constraint
    reg_c = cons[cons.source_type == "Regulation"][["source", "id"]].rename(columns={"source": "regulation", "id": "constraint"})
    wz_c = []
    for c in cons[cons.source_type == "WeatherZone"].itertuples():
        prefix = c.source.lstrip("*")
        wz_c += [(z, c.id) for z in wzones.id[wzones.type.str.startswith(prefix)]]
    wz_c = pd.DataFrame(wz_c, columns=["zone", "constraint"])
    # COMPATIBLE_WITH : contrainte C_RUNWAY matérialisée
    comp = [(a.code, p.icao, round(p.runway_m - a.runway_req_m))
            for a in aircraft.itertuples() for p in airports.itertuples() if p.runway_m >= a.runway_req_m]
    comp = pd.DataFrame(comp, columns=["aircraft", "airport", "runway_margin_m"])

    # Itinéraires planifiés
    routes = pd.read_csv(I / "routes.csv")
    legs = pd.read_csv(I / "legs.csv", keep_default_na=False)
    stops = pd.read_csv(I / "circuit_stops.csv", keep_default_na=False)
    for col in ["window_start_h", "window_end_h"]:
        stops[col] = pd.to_numeric(stops[col], errors="coerce").fillna(-1)
    r_dep, r_arr = [], []
    for r in routes.itertuples():
        lg = legs[legs.route == r.id].sort_values("seq")
        if len(lg):
            r_dep.append((r.id, lg.origin.iloc[0])); r_arr.append((r.id, lg.dest.iloc[-1]))
        else:
            base = stops[(stops.circuit == r.id) & (stops.role == "BASE")].airport
            if len(base):
                r_dep.append((r.id, base.iloc[0])); r_arr.append((r.id, base.iloc[0]))
    next_leg = [(a.id, b.id) for _, g in legs.sort_values(["route", "seq"]).groupby("route")
                for a, b in zip(g.itertuples(), list(g.itertuples())[1:])]

    out = dict(
        aircraft=aircraft, airports=airports, waypoints=wp, airways=airways, airport_waypoint=conn,
        airspaces=airspaces, weather_scenarios=scenarios, weather_zones=wzones, regulations=regs, constraints=cons,
        routes=routes, legs=legs,
        waypoint_airspace=zone_membership(wp, asp_zones), waypoint_weather=zone_membership(wp, wz_zones),
        weatherzone_scenario=wzones[["id", "scenario"]], regulation_airspace=reg_as, regulation_airport=reg_ap,
        aircraft_regulation=pd.read_csv(I / "aircraft_regulations.csv"), regulation_constraint=reg_c,
        weatherzone_constraint=wz_c, aircraft_airport=comp,
        route_leg=legs[["route", "id", "seq"]].rename(columns={"id": "leg"}),
        route_aircraft=routes[["id", "aircraft"]], route_departs=pd.DataFrame(r_dep, columns=["route", "airport"]),
        route_arrives=pd.DataFrame(r_arr, columns=["route", "airport"]),
        leg_next=pd.DataFrame(next_leg, columns=["leg", "next"]),
        route_stops=stops.rename(columns={"circuit": "route"}),
        route_regulation=pd.read_csv(I / "route_regulations.csv"),
    )
    for name, df in out.items():
        df.to_csv(C.PROC / f"{name}.csv", index=False)
        print(f"{name:22s} {len(df):7d} lignes")


if __name__ == "__main__":
    main()
