"""Résultats de validation (scripts/run_experiments.py)."""
import pandas as pd
from fastapi import APIRouter
from src import config as C
from ..core import records

router = APIRouter(prefix="/api/validation", tags=["validation"])
TABLES = ["validation_couplage", "validation_routes", "validation_rotation", "validation_circuit"]


@router.get("")
def validation(season: str = "hiver"):
    sfx = "" if season == "hiver" else "_ete"
    out = {}
    for t in TABLES:
        f = C.RESULTS / f"{t}{sfx}.csv"
        out[t] = records(pd.read_csv(f)) if f.exists() else []
    return out
