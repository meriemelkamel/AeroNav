"""Aéroports et couches cartographiques (espaces réglementés, zones météo, vent)."""
from typing import List, Optional
import numpy as np
from fastapi import APIRouter, HTTPException, Query
from src import config as C
from src.queries import q
from ..core import kg, ro, records, wkt_coords, clean

router = APIRouter(prefix="/api", tags=["réseau"])


@router.get("/airports")
def airports(aircraft: Optional[str] = None):
    g = kg()
    if aircraft:
        df = g.run(q("compatible_airports"), {"ac": aircraft})
    else:
        df = g.run("MATCH (p:Airport) RETURN p.icao AS icao, p.iata AS iata, p.name AS name, p.city AS city, "
                   "p.country AS country, p.lat AS lat, p.lon AS lon, p.runway_m AS runway_m ORDER BY icao")
    return records(df[["icao", "iata", "name", "city", "country", "lat", "lon", "runway_m"]])


@router.get("/airports/{icao}")
def airport(icao: str):
    g = kg()
    info = g.run(q("airport_info"), {"icao": icao})
    if not len(info):
        raise HTTPException(404, f"Aéroport inconnu : {icao}")
    return dict(info=clean(info.iloc[0].to_dict()), constraints=records(g.run(q("airport_constraints"), {"icao": icao})))


@router.get("/map/layers")
def layers(season: str = "hiver", fl: int = 350, disabled: List[str] = Query(default=[]), wind: bool = True):
    g = kg()
    asp = g.run(q("airspaces"))
    out_as = [dict(id=a.id, name=a.name, type=a.type, fl_min=int(a.fl_min), fl_max=int(a.fl_max),
                   regulations=list(a.regulations), coords=wkt_coords(a.wkt),
                   active=not (len(a.regulations) and all(r in disabled for r in a.regulations)))
              for a in asp.itertuples()]
    wz = g.run(q("weather_zones"), {"season": season})
    out_wz = [dict(id=z.id, type=z.type, severity=int(z.severity), fl_min=int(z.fl_min), fl_max=int(z.fl_max),
                   description=z.description, valid_from=z.valid_from, valid_to=z.valid_to, coords=wkt_coords(z.wkt))
              for z in wz.itertuples()]
    out_w = []
    if wind:
        w = ro().winds(int(fl), season)
        w = w[(w.lat % 4 == 0) & (w.lon % 5 == 0)]
        out_w = [dict(lat=float(r.lat), lon=float(r.lon), u=float(r.u), v=float(r.v), speed=float(np.hypot(r.u, r.v)))
                 for r in w.itertuples()]
    return dict(airspaces=out_as, weather_zones=out_wz, wind=out_w,
                bounds=[[C.LAT_MIN, C.LON_MIN], [C.LAT_MAX, C.LON_MAX]])
