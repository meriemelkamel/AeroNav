"""Modèle 3 — Ordonnancement des escales d'un circuit sous contraintes de temps
(problème de tournée avec fenêtres de temps, TSPTW asymétrique) — OR-Tools CP-SAT.

C'est l'équivalent aérien de la planification d'une croisière : un avion part de sa base,
visite toutes les escales une fois et revient, en choisissant l'ORDRE des escales et les HORAIRES.

Données (graphe de connaissances + modèle 1) :
  - escales : (Route {type:'CIRCUIT'})-[:CALLS_AT {stay_min_h, stay_max_h, window_start_h, window_end_h}]->(Airport)
  - compatibilité : (Aircraft)-[:COMPATIBLE_WITH]->(Airport)
  - règles : C_DEP_WINDOW (départs entre 08:00 et 20:00 locales), couvre-feux (C_CURFEW_*),
             durée maximale du circuit (Route.max_duration_h), décalages horaires (Airport.utc_offset_*)
  - coûts asymétriques entre escales (vent) : matrice de routes optimales du modèle 1
    (temps bloc, carburant, CO2, coût, inconfort)

Variables (temps en minutes UTC depuis J0 00:00 UTC) :
  x[i,j] ∈ {0,1} : le vol i -> j est effectué (contrainte de circuit hamiltonien AddCircuit)
  arr[j], dep[j] : arrivée et départ à l'escale j ;  fin : retour à la base
  jour_i, h_i    : décomposition dep_i + décalage_i = 1440·jour_i + h_i  (h_i dans la plage de départ)
  jarr_j, g_j    : décomposition de l'arrivée locale (g_j hors couvre-feu)

Contraintes :
  x[i,j] = 1  =>  arr[j] = dep[i] + bloc[i,j]
  stay_min_j ≤ dep[j] − arr[j] ≤ stay_max_j
  window_start_j ≤ arr[j] − t0 ≤ window_end_j       (fenêtre d'arrivée, ex. événement)
  fin − t0 ≤ durée_max
Objectif (€) : Σ x[i,j]·(coût_ij + λ_confort·inconfort_ij·50 €) + λ_durée·(fin − départ)·coût_horaire
"""
import numpy as np
import pandas as pd
from ortools.sat.python import cp_model
from .queries import q
from .schedule import to_min

TURB_EUR_PER_MIN = 50.0


def load_circuit(kg, rid):
    stops = kg.run(q("circuit_stops"), {"rid": rid})
    rules = kg.run(q("circuit_rules"), {"rid": rid})
    curf = kg.run(q("curfews"))
    win = rules[rules.type == "FENETRE_HORAIRE"].valeur
    dep_window = tuple(win.iloc[0].split("-")) if len(win) else ("00:00", "23:59")
    curfews = {r.icao: tuple(r.plage.split("-")) for r in curf.itertuples()}
    compat = set(kg.run(q("compatible_airports"), {"ac": stops.aircraft.iloc[0]}).icao)
    return stops, dep_window, curfews, compat


def fmt_local(t_utc, off_h):
    t = int(round(t_utc + 60 * off_h))
    return f"J{t // 1440} {(t % 1440) // 60:02d}:{t % 60:02d}"


def solve_circuit(stops, matrix, season="hiver", dep_window=("08:00", "20:00"), curfews=None,
                  w_comfort=1.0, w_duration=0.0, hourly_cost=0.0, fixed_order=None, time_limit_s=20):
    """matrix[(a, b)] = résultat du modèle 1 (totals : block_min, fuel_kg, co2_kg, cost_eur, turbulence_min)."""
    curfews = curfews or {}
    off_col = f"utc_offset_{season}"
    st = stops.reset_index(drop=True)
    base = st[st.role == "BASE"].icao.iloc[0]
    nodes = [base] + [i for i in st.icao if i != base]
    S = st.set_index("icao")
    n = len(nodes)
    off = {a: int(S.loc[a, off_col]) for a in nodes}
    t0 = -60 * off[base]                                   # J0 00:00 heure locale de la base, en UTC
    start = t0 + to_min(str(S.loc[base, "start_local"]) or "09:00")
    H = int(t0 + 60 * float(S.loc[base, "max_duration_h"]))
    wd0, wd1 = to_min(dep_window[0]), to_min(dep_window[1])

    m = cp_model.CpModel()
    lits, arcs = {}, []
    for i, a in enumerate(nodes):
        for j, b in enumerate(nodes):
            if i != j and (a, b) in matrix:
                lits[i, j] = m.NewBoolVar(f"x_{a}_{b}")
                arcs.append((i, j, lits[i, j]))
    m.AddCircuit(arcs)
    dep = {i: m.NewIntVar(start if i == 0 else 0, H, f"dep_{nodes[i]}") for i in range(n)}
    arr = {i: m.NewIntVar(0, H, f"arr_{nodes[i]}") for i in range(1, n)}
    fin = m.NewIntVar(0, H, "retour_base")
    for (i, j), x in lits.items():
        blk = int(round(matrix[(nodes[i], nodes[j])]["totals"]["block_min"]))
        m.Add((fin if j == 0 else arr[j]) == dep[i] + blk).OnlyEnforceIf(x)
    for i, a in enumerate(nodes):
        # départs dans la plage horaire locale (contrainte C_DEP_WINDOW)
        day = m.NewIntVar(0, 30, f"jour_dep_{a}"); h = m.NewIntVar(wd0, wd1, f"h_dep_{a}")
        m.Add(dep[i] + 60 * off[a] == 1440 * day + h)
        if i == 0:
            continue
        r = S.loc[a]
        m.Add(dep[i] - arr[i] >= int(60 * r.stay_min_h)); m.Add(dep[i] - arr[i] <= int(60 * r.stay_max_h))
        if r.window_start_h >= 0:
            m.Add(arr[i] >= t0 + int(60 * r.window_start_h))
        if r.window_end_h >= 0:
            m.Add(arr[i] <= t0 + int(60 * r.window_end_h))
    # couvre-feux : arrivée locale hors plage (ex. 23:30-06:00 -> 06:00 ≤ heure ≤ 23:30)
    for i, a in enumerate(nodes):
        if a in curfews:
            t_arr = fin if i == 0 else arr[i]
            d = m.NewIntVar(0, 30, f"jour_arr_{a}"); g = m.NewIntVar(to_min(curfews[a][1]), to_min(curfews[a][0]), f"h_arr_{a}")
            m.Add(t_arr + 60 * off[a] == 1440 * d + g)
    if fixed_order:  # évaluer un ordre imposé (ex. ordre du catalogue)
        seq = [base] + list(fixed_order) + [base]
        for a, b in zip(seq, seq[1:]):
            m.Add(lits[nodes.index(a), nodes.index(b)] == 1)
    obj = []
    for (i, j), x in lits.items():
        t = matrix[(nodes[i], nodes[j])]["totals"]
        obj.append(int(round(t["cost_eur"] + w_comfort * TURB_EUR_PER_MIN * t["turbulence_min"])) * x)
    if w_duration > 0 and hourly_cost > 0:  # coût de la durée du circuit (hébergement, équipage...)
        obj.append(max(1, int(round(w_duration * hourly_cost / 60))) * (fin - dep[0]))
    m.Minimize(sum(obj))
    solver = cp_model.CpSolver(); solver.parameters.max_time_in_seconds = time_limit_s
    solver.parameters.num_workers = 8
    status = solver.Solve(m)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return dict(status=solver.StatusName(status), plan=None, kpi=None)
    # reconstruction de l'itinéraire
    succ = {i: j for (i, j), x in lits.items() if solver.Value(x)}
    order, i = [0], 0
    while True:
        i = succ[i]; order.append(i)
        if i == 0:
            break
    rows = []
    for k, (i, j) in enumerate(zip(order, order[1:])):
        a, b = nodes[i], nodes[j]; t = matrix[(a, b)]["totals"]
        ta = solver.Value(fin) if j == 0 else solver.Value(arr[j])
        td = solver.Value(dep[i])
        rows.append(dict(seq=k + 1, origine=a, destination=b, depart_local=fmt_local(td, off[a]),
                         arrivee_local=fmt_local(ta, off[b]), dep_utc_min=td, arr_utc_min=ta,
                         sejour_h=(solver.Value(dep[j]) - ta) / 60 if j != 0 else 0.0,
                         bloc_min=t["block_min"], carburant_kg=t["fuel_kg"], co2_kg=t["co2_kg"], cout_eur=t["cost_eur"],
                         inconfort=t["turbulence_min"], distance_km=t["dist_km"],
                         zones_meteo=", ".join(matrix[(a, b)]["weather_zones"])))
    plan = pd.DataFrame(rows)
    dur_h = (solver.Value(fin) - solver.Value(dep[0])) / 60
    kpi = dict(ordre=" → ".join(nodes[i] for i in order), cout_vols_eur=plan.cout_eur.sum(),
               carburant_kg=plan.carburant_kg.sum(), co2_kg=plan.co2_kg.sum(), inconfort=plan.inconfort.sum(),
               distance_km=plan.distance_km.sum(), duree_totale_h=dur_h, temps_vol_h=plan.bloc_min.sum() / 60,
               objectif=solver.ObjectiveValue(), statut=solver.StatusName(status))
    return dict(status=solver.StatusName(status), plan=plan, kpi=kpi, order=[nodes[i] for i in order])
