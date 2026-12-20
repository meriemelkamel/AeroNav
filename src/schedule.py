"""Modèle 2 — Arbitrage vitesse / consommation / respect des horaires sur une rotation
(ordonnancement des escales sous contraintes de temps) — PLNE résolue avec OR-Tools (SCIP).

Données (extraites du graphe de connaissances + modèle 1) :
  tronçons l = 1..L de l'itinéraire (Route -HAS_LEG-> Leg -NEXT_LEG-> Leg), horaires programmés,
  temps d'escale minimal (Airport.min_turnaround_min, contrainte C_TURNAROUND), couvre-feux
  (Regulation -APPLIES_TO-> Airport, Regulation -IMPOSES-> Constraint {type:'COUVRE_FEU'}),
  passagers, EEE (EU ETS / CE 261).
  Pour chaque vol et chaque Mach s : temps bloc b[l,s] et carburant f[l,s] calculés
  sur la route optimale du modèle 1 (vent, interdictions, météo).

Variables :
  x[l,s] ∈ {0,1}   choix du Mach s pour le vol l
  dep[l], arr[l]   heures de départ / arrivée (minutes depuis 00:00, heure locale)
  r[l] ∈ [0, Rmax] réduction du temps d'escale (rotation accélérée, coûteuse)
  late[l] ≥ 0      retard à l'arrivée
  e261[l] ∈ {0,1}  retard ≥ 3 h (indemnisation CE 261/2004)
  div[l] ∈ {0,1}   déroutement (arrivée après le couvre-feu de la destination)

Contraintes :
  Σ_s x[l,s] = 1
  dep[l] ≥ prog_dep[l] + aléa[l] (retard subi) ;  dep[l] ≥ slot[l] (créneau ATC)
  dep[l] ≥ arr[l-1] + rotation_min[l] − r[l]
  arr[l] = dep[l] + Σ_s b[l,s] x[l,s]
  late[l] ≥ arr[l] − prog_arr[l]
  late[l] ≤ 179 + M · e261[l]
  arr[l] ≤ début_couvre_feu(dest) + M · div[l]

Objectif (€) :
  min Σ_l [ Σ_s (p_fuel + p_CO2·3,16) f[l,s] x[l,s] + c_retard·late[l]
           + indemnité·pax_l·e261[l] + C_déroutement·div[l] + c_rotation·r[l] ]
"""
import numpy as np
import pandas as pd
from ortools.linear_solver import pywraplp

from . import config as C
from .queries import q


def hhmm(t):
    t = int(round(t)); return f"{(t // 60) % 24:02d}:{t % 60:02d}"


def to_min(s):
    if not isinstance(s, str) or ":" not in s:
        return None
    h, m = s.split(":"); return int(h) * 60 + int(m)


def eu261_amount(dist_km):
    for lim, amt in sorted(C.EU261_COMP_EUR.items()):
        if dist_km <= lim:
            return amt


def leg_options(ro, rotation_df, fl=350, weights=None, **kw):
    """Pour chaque vol : route optimale (modèle 1) puis temps bloc / carburant pour chaque Mach."""
    weights = weights or {"cost_eur": 1}
    rows, routes = [], {}
    for _, f in rotation_df.iterrows():
        ctx = ro.build_context(f.aircraft, fl, f.origin, f.dest, **kw)
        best = ro.solve(ctx, weights)
        if best is None:
            raise ValueError(f"Aucune route conforme pour {f.origin}-{f.dest}")
        best["_ctx"] = ctx
        routes[f.id] = best
        for m in ctx.machs:
            r = ro.evaluate(ctx, best["path"], m)
            t = r["totals"]
            rows.append(dict(flight=f.id, mach=m, block_min=t["block_min"], fuel_kg=t["fuel_kg"],
                             co2_kg=t["co2_kg"], dist_km=t["dist_km"], co2_price=ctx.co2_price))
        ctx.release()
    return pd.DataFrame(rows), routes


def solve_rotation(rot, opts, curfews=None, delays=None, slots=None, fuel_price=C.FUEL_PRICE_EUR_PER_KG,
                   delay_cost=C.DELAY_COST_EUR_PER_MIN, max_turn_reduction=10, turn_cost=60.0,
                   fixed_mach=None, time_limit_s=20):
    """Résout la PLNE. delays = {vol: retard au départ (min)} ; slots = {vol: "HH:MM"} ;
    fixed_mach=valeur -> politique de référence (Mach imposé, sans arbitrage)."""
    slots = slots or {}; delays = delays or {}; curfews = curfews or {}
    solver = pywraplp.Solver.CreateSolver("SCIP") or pywraplp.Solver.CreateSolver("CBC")
    solver.SetTimeLimit(int(time_limit_s * 1000))
    M = 2000
    L = list(rot.id)
    x, dep, arr, red, late, e261, div = {}, {}, {}, {}, {}, {}, {}
    obj = []
    for i, f in enumerate(rot.itertuples()):
        o = opts[opts.flight == f.id]
        if fixed_mach is not None:
            o = o.iloc[[int(np.argmin(np.abs(o.mach.values - fixed_mach)))]]
        dep[f.id] = solver.NumVar(0, 3000, f"dep_{f.id}")
        arr[f.id] = solver.NumVar(0, 3000, f"arr_{f.id}")
        red[f.id] = solver.NumVar(0, max_turn_reduction if i > 0 else 0, f"red_{f.id}")
        late[f.id] = solver.NumVar(0, 3000, f"late_{f.id}")
        e261[f.id] = solver.BoolVar(f"e261_{f.id}")
        div[f.id] = solver.BoolVar(f"div_{f.id}")
        xs = {s.mach: solver.BoolVar(f"x_{f.id}_{s.mach}") for s in o.itertuples()}
        x[f.id] = xs
        solver.Add(sum(xs.values()) == 1)
        sd, sa = to_min(f.sched_dep), to_min(f.sched_arr)
        solver.Add(dep[f.id] >= sd + delays.get(f.id, 0))
        if f.id in slots:
            solver.Add(dep[f.id] >= to_min(slots[f.id]))
        if f.origin in curfews:  # pas de décollage avant la fin du couvre-feu
            solver.Add(dep[f.id] >= to_min(curfews[f.origin][1]))
        if i > 0:
            prev = L[i - 1]
            solver.Add(dep[f.id] >= arr[prev] + float(f.turnaround_min) - red[f.id])
        solver.Add(arr[f.id] == dep[f.id] + sum(float(s.block_min) * xs[s.mach] for s in o.itertuples()))
        solver.Add(late[f.id] >= arr[f.id] - sa)
        solver.Add(late[f.id] <= C.EU261_THRESHOLD_MIN - 1 + M * e261[f.id])
        if f.dest in curfews:  # atterrissage avant le début du couvre-feu, sinon déroutement
            solver.Add(arr[f.id] <= to_min(curfews[f.dest][0]) + M * div[f.id])
        else:
            solver.Add(div[f.id] == 0)
        comp = eu261_amount(o.dist_km.iloc[0]) * f.pax if (f.orig_eea or f.dest_eea) else 0
        co2p = o.co2_price.iloc[0] / 1000
        obj += [sum((fuel_price + C.CO2_PER_KG_FUEL * co2p) * float(s.fuel_kg) * xs[s.mach] for s in o.itertuples()),
                delay_cost * late[f.id], comp * e261[f.id], C.DIVERSION_COST_EUR * div[f.id], turn_cost * red[f.id]]
    solver.Minimize(sum(obj))
    status = solver.Solve()
    if status not in (pywraplp.Solver.OPTIMAL, pywraplp.Solver.FEASIBLE):
        return None
    rows = []
    for f in rot.itertuples():
        o = opts[opts.flight == f.id]
        m = [k for k, v in x[f.id].items() if v.solution_value() > 0.5][0]
        s = o[o.mach == m].iloc[0]
        co2p = s.co2_price / 1000
        rows.append(dict(
            vol=f.number, id=f.id, origine=f.origin, destination=f.dest, mach=m,
            dep_prog=f.sched_dep, arr_prog=f.sched_arr, dep=hhmm(dep[f.id].solution_value()),
            arr=hhmm(arr[f.id].solution_value()), dep_min=dep[f.id].solution_value(),
            arr_min=arr[f.id].solution_value(), retard_arr_min=round(late[f.id].solution_value(), 1),
            reduction_escale_min=round(red[f.id].solution_value(), 1), carburant_kg=s.fuel_kg, co2_kg=s.co2_kg,
            cout_carburant_co2_eur=(fuel_price + C.CO2_PER_KG_FUEL * co2p) * s.fuel_kg,
            indemnisation_ce261=e261[f.id].solution_value() > 0.5, deroutement=div[f.id].solution_value() > 0.5,
            pax=f.pax))
    res = pd.DataFrame(rows)
    return dict(plan=res, objective=solver.Objective().Value(), status=solver.StatusName() if hasattr(solver, "StatusName") else status,
                kpi=dict(cout_total_eur=solver.Objective().Value(), carburant_kg=res.carburant_kg.sum(),
                         co2_kg=res.co2_kg.sum(), retard_cumule_min=res.retard_arr_min.sum(),
                         ponctualite_pct=100 * (res.retard_arr_min <= 15).mean(),
                         deroutements=int(res.deroutement.sum()), vols_ce261=int(res.indemnisation_ce261.sum()),
                         minutes_pax_retard=float((res.retard_arr_min * res.pax).sum())))


def load_rotation(kg, rotation="ROT_ORY_A320"):
    """Tronçons de la rotation + couvre-feux (contraintes explicites du graphe)."""
    rot = kg.run(q("rotation"), {"rid": rotation})
    cf = kg.run(q("curfews"))
    curfews = {r.icao: tuple(r.plage.split("-")) for r in cf.itertuples()}
    return rot, curfews


def save_rotation(kg, rid, plan, opts, routes, ctx_season):
    """Réinjecte le plan optimisé dans les nœuds Leg (Mach, horaires, retard, carburant)."""
    from datetime import datetime
    for p in plan.itertuples():
        o = opts[(opts.flight == p.id) & (opts.mach == p.mach)].iloc[0]
        kg.run("""MATCH (l:Leg {id: $id}) SET l.status = 'OPTIMISE', l.mach = $mach, l.opt_dep = $dep, l.opt_arr = $arr,
                  l.delay_min = $delay, l.block_min = $block, l.fuel_kg = $fuel, l.co2_kg = $co2, l.season = $season,
                  l.updated_at = $ts""",
               dict(id=p.id, mach=float(p.mach), dep=p.dep, arr=p.arr, delay=float(p.retard_arr_min),
                    block=float(o.block_min), fuel=float(o.fuel_kg), co2=float(o.co2_kg), season=ctx_season,
                    ts=datetime.now().isoformat(timespec="seconds")))
