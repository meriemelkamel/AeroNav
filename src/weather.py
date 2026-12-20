"""Conditions météorologiques et climatiques : deux scénarios saisonniers (hiver / été).

Vent : par défaut, champ analytique réaliste (synthétique) :
  - hiver : courant-jet polaire fort et ondulant sur l'Atlantique Nord (~165 kt au cœur),
            courant-jet subtropical actif (Afrique du Nord → Golfe) ;
  - été   : courant-jet polaire plus faible (~85 kt) et décalé vers 55°N, subtropical faible.
Données réelles : déposer data/inputs/winds_<saison>.csv (colonnes lat, lon, fl, u_kt, v_kt),
par exemple extrait d'ERA5 (Copernicus CDS) ou de NOAA GFS ; il remplace alors le champ analytique.

Les zones météo (turbulence, orages) sont lues dans data/inputs/weather_zones.json.
"""
from functools import lru_cache
import numpy as np
import pandas as pd
from scipy.interpolate import RegularGridInterpolator
from . import config as C

_POLAR_FL = {330: 0.90, 350: 1.00, 370: 0.93, 390: 0.82}
_STJ_FL = {330: 0.70, 350: 0.82, 370: 0.94, 390: 1.00}


def _fl_factor(table, fl):
    fls = np.array(sorted(table)); vals = np.array([table[k] for k in fls])
    return np.interp(fl, fls, vals)


def _analytic(lat, lon, fl, season):
    if season == "ete":
        k = 2 * np.pi / 120.0; base_lat, amp, w = 55, 5, 5.0
        speed_j = 25 + 60 * np.exp(-((lon + 40) / 45) ** 2)
        stj = (15 + 25 * np.exp(-((lon - 30) / 30) ** 2)) * np.exp(-((lat - 39) / 4) ** 2)
        bg = np.where(lat > 30, 10.0, -10.0)
    else:
        k = 2 * np.pi / 110.0; base_lat, amp, w = 47, 7, 4.5
        speed_j = 40 + 110 * np.exp(-((lon + 45) / 40) ** 2)
        stj = (30 + 90 * np.exp(-((lon - 30) / 30) ** 2)) * np.exp(-((lat - 28.5) / 3.5) ** 2)
        bg = np.where(lat > 25, 15.0, -8.0)
    phi_j = base_lat + amp * np.sin(k * (lon + 50))
    slope = amp * k * np.cos(k * (lon + 50))
    core = speed_j * np.exp(-((lat - phi_j) / w) ** 2) * _fl_factor(_POLAR_FL, fl)
    ang = np.arctan(slope * np.cos(np.radians(lat)))
    u = core * np.cos(ang) + stj * _fl_factor(_STJ_FL, fl) + bg
    v = core * np.sin(ang)
    return u, v


@lru_cache(maxsize=None)
def _file_interp(season, fl):
    f = C.INPUTS / f"winds_{season}.csv"
    if not f.exists():
        return None
    d = pd.read_csv(f)
    d = d[d.fl == fl].sort_values(["lat", "lon"])
    lats, lons = np.sort(d.lat.unique()), np.sort(d.lon.unique())
    U = d.u_kt.values.reshape(len(lats), len(lons)); V = d.v_kt.values.reshape(len(lats), len(lons))
    return (RegularGridInterpolator((lats, lons), U, bounds_error=False, fill_value=None),
            RegularGridInterpolator((lats, lons), V, bounds_error=False, fill_value=None))


def wind_uv(lat, lon, fl, season="hiver"):
    """Vent (u vers l'est, v vers le nord) en nœuds."""
    lat = np.asarray(lat, float); lon = np.asarray(lon, float)
    it = _file_interp(season, int(fl))
    if it is not None:
        pts = np.column_stack([lat.ravel(), lon.ravel()])
        return it[0](pts).reshape(lat.shape), it[1](pts).reshape(lat.shape)
    return _analytic(lat, lon, fl, season)


def wind_source(season):
    return "fichier " + f"winds_{season}.csv" if (C.INPUTS / f"winds_{season}.csv").exists() else "champ analytique synthétique"
