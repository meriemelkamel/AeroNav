"""Modèle de performance avion : consommation en croisière.

Base : modèle OpenAP (FuelFlow, Drag) — TU Delft.
Ajout : traînée d'onde (compressibilité) par la loi de Lock, ΔCd = 20 (M − Mcrit)^4,
avec Mcrit = Mdd − (0.1/80)^(1/3). Sans cet ajout, OpenAP n'aurait pas de vitesse
optimale réaliste et l'arbitrage vitesse / consommation disparaîtrait.
"""
from functools import lru_cache
import numpy as np
from openap import FuelFlow, Drag, prop
from . import config as C
from .geo import mach_to_tas_kt


@lru_cache(maxsize=None)
def _models(code):
    code = code.lower()
    return FuelFlow(code), Drag(code), prop.aircraft(code)["wing"]["area"]


def isa_density(fl):
    h = np.asarray(fl, float) * 100 * 0.3048
    T = np.where(h < 11000, 288.15 - 0.0065 * h, 216.65)
    p = np.where(h < 11000, 101325 * (T / 288.15) ** 5.2559, 22632 * np.exp(-9.80665 * (h - 11000) / (287.05 * 216.65)))
    return p / (287.05 * T)


def fuel_flow_kg_s(code, mass_kg, mach, fl):
    """Débit carburant en croisière (kg/s), vectorisé."""
    ff, dr, S = _models(code)
    mdd = C.AIRCRAFT[code.lower()]["mdd"]
    mach = np.asarray(mach, float); fl = np.asarray(fl, float); mass = np.asarray(mass_kg, float)
    tas = mach_to_tas_kt(mach, fl); alt = fl * 100
    base = ff.enroute(mass=mass, tas=tas, alt=alt)
    D = dr.clean(mass=mass, tas=tas, alt=alt)
    mcrit = mdd - (0.1 / 80) ** (1 / 3)
    V = tas * 0.514444
    dD = 0.5 * isa_density(fl) * V ** 2 * S * 20 * np.maximum(0, mach - mcrit) ** 4
    return base * (D + dD) / D


@lru_cache(maxsize=None)
def _phase(code, mass_t, fl, mach, climb):
    """Intègre une phase de montée (3 000 ft -> FL) ou de descente (FL -> 3 000 ft) par pas de 250 ft.
    Profil OpenAP WRAP : CAS constante puis Mach constant (point de croisement), vitesses verticales types.
    Sous 3 000 ft, le carburant est déjà compté dans le cycle LTO de l'avion (lto_fuel_kg)."""
    from openap import WRAP, aero
    code = code.lower()
    w = WRAP(code); ff = _models(code)[0]
    if climb:
        vcas, vs1, vs2 = w.climb_const_vcas()["default"], w.climb_vs_concas()["default"], w.climb_vs_conmach()["default"]
    else:
        vcas, vs1, vs2 = w.descent_const_vcas()["default"], w.descent_vs_concas()["default"], w.descent_vs_conmach()["default"]
    hs = np.arange(3000, fl * 100 + 1, 250) * aero.ft
    t = d = f = 0.0
    m = mass_t * 1000.0
    for h0, h1 in zip(hs[:-1], hs[1:]):
        h = (h0 + h1) / 2
        tas_c, tas_m = aero.cas2tas(vcas, h), aero.mach2tas(mach, h)
        tas, vs = (tas_c, abs(vs1)) if tas_c < tas_m else (tas_m, abs(vs2))
        dt = (h1 - h0) / vs
        fr = float(ff.enroute(mass=m, tas=tas / aero.kts, alt=h / aero.ft, vs=(vs if climb else -vs) / aero.fpm))
        t += dt; d += tas * dt; f += fr * dt
        m += -fr * dt if climb else 0.0
    return t / 60, d / 1000, f


def climb_descent(code, tow_kg, fl, mach):
    """Montée et descente explicites : {'climb'|'descent': (minutes, km, kg)}.
    Masse arrondie à la tonne pour la mise en cache ; descente à ~80 % de la masse au décollage."""
    m = int(round(tow_kg / 1000))
    return {"climb": _phase(code, m, int(fl), round(float(mach), 3), True),
            "descent": _phase(code, int(round(0.8 * m)), int(fl), round(float(mach), 3), False)}


def zero_fuel_mass(ac_row, pax=None):
    pax = pax if pax is not None else ac_row["pax_typical"] * C.LOAD_FACTOR
    return ac_row["oew_kg"] + pax * C.PAX_MASS_KG


def reserve_fuel(trip_fuel_kg, hourly_burn_kg):
    """Réserve réglementaire simplifiée : 5 % contingence + 30 min d'attente + dégagement (~45 min)."""
    return 0.05 * trip_fuel_kg + 1.25 * hourly_burn_kg
