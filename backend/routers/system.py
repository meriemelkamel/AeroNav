"""État de la connexion et métadonnées pour l'interface."""
import os
from fastapi import APIRouter
from src import config as C
from src.queries import q
from src.routing import SCENARIOS
from ..core import kg, records

router = APIRouter(prefix="/api", tags=["système"])
LABELS = ["Aircraft", "Airport", "Route", "Leg", "Regulation", "Constraint", "WeatherScenario", "WeatherZone",
          "Airspace", "Waypoint"]


@router.get("/health")
def health():
    g = kg()
    counts = {lbl: int(g.run(f"MATCH (n:{lbl}) RETURN count(n) AS n").iloc[0, 0]) for lbl in LABELS}
    return dict(status="ok", version=os.environ.get("RENDER_GIT_COMMIT", "")[:7], counts=counts)


@router.get("/meta")
def meta():
    g = kg()
    regs = g.run(q("regulations"))
    switch = regs[regs.hard & regs.category.isin(["FERMETURE", "EQUIPEMENT", "DISTANCE_DEGAGEMENT"])]
    return dict(
        aircraft=records(g.run(q("aircraft_list"))),
        seasons=records(g.run(q("seasons"))),
        switchable_rules=records(switch[["id", "name", "category"]]),
        scenarios=list(SCENARIOS),
        flight_levels=C.FLIGHT_LEVELS,
        defaults=dict(fuel_price=C.FUEL_PRICE_EUR_PER_KG, co2_price=C.CO2_PRICE_EUR_PER_T,
                      time_cost=C.TIME_COST_EUR_PER_MIN, delay_cost=C.DELAY_COST_EUR_PER_MIN),
        itineraries=records(g.run(q("routes_list"))),
    )
