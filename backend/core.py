"""Ressources partagées de l'API : connexion Neo4j, optimiseur, caches et conversions JSON."""
import math
import os
import threading
from collections import OrderedDict

import numpy as np
import pandas as pd
from shapely import wkt as shp_wkt

from src import config as C
from src.kg import connect
from src.routing import RouteOptimizer

_lock = threading.RLock()
_state = {}


def kg():
    if "kg" not in _state:
        _state["kg"] = connect()
    return _state["kg"]


def ro():
    if "ro" not in _state:
        _state["ro"] = RouteOptimizer(kg())
    return _state["ro"]


def compute_lock():
    """Les modèles modifient quelques paramètres globaux (prix du CO2) : calculs sérialisés."""
    return _lock


class LRU:
    def __init__(self, size=16):
        self.size, self.data = size, OrderedDict()

    def get(self, key, factory):
        if key in self.data:
            self.data.move_to_end(key)
            return self.data[key]
        while len(self.data) >= self.size:  # place faite avant le calcul : limite le pic de mémoire
            _, old = self.data.popitem(last=False)
            if hasattr(old, "release"):
                old.release()
        val = factory()
        self.data[key] = val
        return val

    def clear(self):
        self.data.clear()


# Chaque contexte de routage occupe ~110 Mo : AERONAV_CTX_CACHE=1 sur un hébergement à 512 Mo
CTX = LRU(max(1, int(os.environ.get("AERONAV_CTX_CACHE", 16))))
ROT, CIRC, SWEEP = LRU(8), LRU(8), LRU(8)


def make_room():
    """Mémoire réduite : libère le dernier contexte de vol avant un calcul qui construit les siens."""
    if CTX.size == 1:
        for c in CTX.data.values():
            c.release()
        CTX.clear()


def clean(v):
    """Convertit une valeur Python / numpy / pandas en valeur JSON."""
    if v is None:
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) or math.isinf(v) else float(v)
    if isinstance(v, (list, tuple, np.ndarray)):
        return [clean(x) for x in v]
    if isinstance(v, dict):
        return {str(k): clean(x) for k, x in v.items()}
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v


def records(df: pd.DataFrame, drop=()):
    if df is None or not len(df):
        return []
    df = df.drop(columns=[c for c in drop if c in df.columns])
    return [clean(r) for r in df.to_dict("records")]


def wkt_coords(w):
    """WKT (polygone ou ligne) -> liste [lat, lon] pour Leaflet."""
    if not isinstance(w, str) or not w:
        return []
    g = shp_wkt.loads(w)
    xy = g.exterior.coords if g.geom_type == "Polygon" else g.coords
    return [[round(y, 4), round(x, 4)] for x, y in xy]


def apply_prices(p):
    C.CO2_PRICE_EUR_PER_T = float(p.co2_price)


def route_payload(res, check=None, alerts=None, with_legs=True):
    """Résultat du modèle 1 -> JSON."""
    t = res["totals"]
    out = dict(totals=clean(t), coords=[[round(a, 4), round(b, 4)] for a, b in res["coords"]],
               weather_zones=list(res.get("weather_zones", [])), airspaces=sorted(set(res.get("airspaces", []))),
               violations=list(res.get("violations", [])))
    if with_legs:
        lg = res["legs"].copy()
        lg["t_cum"] = lg.time_min.cumsum()
        step = max(1, len(lg) // 80)
        out["profile"] = records(lg.iloc[::step][["t_cum", "gs_kt", "wind_along_kt"]].round(1))
    if check is not None:
        out["check"] = records(check)
        out["n_violations"] = int((check.statut == "non_conforme").sum())
    if alerts is not None:
        out["alerts"] = records(alerts)
    return out
