"""Fiche avion : caractéristiques, réglementation, contraintes, aéroports compatibles."""
from fastapi import APIRouter, HTTPException
from src.queries import q
from ..core import kg, records, clean

router = APIRouter(prefix="/api/aircraft", tags=["avions"])


@router.get("")
def list_aircraft():
    g = kg()
    rows = []
    for a in g.run(q("aircraft_list")).itertuples():
        card = g.run(q("aircraft_card"), {"ac": a.code}).iloc[0].to_dict()
        n = g.run("MATCH (:Aircraft {code: $ac})-[:COMPATIBLE_WITH]->(p:Airport) RETURN count(p) AS n", {"ac": a.code})
        card["n_compatible"] = int(n.iloc[0, 0])
        rows.append(clean(card))
    return rows


@router.get("/{code}")
def aircraft_detail(code: str):
    g = kg()
    card = g.run(q("aircraft_card"), {"ac": code})
    if not len(card):
        raise HTTPException(404, f"Avion inconnu : {code}")
    return dict(
        card=clean(card.iloc[0].to_dict()),
        regulations=records(g.run(q("aircraft_regulations"), {"ac": code})),
        constraints=records(g.run(q("aircraft_constraints"), {"ac": code})),
        compatible_airports=records(g.run(q("compatible_airports"), {"ac": code})),
    )
