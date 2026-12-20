"""Étape 3 — Optimisation de tous les itinéraires du graphe + validation sur cas réalistes.

Les résultats sont réécrits dans Neo4j (Leg, Route) et exportés dans results/*.csv.
Validation de l'intérêt du couplage graphe de connaissances + recherche opérationnelle :
  A. routage : RO seule (sans les contraintes du graphe) vs RO + graphe
  B. rotation : planification sans les couvre-feux du graphe vs avec
  C. circuit : ordre du catalogue vs ordre optimisé ; planning sans les règles du graphe vs avec
Usage : python scripts/run_experiments.py [--season hiver|ete]
"""
import sys, time, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pandas as pd
from src import config as C
from src.kg import connect
from src.queries import q
from src.routing import RouteOptimizer, SCENARIOS
from src.compliance import check_route, n_violations
from src.schedule import to_min
from src.pipeline import optimize_flight, optimize_rotation, optimize_circuit

FLIGHTS = [("VOL_CDG_JFK", 350), ("VOL_JFK_CDG", 350), ("VOL_CDG_DXB", 370), ("VOL_CDG_DXB_A388", 370),
           ("VOL_CDG_JFK_A320", 350)]
ALL_RULES = ["REG_CZ_UKR", "REG_EU_RUS", "REG_EU_BLR", "REG_CZ_LBY", "REG_CZ_SYR", "REG_CZ_IRQ", "REG_CZ_IRN",
             "REG_NAT_HLA", "REG_ETOPS"]


def flights(kg, ro, season):
    rows, abl = [], []
    for rid, fl in FLIGHTS:
        t0 = time.time()
        out = optimize_flight(kg, ro, rid, SCENARIOS["Coût minimal"], fl=fl, season=season)[0]
        ctx, best = out["ctx"], out["route"]
        r = kg.run(q("routes_list")).set_index("id").loc[rid]
        if best is None:
            rows.append(dict(itineraire=rid, avion=r.aircraft, od=f"{ctx.origin}-{ctx.dest}", saison=season,
                             resultat="Aucune route conforme (contraintes NAT HLA / ETOPS du graphe)"))
            free = ro.build_context(r.aircraft, fl, ctx.origin, ctx.dest, disabled=ALL_RULES, avoid_cb=False, season=season)
            rf = ro.solve(free, SCENARIOS["Coût minimal"])
            chk = check_route(kg, ro, ctx, rf)
            abl.append(dict(experience="A. Routage", cas=rid, saison=season, sans_graphe_cout_eur=round(rf["totals"]["cost_eur"]),
                            avec_graphe_cout_eur=None, sans_graphe_violations=n_violations(chk), avec_graphe_violations=0,
                            detail="sans graphe : route proposée mais illégale (" + ", ".join(chk[chk.statut == "non_conforme"].contrainte)
                                   + ") ; avec graphe : vol refusé"))
            print(f"{rid:20s} aucune route conforme | sans graphe : {abl[-1]['sans_graphe_violations']} violation(s)")
            continue
        ref = ro.solve(ctx, SCENARIOS["Distance minimale (référence)"])["totals"]
        gc = ro.great_circle(ctx); b = best["totals"]
        comf = ro.solve(ctx, SCENARIOS["Confort passagers"])["totals"]
        sw = ro.sweep(r.aircraft, ctx.origin, ctx.dest, {"cost_eur": 1}, season=season)
        bs = sw.loc[sw.cost_eur.idxmin()]
        rows.append(dict(
            itineraire=rid, avion=r.aircraft, od=f"{ctx.origin}-{ctx.dest}", saison=season,
            orthodromie_violations=n_violations(check_route(kg, ro, ctx, gc)),
            km_ref=round(ref["dist_km"]), km_opt=round(b["dist_km"]), bloc_ref_min=round(ref["block_min"]),
            bloc_opt_min=round(b["block_min"]), carb_ref_kg=round(ref["fuel_kg"]), carb_opt_kg=round(b["fuel_kg"]),
            gain_carb_pct=round(100 * (b["fuel_kg"] / ref["fuel_kg"] - 1), 1), gain_co2_kg=round(b["co2_kg"] - ref["co2_kg"]),
            gain_cout_eur=round(b["cost_eur"] - ref["cost_eur"]), inconfort_opt=round(b["turbulence_min"]),
            inconfort_route_confort=round(comf["turbulence_min"]), surcout_confort_kg=round(comf["fuel_kg"] - b["fuel_kg"]),
            meilleur_FL_mach=f"FL{bs.fl} M{bs.mach:.2f}", carb_meilleur_FL_mach_kg=round(bs.fuel_kg),
            violations_route_opt=n_violations(out["check"]), temps_calcul_s=round(time.time() - t0, 1)))
        # A. ablation : même solveur, sans les contraintes issues du graphe
        free = ro.build_context(r.aircraft, fl, ctx.origin, ctx.dest, disabled=ALL_RULES, avoid_cb=False, season=season)
        rf = ro.solve(free, SCENARIOS["Coût minimal"])
        chk = check_route(kg, ro, ctx, rf)
        abl.append(dict(experience="A. Routage", cas=rid, saison=season,
                        sans_graphe_cout_eur=round(rf["totals"]["cost_eur"]), avec_graphe_cout_eur=round(b["cost_eur"]),
                        sans_graphe_violations=n_violations(chk), avec_graphe_violations=n_violations(out["check"]),
                        detail=", ".join(chk[chk.statut == "non_conforme"].contrainte)))
        print(f"{rid:20s} {rows[-1]['gain_carb_pct']:+.1f} % carburant | sans graphe : {abl[-1]['sans_graphe_violations']} violation(s)")
    return pd.DataFrame(rows), abl


def rotation(kg, ro, season):
    rid = "ROT_ORY_A320"
    base = optimize_rotation(kg, ro, rid, season=season, save=False)
    cache = (base["opts"], base["routes"])
    out, abl = [], []
    for leg, dly in [("L1", 0), ("L1", 30), ("L1", 60), ("L1", 90), ("L5", 15), ("L5", 25), ("L5", 35), ("L5", 45),
                     ("L6", 10), ("L6", 14), ("L6", 30), ("L1", 200)]:
        d = {f"{rid}_{leg}": dly}
        for lab, fm in [("Optimisé", None), ("Mach fixe 0.78", 0.78)]:
            r = optimize_rotation(kg, ro, rid, delays=d, fixed_mach=fm, season=season, save=False, opts_routes=cache)
            k = r["kpi"]
            out.append(dict(perturbation=f"{leg} +{dly} min", politique=lab, cout_eur=round(k["cout_total_eur"]),
                            carburant_kg=round(k["carburant_kg"]), retard_cumule_min=round(k["retard_cumule_min"]),
                            ponctualite_pct=round(k["ponctualite_pct"]), deroutements=k["deroutements"],
                            vols_ce261=k["vols_ce261"], machs=" / ".join(f"{m:.2f}" for m in r["plan"].mach)))
    # B. ablation : planification sans les couvre-feux du graphe (coût de retard modéré 40 €/min).
    # Retards choisis sous le seuil rattrapable (au-delà, le déroutement est inévitable avec ou sans graphe) ;
    # avec les phases de montée / descente explicites, ce seuil est d'environ 25 min sur L5 et 10 min sur L6.
    for leg, dly in [("L5", 15), ("L5", 25), ("L6", 5), ("L6", 10)]:
        d = {f"{rid}_{leg}": dly}
        blind = optimize_rotation(kg, ro, rid, delays=d, season=season, save=False, opts_routes=cache,
                                  ignore_curfews=True, delay_cost=40)
        cf = base["curfews"]
        late = [p for p in blind["plan"].itertuples() if p.destination in cf and p.arr_min > to_min(cf[p.destination][0])]
        smart = optimize_rotation(kg, ro, rid, delays=d, season=season, save=False, opts_routes=cache, delay_cost=40)
        abl.append(dict(experience="B. Rotation (retard 40 €/min)", cas=f"{leg} +{dly} min", saison=season,
                        sans_graphe_cout_eur=round(blind["kpi"]["cout_total_eur"] + C.DIVERSION_COST_EUR * len(late)),
                        avec_graphe_cout_eur=round(smart["kpi"]["cout_total_eur"]),
                        sans_graphe_violations=len(late), avec_graphe_violations=smart["kpi"]["deroutements"],
                        detail="arrivée après le couvre-feu -> déroutement" if late else ""))
    optimize_rotation(kg, ro, rid, delays={f"{rid}_L5": 25}, season=season, save=True, opts_routes=cache)
    return pd.DataFrame(out), abl


def circuit(kg, ro, season):
    rid = "CIRCUIT_MED"
    opt = optimize_circuit(kg, ro, rid, season=season, save=True)
    stops = opt["stops"]
    cat = [i for i in stops.sort_values("catalogue_seq").icao if i != stops[stops.role == "BASE"].icao.iloc[0]]
    ref = optimize_circuit(kg, ro, rid, season=season, fixed_order=cat, save=False, matrix=opt["matrix"])
    blind = optimize_circuit(kg, ro, rid, season=season, ignore_rules=True, save=False, matrix=opt["matrix"])
    # violations du planning « aveugle » : départs hors plage, arrivées pendant un couvre-feu
    win = [to_min(x) for x in opt["dep_window"]]
    nv = 0
    for p in blind["plan"].itertuples():
        hd = to_min(p.depart_local.split()[1]); ha = to_min(p.arrivee_local.split()[1])
        nv += not (win[0] <= hd <= win[1])
        if p.destination in opt["curfews"]:
            lo, hi = [to_min(x) for x in opt["curfews"][p.destination]]
            nv += ha >= lo or ha < hi
    rows = []
    for lab, r in [("Ordre optimisé (CP-SAT)", opt), ("Ordre du catalogue", ref)]:
        k = r["kpi"]
        rows.append(dict(circuit=rid, saison=season, scenario=lab, ordre=k["ordre"], carburant_kg=round(k["carburant_kg"]),
                         co2_kg=round(k["co2_kg"]), cout_vols_eur=round(k["cout_vols_eur"]), inconfort=round(k["inconfort"]),
                         distance_km=round(k["distance_km"]), duree_totale_h=round(k["duree_totale_h"], 1)))
    abl = [dict(experience="C. Circuit", cas="planning sans règles du graphe", saison=season,
                sans_graphe_cout_eur=round(blind["kpi"]["cout_vols_eur"]), avec_graphe_cout_eur=round(opt["kpi"]["cout_vols_eur"]),
                sans_graphe_violations=nv, avec_graphe_violations=0,
                detail="départs hors plage 08:00-20:00 / arrivées pendant un couvre-feu" if nv else "")]
    print("Circuit :", opt["kpi"]["ordre"], f"{opt['kpi']['carburant_kg']:.0f} kg vs catalogue {ref['kpi']['carburant_kg']:.0f} kg")
    return pd.DataFrame(rows), opt["plan"], abl


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--season", default="hiver", choices=list(C.SEASONS))
    season = ap.parse_args().season
    C.RESULTS.mkdir(exist_ok=True)
    kg = connect(); ro = RouteOptimizer(kg)
    f, a1 = flights(kg, ro, season)
    r, a2 = rotation(kg, ro, season)
    c, plan, a3 = circuit(kg, ro, season)
    sfx = "" if season == "hiver" else "_ete"
    f.to_csv(C.RESULTS / f"validation_routes{sfx}.csv", index=False)
    r.to_csv(C.RESULTS / f"validation_rotation{sfx}.csv", index=False)
    c.to_csv(C.RESULTS / f"validation_circuit{sfx}.csv", index=False)
    plan.to_csv(C.RESULTS / f"circuit_plan{sfx}.csv", index=False)
    pd.DataFrame(a1 + a2 + a3).to_csv(C.RESULTS / f"validation_couplage{sfx}.csv", index=False)
    kg.run(q("stats_legs")).drop(columns=[], errors="ignore").to_csv(C.RESULTS / f"legs_optimises{sfx}.csv", index=False)
    print(pd.DataFrame(a1 + a2 + a3)[["experience", "cas", "sans_graphe_violations", "avec_graphe_violations",
                                      "sans_graphe_cout_eur", "avec_graphe_cout_eur"]].to_string())


if __name__ == "__main__":
    main()
