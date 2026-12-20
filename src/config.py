"""Paramètres globaux et hypothèses du projet (toutes modifiables)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
NEO4J_ENV = ROOT / ".env"
RESULTS = ROOT / "results"
KUZU_PATH = ROOT / "data" / "kg_kuzu"

# --- Zone d'étude : Atlantique Nord + Europe + Méditerranée + Moyen-Orient ---
LAT_MIN, LAT_MAX = 20, 66
LON_MIN, LON_MAX = -80, 60
GRID_STEP = 1.0                      # résolution de la grille de waypoints (degrés)
FLIGHT_LEVELS = [330, 350, 370, 390]  # niveaux de vol modélisés

# --- Hypothèses économiques (paramètres du tableau de bord) ---
FUEL_PRICE_EUR_PER_KG = 0.80     # prix du kérosène (hypothèse)
CO2_PRICE_EUR_PER_T = 75.0       # prix du quota carbone EU ETS (hypothèse)
CORSIA_PRICE_EUR_PER_T = 15.0    # prix de compensation hors EEE (hypothèse)
TIME_COST_EUR_PER_MIN = 35.0     # coûts horaires équipage + maintenance (hypothèse)
DELAY_COST_EUR_PER_MIN = 100.0   # coût d'un retard à l'arrivée par minute (hypothèse)
CO2_PER_KG_FUEL = 3.16           # kg de CO2 par kg de kérosène brûlé (facteur standard)

# Règlement (CE) 261/2004 : indemnisation si retard à l'arrivée >= 3 h
EU261_THRESHOLD_MIN = 180
EU261_COMP_EUR = {1500: 250, 3500: 400, 10**9: 600}  # par passager selon distance (km)
DIVERSION_COST_EUR = 40000.0     # coût d'un déroutement (hypothèse)

EEA = set("AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE IS LI NO".split())

# --- Types d'avion : hypothèses opérationnelles lues dans data/inputs/aircraft.csv ---
INPUTS = ROOT / "data" / "inputs"
SEASONS = {"hiver": "WS_HIVER", "ete": "WS_ETE"}


def _load_aircraft():
    import csv
    out = {}
    with open(INPUTS / "aircraft.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            out[r["openap_code"].lower()] = dict(
                code=r["code"], mdd=float(r["mdd"]), runway_req_m=float(r["runway_req_m"]),
                etops_min=float(r["etops_min"]), oei_speed_kt=float(r["oei_speed_kt"]),
                nat_hla=r["nat_hla"].lower() == "true", rvsm=r["rvsm"].lower() == "true",
                mach_options=[float(x) for x in r["mach_options"].split(";")],
                lto_fuel_kg=float(r["lto_fuel_kg"]), taxi_min=float(r["taxi_min"]),
                operator_region=r["operator_region"])
    return out


AIRCRAFT = _load_aircraft()
PAX_MASS_KG = 100  # passager + bagages
LOAD_FACTOR = 0.85
