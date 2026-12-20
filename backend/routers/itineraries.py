"""Itinéraires (Route) et tronçons (Leg) enregistrés dans le graphe."""
from fastapi import APIRouter, HTTPException
from src.queries import q
from ..core import kg, records, wkt_coords, clean

router = APIRouter(prefix="/api/itineraries", tags=["itinéraires"])


@router.get("")
def list_itineraries():
    return records(kg().run(q("routes_list")))


@router.get("/{rid}")
def itinerary(rid: str):
    g = kg()
    routes = g.run(q("routes_list"))
    if rid not in set(routes.id):
        raise HTTPException(404, f"Itinéraire inconnu : {rid}")
    legs = g.run(q("route_legs"), {"rid": rid})
    leg_rows = []
    for l in legs.itertuples():
        d = clean(l._asdict()); d.pop("Index", None); d.pop("wkt", None)
        d["coords"] = wkt_coords(l.wkt) or [[l.olat, l.olon], [l.dlat, l.dlon]]
        leg_rows.append(d)
    route = clean(routes.set_index("id").loc[rid].to_dict()); route["id"] = rid
    stops = g.run(q("circuit_stops"), {"rid": rid})
    return dict(route=route, legs=leg_rows,
                constraints=records(g.run(q("route_constraints"), {"rid": rid})),
                sensitive_zones=records(g.run(q("route_sensitive_zones"), {"rid": rid})),
                stops=records(stops))
