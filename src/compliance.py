"""Modèle 4 — Vérification de conformité réglementaire, pilotée par les nœuds Constraint du graphe,
alertes météo / réglementaires, et réinjection des résultats d'optimisation dans Neo4j
(Leg : indicateurs, PASSES_THROUGH, CROSSES, SUBJECT_TO ; Route : indicateurs agrégés)."""
from datetime import datetime
import pandas as pd
from . import config as C
from .queries import q

OK, KO, INFO, OFF = "conforme", "non_conforme", "autre_modele", "desactivee"
WATCH, COST, NA = "a_surveiller", "cout", "non_applicable"
STATUS_LABELS = {OK: "Conforme", KO: "Non conforme", INFO: "Traité par un autre modèle", OFF: "Règle désactivée",
                 WATCH: "À surveiller", COST: "Coût appliqué", NA: "Non applicable"}


def check_route(kg, ro, ctx, route, disabled=(), times=None):
    """Évalue chaque contrainte applicable (Aircraft -SUBJECT_TO-> Regulation -IMPOSES-> Constraint,
    contraintes des aéroports et des zones météo) sur une route calculée.
    times : (heure locale départ, heure locale arrivée) 'HH:MM' si connues."""
    ac, t = ctx.ac, route["totals"]
    o, d = ctx.origin, ctx.dest
    cons = kg.run(q("aircraft_constraints"), {"ac": ac["code"]})
    for icao in (o, d):
        extra = kg.run(q("airport_constraints"), {"icao": icao})
        extra = extra[extra.type == "COUVRE_FEU"]
        for r in extra.itertuples():
            cons = pd.concat([cons, pd.DataFrame([dict(regle=r.regle, id=f"{r.regle_id}@{icao}", contrainte=r.contrainte,
                                                       type="COUVRE_FEU", valeur=r.valeur, dure=True, sujet=icao)])])
    cons = pd.concat([cons, pd.DataFrame([dict(regle="Météo", id="C_WX_CB", contrainte="Évitement des orages (cumulonimbus)",
                                               type="METEO_SECURITE", valeur="", dure=True),
                                          dict(regle="Météo", id="C_WX_TURB", contrainte="Exposition à la turbulence",
                                               type="METEO_CONFORT", valeur="", dure=False)])], ignore_index=True)
    regs = kg.run(q("regulations")).set_index("name")
    compat = set(kg.run(q("compatible_airports"), {"ac": ac["code"]}).icao)
    viol = {}
    for n in route["path"]:
        for r in ctx.forbidden.get(n, []):
            viol.setdefault(r, []).append(n)
    for r in route.get("violations", []):
        viol.setdefault(r, [])
    crossed = set(route.get("airspaces", [])); wx = set(route.get("weather_zones", []))
    rows = []
    for c in cons.drop_duplicates("id").itertuples():
        reg_id = regs.loc[c.regle, "id"] if c.regle in regs.index else ""
        status, detail = INFO, ""
        if reg_id in disabled:
            status, detail = OFF, "désactivée dans le scénario"
        elif c.type == "ESPACE_INTERDIT":
            hit = [z for z in str(c.valeur).split(";") if z in crossed] or ([1] if reg_id in viol else [])
            status = KO if hit else OK
            detail = f"zone(s) {c.valeur} traversée(s)" if hit else f"{c.valeur} évité(s)"
        elif c.id == "C_NAT_HLA":
            inside = "AS_NAT_HLA" in crossed and 285 <= ctx.fl <= 420
            status = KO if (inside and not ac["nat_hla"]) or "REG_NAT_HLA" in viol else OK
            detail = ("trajectoire en NAT HLA" if inside else "hors NAT HLA") + (", avion approuvé" if ac["nat_hla"] else ", avion non approuvé")
        elif c.id == "C_RVSM":
            status = OK if (ac["rvsm"] or not 290 <= ctx.fl <= 410) else KO; detail = f"FL{ctx.fl}"
        elif c.id == "C_ETOPS":
            status = KO if "REG_ETOPS" in viol else OK
            detail = f"{ac['etops_min']:.0f} min à {ac['oei_speed_kt']:.0f} kt" + (" — points trop éloignés d'un dégagement" if status == KO else "")
        elif c.id == "C_RUNWAY":
            bad = [x for x in (o, d) if x not in compat]
            status = KO if bad else OK; detail = f"piste requise {ac['runway_req_m']:.0f} m" + (f" — incompatibles : {bad}" if bad else "")
        elif c.id == "C_MTOW":
            status = OK if t["tow_kg"] <= ac["mtow_kg"] else KO; detail = f"{t['tow_kg']:,.0f} kg / {ac['mtow_kg']:,.0f} kg"
        elif c.id == "C_FUEL_CAP":
            f = t["fuel_kg"] + t["reserve_kg"]
            status = OK if f <= ac["max_fuel_kg"] else KO; detail = f"{f:,.0f} kg / {ac['max_fuel_kg']:,.0f} kg"
        elif c.id == "C_RANGE":
            status = OK if t["dist_km"] <= ac["range_km"] else KO; detail = f"{t['dist_km']:,.0f} km / {ac['range_km']:,.0f} km"
        elif c.id == "C_CEILING":
            status = OK if ctx.fl * 100 <= ac["ceiling_ft"] else KO; detail = f"FL{ctx.fl} / {ac['ceiling_ft']:,.0f} ft"
        elif c.id == "C_RESERVE":
            status = OK; detail = f"réserve embarquée {t['reserve_kg']:,.0f} kg"
        elif c.type == "COUVRE_FEU":
            if times:
                lo, hi = str(c.valeur).split("-")
                tm = times[1] if getattr(c, "sujet", d) == d else times[0]
                bad = tm >= lo or tm < hi
                status = KO if bad else OK; detail = f"{c.sujet} {tm} (plage interdite {c.valeur})"
            else:
                detail = f"{getattr(c, 'sujet', '')} plage {c.valeur} — vérifiée par les modèles d'ordonnancement"
        elif c.type == "METEO_SECURITE":
            cb = [z for z in wx if "CB" in z] or (["CB"] if "METEO_CB" in viol else [])
            status = KO if cb else OK; detail = ", ".join(cb) if cb else "aucune cellule orageuse traversée"
        elif c.type == "METEO_CONFORT":
            status = OK if t["turbulence_min"] == 0 else WATCH; detail = f"{t['turbulence_min']:.0f} min × sévérité"
        elif c.type == "COUT_ENVIRONNEMENT":
            intra = ctx.co2_price == C.CO2_PRICE_EUR_PER_T
            applies = intra if c.id == "C_ETS_COST" else not intra
            status = COST if applies else NA
            detail = f"CO₂ {t['co2_kg'] / 1000:,.1f} t × {ctx.co2_price:.0f} €/t" if applies else ("vol hors EEE" if c.id == "C_ETS_COST" else "vol intra-EEE")
        elif c.type in ("CRENEAU", "TEMPS_ESCALE", "COUT_PASSAGERS"):
            detail = "modèle 2 (rotation)"
        elif c.type in ("FENETRE_HORAIRE", "SEJOUR"):
            detail = "modèle 3 (circuit)"
        rows.append(dict(contrainte=c.contrainte, id=c.id, type=c.type, dure=bool(c.dure), statut=status, detail=detail))
    return pd.DataFrame(rows)


def n_violations(check_df):
    return int((check_df.statut == KO).sum())


def alerts(kg, ctx, route):
    """Alertes météo et réglementaires sur la route."""
    out = []
    wz = kg.run(q("weather_zones"), {"season": ctx.season}).set_index("id")
    for z in route["weather_zones"]:
        if z not in wz.index:
            continue
        s = int(wz.loc[z, "severity"])
        out.append(dict(niveau=s, type="Météo", element=z,
                        message=f"{wz.loc[z, 'description']} (FL{wz.loc[z, 'fl_min']}-{wz.loc[z, 'fl_max']}, "
                                f"valide {wz.loc[z, 'valid_from'][-5:]}–{wz.loc[z, 'valid_to'][-5:]})"))
    asp = kg.run(q("airspaces")).set_index("id")
    for a in sorted(set(route.get("airspaces", []))):
        out.append(dict(niveau=0, type="Espace aérien", element=a,
                        message=f"Traverse {asp.loc[a, 'name']} — règles : {', '.join(asp.loc[a, 'regulations'])}"))
    if route["totals"]["avg_wind_kt"] < -60:
        out.append(dict(niveau=1, type="Météo", element="Vent",
                        message=f"Vent de face moyen fort ({route['totals']['avg_wind_kt']:.0f} kt)"))
    for r in route.get("violations", []):
        out.append(dict(niveau=3, type="Réglementation", element=r, message="Violation sur la route de référence"))
    return pd.DataFrame(out, columns=["niveau", "type", "element", "message"])


# ------------------------------------------------------- écriture Neo4j ---
def _now():
    return datetime.now().isoformat(timespec="seconds")


def ensure_route(kg, rid, rtype, name, aircraft, pax, legs):
    """Crée / met à jour un itinéraire et ses tronçons. legs = [(leg_id, seq, origin, dest, number)]."""
    kg.run("MERGE (r:Route {id: $id}) SET r.type = $t, r.name = $n, r.aircraft = $ac, r.pax = $pax",
           dict(id=rid, t=rtype, n=name, ac=aircraft, pax=int(pax)))
    kg.run("MATCH (r:Route {id: $id})-[x:OPERATED_BY]->() DELETE x", dict(id=rid))
    kg.run("MATCH (r:Route {id: $id}), (a:Aircraft {code: $ac}) MERGE (r)-[:OPERATED_BY]->(a)", dict(id=rid, ac=aircraft))
    for x in ["DEPARTS_FROM", "ARRIVES_AT"]:
        kg.run(f"MATCH (r:Route {{id: $id}})-[e:{x}]->() DELETE e", dict(id=rid))
    kg.run("MATCH (r:Route {id: $id}), (o:Airport {icao: $o}), (d:Airport {icao: $d}) "
           "MERGE (r)-[:DEPARTS_FROM]->(o) MERGE (r)-[:ARRIVES_AT]->(d)", dict(id=rid, o=legs[0][2], d=legs[-1][3]))
    old = kg.run("MATCH (r:Route {id: $id})-[:HAS_LEG]->(l:Leg) RETURN l.id AS id", dict(id=rid)).id.tolist()
    keep = {l[0] for l in legs}
    for lid in old:
        if lid not in keep:
            kg.run("MATCH (l:Leg {id: $id}) DETACH DELETE l", dict(id=lid))
    for lid, seq, o, d, num in legs:
        kg.run("MERGE (l:Leg {id: $id}) SET l.route = $rid, l.seq = $seq, l.origin = $o, l.dest = $d, l.number = $num",
               dict(id=lid, rid=rid, seq=int(seq), o=o, d=d, num=num))
        for x in ["DEPARTS_FROM", "ARRIVES_AT", "NEXT_LEG"]:
            kg.run(f"MATCH (l:Leg {{id: $id}})-[e:{x}]->() DELETE e", dict(id=lid))
        kg.run("MATCH (r:Route {id: $rid}), (l:Leg {id: $id}) MERGE (r)-[h:HAS_LEG]->(l) SET h.seq = $seq",
               dict(rid=rid, id=lid, seq=int(seq)))
        kg.run("MATCH (l:Leg {id: $id}), (o:Airport {icao: $o}), (d:Airport {icao: $d}) "
               "MERGE (l)-[:DEPARTS_FROM]->(o) MERGE (l)-[:ARRIVES_AT]->(d)", dict(id=lid, o=o, d=d))
    for a, b in zip(legs, legs[1:]):
        kg.run("MATCH (a:Leg {id: $a}), (b:Leg {id: $b}) MERGE (a)-[:NEXT_LEG]->(b)", dict(a=a[0], b=b[0]))


def save_leg_result(kg, leg_id, ctx, route, scenario, compliant, dep=None, arr=None):
    """Écrit les résultats du modèle 1 sur un tronçon : indicateurs, trajectoire, zones traversées, règles."""
    t = route["totals"]
    kg.run("""MATCH (l:Leg {id: $id})
              SET l.status = 'OPTIMISE', l.scenario = $sc, l.season = $season, l.fl = $fl, l.mach = $mach,
                  l.dist_km = $dist, l.block_min = $block, l.fuel_kg = $fuel, l.co2_kg = $co2, l.cost_eur = $cost,
                  l.turbulence_min = $turb, l.risk_min = $risk, l.compliant = $ok, l.wkt = $wkt, l.updated_at = $ts""",
           dict(id=leg_id, sc=scenario, season=ctx.season, fl=int(ctx.fl), mach=float(t["mach"]), dist=t["dist_km"],
                block=t["block_min"], fuel=t["fuel_kg"], co2=t["co2_kg"], cost=t["cost_eur"], turb=t["turbulence_min"],
                risk=t["risk_min"], ok=bool(compliant), wkt=route["wkt"], ts=_now()))
    if dep or arr:
        kg.run("MATCH (l:Leg {id: $id}) SET l.opt_dep = $dep, l.opt_arr = $arr", dict(id=leg_id, dep=dep, arr=arr))
    for x in ["PASSES_THROUGH", "CROSSES", "SUBJECT_TO"]:
        kg.run(f"MATCH (l:Leg {{id: $id}})-[e:{x}]->() DELETE e", dict(id=leg_id))
    wps = [dict(w=n, seq=i) for i, n in enumerate(route["path"]) if not n.startswith(("DEP_", "ARR_"))]
    if wps:
        kg.run("""UNWIND $wps AS x MATCH (l:Leg {id: $id}), (w:Waypoint {id: x.w})
                  MERGE (l)-[:PASSES_THROUGH {seq: x.seq}]->(w)""", dict(id=leg_id, wps=wps))
    if route.get("airspaces"):
        kg.run("UNWIND $z AS z MATCH (l:Leg {id: $id}), (s:Airspace {id: z}) MERGE (l)-[:CROSSES]->(s)",
               dict(id=leg_id, z=sorted(set(route["airspaces"]))))
    if route.get("weather_zones"):
        kg.run("UNWIND $z AS z MATCH (l:Leg {id: $id}), (s:WeatherZone {id: z}) MERGE (l)-[:CROSSES]->(s)",
               dict(id=leg_id, z=list(route["weather_zones"])))
    # règles applicables au tronçon : espaces traversés + aéroports de départ / d'arrivée
    kg.run("""MATCH (l:Leg {id: $id})-[:CROSSES]->(s:Airspace)<-[:APPLIES_TO]-(g:Regulation)
              MERGE (l)-[:SUBJECT_TO]->(g)""", dict(id=leg_id))
    kg.run("""MATCH (l:Leg {id: $id})-[:DEPARTS_FROM|ARRIVES_AT]->(p:Airport)<-[:APPLIES_TO]-(g:Regulation)
              MERGE (l)-[:SUBJECT_TO]->(g)""", dict(id=leg_id))


def update_route_kpis(kg, rid, objective=""):
    """Agrège les indicateurs des tronçons sur l'itinéraire et lie l'itinéraire à ses règles."""
    df = kg.run("""MATCH (r:Route {id: $id})-[:HAS_LEG]->(l:Leg) RETURN l.dist_km AS d, l.block_min AS b, l.fuel_kg AS f,
                   l.co2_kg AS c, l.cost_eur AS e, l.turbulence_min AS t, l.compliant AS ok, l.season AS s""", dict(id=rid))
    if not len(df) or df.f.isna().all():
        return
    nv = int((df.ok == False).sum())  # noqa: E712
    kg.run("""MATCH (r:Route {id: $id}) SET r.status = 'OPTIMISE', r.objective = $obj, r.season = $s, r.dist_km = $d,
              r.block_min = $b, r.fuel_kg = $f, r.co2_kg = $c, r.cost_eur = $e, r.turbulence_min = $t,
              r.compliant = $ok, r.n_violations = $nv, r.updated_at = $ts""",
           dict(id=rid, obj=objective, s=str(df.s.dropna().iloc[0]) if df.s.notna().any() else "",
                d=float(df.d.sum()), b=float(df.b.sum()), f=float(df.f.sum()), c=float(df.c.sum()), e=float(df.e.sum()),
                t=float(df.t.sum()), ok=nv == 0, nv=nv, ts=_now()))
    kg.run("MATCH (r:Route {id: $id})-[e:SUBJECT_TO]->() WHERE e.source IS NULL DELETE e", dict(id=rid))
    kg.run("""MATCH (r:Route {id: $id})-[:HAS_LEG]->(:Leg)-[:SUBJECT_TO]->(g:Regulation) MERGE (r)-[:SUBJECT_TO]->(g)""", dict(id=rid))
    kg.run("""MATCH (r:Route {id: $id})-[:OPERATED_BY]->(:Aircraft)-[:SUBJECT_TO]->(g:Regulation) MERGE (r)-[:SUBJECT_TO]->(g)""", dict(id=rid))


def save_free_route(kg, ctx, route, scenario, compliant):
    """Enregistre une route calculée pour un couple origine-destination libre (Route + 1 Leg)."""
    rid = f"VOL_{ctx.ac['code']}_{ctx.origin}_{ctx.dest}"
    lid = f"{rid}_L1"
    ensure_route(kg, rid, "VOL", f"{ctx.origin} → {ctx.dest} ({ctx.ac['code']})", ctx.ac["code"],
                 ctx.ac["pax_typical"], [(lid, 1, ctx.origin, ctx.dest, "")])
    save_leg_result(kg, lid, ctx, route, scenario, compliant)
    update_route_kpis(kg, rid, scenario)
    return rid
