"""Boucle graphe de connaissances <-> recherche opérationnelle, par type d'itinéraire.

  Neo4j (Cypher)  --extraction-->  modèles RO  --résultats-->  Neo4j (Leg, Route, CROSSES, SUBJECT_TO...)

  VOL       : modèle 1 (routage météo-optimal) + modèle 4 (conformité)
  ROTATION  : modèle 1 par tronçon + modèle 2 (arbitrage vitesse / horaires, PLNE)
  CIRCUIT   : modèle 1 (matrice entre escales) + modèle 3 (ordonnancement des escales, CP-SAT)
"""
from . import config as C
from .queries import q
from .compliance import check_route, n_violations, save_leg_result, update_route_kpis, ensure_route
from .schedule import load_rotation, leg_options, solve_rotation, save_rotation
from .circuit import load_circuit, solve_circuit


def route_info(kg, rid):
    r = kg.run(q("routes_list")).set_index("id").loc[rid]
    legs = kg.run(q("route_legs"), {"rid": rid})
    return r, legs


def optimize_flight(kg, ro, rid, weights, fl=350, mach=None, season="hiver", disabled=(), avoid_cb=True,
                    scenario="Coût minimal", save=True, **kw):
    r, legs = route_info(kg, rid)
    out = []
    for l in legs.itertuples():
        ctx = ro.build_context(r.aircraft, fl, l.origin, l.dest, disabled=disabled, avoid_cb=avoid_cb, season=season, **kw)
        if not ctx.refs:
            out.append(dict(leg=l.leg, ctx=ctx, route=None, check=None))
            if save:
                kg.run("MATCH (l:Leg {id: $id}) SET l.status = 'AUCUNE_ROUTE_CONFORME', l.compliant = false",
                       dict(id=l.leg))
            continue
        res = ro.solve(ctx, weights, mach)
        chk = check_route(kg, ro, ctx, res, disabled)
        if save:
            save_leg_result(kg, l.leg, ctx, res, scenario, n_violations(chk) == 0)
        out.append(dict(leg=l.leg, ctx=ctx, route=res, check=chk))
    if save:
        if all(o["route"] is None for o in out):
            kg.run("""MATCH (r:Route {id: $id}) SET r.status = 'AUCUNE_ROUTE_CONFORME', r.compliant = false,
                      r.n_violations = 1""", dict(id=rid))
        else:
            update_route_kpis(kg, rid, scenario)
    return out


def optimize_rotation(kg, ro, rid, delays=None, slots=None, season="hiver", fl=350, fixed_mach=None,
                      delay_cost=C.DELAY_COST_EUR_PER_MIN, fuel_price=C.FUEL_PRICE_EUR_PER_KG, save=True,
                      opts_routes=None, ignore_curfews=False, **kw):
    rot, curfews = load_rotation(kg, rid)
    opts, routes = opts_routes or leg_options(ro, rot, fl=fl, season=season, fuel_price=fuel_price, **kw)
    res = solve_rotation(rot, opts, curfews={} if ignore_curfews else curfews, delays=delays, slots=slots,
                         fixed_mach=fixed_mach, delay_cost=delay_cost, fuel_price=fuel_price)
    res["rot"], res["opts"], res["routes"], res["curfews"] = rot, opts, routes, curfews
    if save and res:
        for f in rot.itertuples():
            r = routes[f.id]
            ctx = r["_ctx"]
            save_leg_result(kg, f.id, ctx, r, "Rotation optimisée", True)
        save_rotation(kg, rid, res["plan"], opts, routes, season)
        update_route_kpis(kg, rid, "Rotation : coût total (carburant + CO2 + retards)")
    return res


def optimize_circuit(kg, ro, rid, season="hiver", fl=350, weights=None, w_comfort=1.0, w_duration=0.0,
                     hourly_cost=0.0, fixed_order=None, ignore_rules=False, save=True, matrix=None, ctx=None, **kw):
    stops, win, curfews, compat = load_circuit(kg, rid)
    bad = sorted(set(stops.icao) - compat)
    if bad:
        return dict(status=f"Escales incompatibles avec l'avion : {bad}", plan=None, kpi=None)
    airports = list(stops.icao)
    if ctx is None:
        ctx = ro.build_context(stops.aircraft.iloc[0], fl, airports[0], airports[1], airports=airports,
                               ref_dist_km=2000, season=season, **kw)
    M = matrix or ro.pair_matrix(ctx, airports, weights or {"cost_eur": 1})
    res = solve_circuit(stops, M, season, ("00:00", "23:59") if ignore_rules else win,
                        {} if ignore_rules else curfews, w_comfort=w_comfort, w_duration=w_duration,
                        hourly_cost=hourly_cost, fixed_order=fixed_order)
    res.update(stops=stops, matrix=M, ctx=ctx, dep_window=win, curfews=curfews)
    if save and res.get("plan") is not None:
        p = res["plan"]
        legs = [(f"{rid}_L{s}", s, a, b, "") for s, a, b in zip(p.seq, p.origine, p.destination)]
        ensure_route(kg, rid, "CIRCUIT", kg.run("MATCH (r:Route {id: $id}) RETURN r.name AS n", {"id": rid}).n.iloc[0],
                     stops.aircraft.iloc[0], int(stops.pax.iloc[0]), legs)
        for (lid, s, a, b, _), row in zip(legs, p.itertuples()):
            save_leg_result(kg, lid, ctx, M[(a, b)], "Circuit optimisé", True,
                            dep=row.depart_local, arr=row.arrivee_local)
        update_route_kpis(kg, rid, "Circuit : coût + confort")
    return res
