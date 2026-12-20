"""Modèles de recherche opérationnelle exposés par l'API.

POST /api/optimize/flight        modèle 1 (routage météo-optimal) + modèle 4 (conformité)
POST /api/optimize/flight/save   enregistre un scénario dans Neo4j (Leg, PASSES_THROUGH, CROSSES, SUBJECT_TO)
POST /api/optimize/sweep         énumération niveau de vol x Mach (front durée / carburant)
POST /api/optimize/rotation      modèle 2 (PLNE OR-Tools) : arbitrage vitesse / consommation / horaires
POST /api/optimize/circuit       modèle 3 (CP-SAT) : ordonnancement des escales
"""
import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from src.routing import SCENARIOS
from src.compliance import check_route, alerts, n_violations, save_leg_result, update_route_kpis, save_free_route
from src.pipeline import optimize_rotation, optimize_circuit
from src.schedule import to_min
from ..core import kg, ro, compute_lock, CTX, ROT, CIRC, SWEEP, make_room, apply_prices, route_payload, records, clean
from ..schemas import FlightRequest, SaveFlightRequest, SweepRequest, RotationRequest, CircuitRequest

router = APIRouter(prefix="/api/optimize", tags=["optimisation"])


def _ctx(req):
    s = req.settings
    apply_prices(s)
    key = (req.aircraft, req.fl, req.origin, req.dest) + s.key()
    return CTX.get(key, lambda: ro().build_context(req.aircraft, req.fl, req.origin, req.dest, disabled=s.disabled,
                                                   avoid_cb=s.avoid_cb, fuel_price=s.fuel_price,
                                                   time_cost=s.time_cost, season=s.season))


def _weights(req):
    w = {n: SCENARIOS[n] for n in req.scenarios if n in SCENARIOS}
    if req.custom_weights and any(v > 0 for v in req.custom_weights.values()):
        w["Personnalisé"] = {k: float(v) for k, v in req.custom_weights.items() if v > 0}
    return w


@router.post("/flight")
def flight(req: FlightRequest):
    with compute_lock():
        ctx = _ctx(req)
        g, r = kg(), ro()
        if not ctx.refs:
            blocked = pd.Series([x for v in ctx.forbidden.values() for x in v]).value_counts()
            return dict(feasible=False, aircraft=ctx.ac["code"], origin=req.origin, dest=req.dest,
                        reason="Aucune route conforme : les contraintes du graphe rendent ce vol impossible pour cet avion.",
                        blocked=[dict(rule=k, waypoints=int(v)) for k, v in blocked.items()])
        mach = req.mach or ctx.ac["mach_cruise"]
        gc = r.great_circle(ctx, mach)
        out = dict(feasible=True, aircraft=ctx.ac["code"], origin=req.origin, dest=req.dest, fl=ctx.fl, mach=mach,
                   season=ctx.season, machs=ctx.machs,
                   airports={k: dict(lat=ctx.coords[f"{p}_{k}"][0], lon=ctx.coords[f"{p}_{k}"][1])
                             for k, p in ((req.origin, "DEP"), (req.dest, "ARR"))},
                   great_circle=route_payload(gc, check_route(g, r, ctx, gc, req.settings.disabled), with_legs=False),
                   scenarios={})
        for name, w in _weights(req).items():
            res = r.solve(ctx, w, mach)
            chk = check_route(g, r, ctx, res, req.settings.disabled)
            out["scenarios"][name] = route_payload(res, chk, alerts(g, ctx, res))
        sc = out["scenarios"]
        if sc:
            best = min(sc, key=lambda n: sc[n]["totals"]["cost_eur"])
            ref = sc.get("Distance minimale (référence)")
            out["best"] = best
            if ref:
                b, a = sc[best]["totals"], ref["totals"]
                out["gains"] = {k: clean(b[k] - a[k]) for k in ["fuel_kg", "co2_kg", "block_min", "cost_eur", "turbulence_min"]}
                out["gains_pct"] = {k: clean(100 * (b[k] / a[k] - 1)) for k in ["fuel_kg", "cost_eur"] if a[k]}
        if req.pareto:
            pf = r.pareto(ctx, "co2_kg", "turbulence_min", mach, n=9)
            out["pareto"] = records(pf[["lam", "x", "y", "non_domine"]])
        return out


@router.post("/flight/save")
def save_flight(req: SaveFlightRequest):
    with compute_lock():
        ctx = _ctx(req)
        if not ctx.refs:
            raise HTTPException(400, "Aucune route conforme à enregistrer.")
        w = _weights(req).get(req.scenario) or SCENARIOS.get(req.scenario) or SCENARIOS["Coût minimal"]
        res = ro().solve(ctx, w, req.mach or ctx.ac["mach_cruise"])
        ok = n_violations(check_route(kg(), ro(), ctx, res, req.settings.disabled)) == 0
        if req.route_id and req.leg_id:
            save_leg_result(kg(), req.leg_id, ctx, res, req.scenario, ok)
            update_route_kpis(kg(), req.route_id, req.scenario)
            rid = req.route_id
        else:
            rid = save_free_route(kg(), ctx, res, req.scenario, ok)
        return dict(saved=True, route_id=rid, compliant=ok)


@router.post("/sweep")
def sweep(req: SweepRequest):
    with compute_lock():
        make_room()
        s = req.settings
        apply_prices(s)
        key = (req.aircraft, req.origin, req.dest) + s.key()
        sw = SWEEP.get(key, lambda: ro().sweep(req.aircraft, req.origin, req.dest, {"cost_eur": 1}, disabled=s.disabled,
                                               avoid_cb=s.avoid_cb, fuel_price=s.fuel_price, time_cost=s.time_cost,
                                               season=s.season))
        if not len(sw):
            return dict(points=[], best=None)
        best = sw.loc[sw.cost_eur.idxmin()]
        return dict(points=records(sw.drop(columns=["route"])), best=clean(best.drop("route").to_dict()))


def _rotation_cache(req):
    s = req.settings
    apply_prices(s)
    return ROT.get((req.route_id,) + s.key(), lambda: (lambda r: (r["opts"], r["routes"]))(
        optimize_rotation(kg(), ro(), req.route_id, season=s.season, save=False, disabled=s.disabled,
                          avoid_cb=s.avoid_cb, fuel_price=s.fuel_price, time_cost=s.time_cost)))


@router.post("/rotation")
def rotation(req: RotationRequest):
    with compute_lock():
        make_room()
        s = req.settings
        try:
            cache = _rotation_cache(req)
        except ValueError as e:
            raise HTTPException(400, str(e))
        kw = dict(delays=req.delays, slots={k: v for k, v in req.slots.items() if to_min(v) is not None},
                  season=s.season, save=False, opts_routes=cache, delay_cost=s.delay_cost, fuel_price=s.fuel_price)
        opt = optimize_rotation(kg(), ro(), req.route_id, **kw)
        ref = optimize_rotation(kg(), ro(), req.route_id, fixed_mach=req.reference_mach, **kw)
        if req.save:
            optimize_rotation(kg(), ro(), req.route_id, **{**kw, "save": True})
        opts, routes = cache
        legs = []
        for f in opt["rot"].itertuples():
            rr = routes[f.id]
            legs.append(dict(id=f.id, number=f.number, origin=f.origin, dest=f.dest, sched_dep=f.sched_dep,
                             sched_arr=f.sched_arr, pax=int(f.pax),
                             coords=[[round(a, 4), round(b, 4)] for a, b in rr["coords"]],
                             weather_zones=list(rr["weather_zones"])))
        out = dict(route_id=req.route_id, legs=legs, curfews={k: list(v) for k, v in opt["curfews"].items()},
                   optimized=dict(plan=records(opt["plan"]), kpi=clean(opt["kpi"])),
                   reference=dict(plan=records(ref["plan"]), kpi=clean(ref["kpi"]), mach=req.reference_mach),
                   options=records(opts[["flight", "mach", "block_min", "fuel_kg"]].round(1)), saved=req.save)
        if req.sensitivity_leg:
            sens = []
            for d in range(0, 181, 10):
                for lab, fm in [("optimise", None), ("mach_fixe", req.reference_mach)]:
                    k = optimize_rotation(kg(), ro(), req.route_id, fixed_mach=fm,
                                          **{**kw, "delays": {req.sensitivity_leg: d}})["kpi"]
                    sens.append(dict(retard=d, politique=lab, cout=k["cout_total_eur"], deroutements=k["deroutements"]))
            df = pd.DataFrame(sens).pivot_table(index="retard", columns="politique", values="cout").reset_index()
            out["sensitivity"] = records(df)
        return out


@router.post("/circuit")
def circuit(req: CircuitRequest):
    with compute_lock():
        make_room()
        s = req.settings
        apply_prices(s)

        def build():
            r = optimize_circuit(kg(), ro(), req.route_id, season=s.season, save=False, disabled=s.disabled,
                                 avoid_cb=s.avoid_cb, fuel_price=s.fuel_price, time_cost=s.time_cost)
            if r.get("ctx") is not None:
                r["ctx"].release()
            return r.get("matrix"), r.get("ctx"), r
        M, ctx, first = CIRC.get((req.route_id,) + s.key(), build)
        if M is None:
            raise HTTPException(400, first.get("status", "Circuit impossible"))
        kw = dict(season=s.season, matrix=M, ctx=ctx, w_comfort=req.w_comfort, w_duration=req.w_duration,
                  hourly_cost=req.hourly_cost)
        res = optimize_circuit(kg(), ro(), req.route_id, save=req.save, **kw)
        if res.get("plan") is None:
            return dict(feasible=False, status=res["status"])
        stops = res["stops"]
        base = stops[stops.role == "BASE"].icao.iloc[0]
        cat = [i for i in stops.sort_values("catalogue_seq").icao if i != base]
        ref = optimize_circuit(kg(), ro(), req.route_id, save=False, fixed_order=cat, **kw)

        def legs(plan):
            return [dict(**clean(p), coords=[[round(a, 4), round(b, 4)] for a, b in M[(p["origine"], p["destination"])]["coords"]])
                    for p in plan.to_dict("records")]
        return dict(feasible=True, route_id=req.route_id, stops=records(stops), dep_window=list(res["dep_window"]),
                    curfews={k: list(v) for k, v in res["curfews"].items()},
                    optimized=dict(kpi=clean(res["kpi"]), legs=legs(res["plan"])),
                    catalogue=dict(kpi=clean(ref["kpi"]), legs=legs(ref["plan"])) if ref.get("plan") is not None else None,
                    saved=req.save)
