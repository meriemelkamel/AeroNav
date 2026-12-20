"""Figures de validation (results/*.png), sans fond de carte (aucune dépendance réseau)."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from shapely import wkt
from src import config as C
from src.kg import connect
from src.queries import q
from src.routing import RouteOptimizer, SCENARIOS
from src.pipeline import optimize_rotation, optimize_circuit

kg = connect(); ro = RouteOptimizer(kg)
asp = kg.run(q("airspaces"))
aps = kg.run("MATCH (p:Airport) RETURN p.lat AS lat, p.lon AS lon")


def background(ax, fl, extent, season="hiver"):
    w = ro.winds(fl, season).sort_values(["lat", "lon"])
    lats, lons = np.sort(w.lat.unique()), np.sort(w.lon.unique())
    S = np.hypot(w.u, w.v).values.reshape(len(lats), len(lons))
    cf = ax.contourf(lons, lats, S, levels=np.arange(0, 181, 20), cmap="Blues", alpha=0.55)
    sub = w[(w.lat % 3 == 0) & (w.lon % 4 == 0)]
    ax.quiver(sub.lon, sub.lat, sub.u, sub.v, scale=4000, width=0.0015, color="#1b3fa0", alpha=0.6)
    ax.scatter(aps.lon, aps.lat, s=2, c="#555555", alpha=0.5, zorder=2)
    for a in asp.itertuples():
        x, y = wkt.loads(a.wkt).exterior.xy
        col = "#1f77b4" if a.type == "ESPACE_A_EXIGENCES" else "#d62728"
        ax.fill(x, y, color=col, alpha=0.08 if col == "#1f77b4" else 0.22, lw=0); ax.plot(x, y, color=col, lw=0.8)
    for z in kg.run(q("weather_zones"), {"season": season}).itertuples():
        x, y = wkt.loads(z.wkt).exterior.xy
        col = {1: "#f2c94c", 2: "#f2994a", 3: "#9b1c1c"}[int(z.severity)]
        ax.fill(x, y, color=col, alpha=0.5, lw=1, ls="--", ec=col)
    ax.set_xlim(extent[0], extent[1]); ax.set_ylim(extent[2], extent[3]); ax.set_aspect(1.3)
    ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude")
    return cf


def route_map(ac, o, d, fl, scen, extent, fname, title, season="hiver"):
    ctx = ro.build_context(ac, fl, o, d, season=season)
    fig, ax = plt.subplots(figsize=(11, 6.5))
    cf = background(ax, fl, extent, season)
    gc = ro.great_circle(ctx)
    la, lo = zip(*gc["coords"])
    ax.plot(lo, la, "k--", lw=1.5, label=f"Orthodromie ({gc['totals']['fuel_kg']/1000:.1f} t{', non conforme' if gc['violations'] else ''})")
    cols = ["#444444", "#d62728", "#2ca02c", "#9467bd"]
    for i, n in enumerate(scen):
        r = ro.solve(ctx, SCENARIOS[n]); t = r["totals"]; la, lo = zip(*r["coords"])
        ax.plot(lo, la, color=cols[i % 4], lw=2.5, label=f"{n} : {t['fuel_kg']/1000:.1f} t, {t['block_min']:.0f} min, inconfort {t['turbulence_min']:.0f}")
    for icao, node in ((o, f"DEP_{o}"), (d, f"ARR_{d}")):
        la, lo = ctx.coords[node]; ax.plot(lo, la, "k^", ms=9)
        ax.annotate(icao, (lo, la), xytext=(4, 4), textcoords="offset points", weight="bold")
    plt.colorbar(cf, ax=ax, shrink=0.7, label=f"Vent FL{fl} (kt) — {season}")
    ax.legend(loc="lower left", fontsize=8, framealpha=0.9); ax.set_title(title)
    fig.tight_layout(); fig.savefig(C.RESULTS / fname, dpi=130); plt.close(fig)


route_map("A359", "LFPG", "KJFK", 350, ["Distance minimale (référence)", "Coût minimal"], (-80, 8, 34, 62),
          "carte_LFPG_KJFK_hiver.png", "A350-900 Paris-CDG → New York-JFK, FL350, hiver : routage météo-optimal")
route_map("A359", "LFPG", "KJFK", 350, ["Distance minimale (référence)", "Coût minimal"], (-80, 8, 34, 62),
          "carte_LFPG_KJFK_ete.png", "A350-900 Paris-CDG → New York-JFK, FL350, été : courant-jet faible", season="ete")
route_map("A359", "KJFK", "LFPG", 350, ["Coût minimal", "Confort passagers"], (-80, 8, 34, 62),
          "carte_KJFK_LFPG.png", "A350-900 New York-JFK → Paris-CDG, FL350 : arbitrage coût / confort")
route_map("A359", "LFPG", "OMDB", 370, ["Distance minimale (référence)", "Confort passagers"], (-2, 60, 20, 52),
          "carte_LFPG_OMDB.png", "A350-900 Paris-CDG → Dubaï : contournement des zones de conflit")

# Carte du circuit (ordre optimisé vs catalogue)
res = optimize_circuit(kg, ro, "CIRCUIT_MED", save=False)
stops = res["stops"]; M = res["matrix"]
cat = [i for i in stops.sort_values("catalogue_seq").icao if i != "LFPO"]
fig, axs = plt.subplots(1, 2, figsize=(14, 5.6))
for ax, (lab, order) in zip(axs, [("Ordre optimisé (CP-SAT)", res["order"]), ("Ordre du catalogue", ["LFPO"] + cat + ["LFPO"])]):
    background(ax, 350, (-14, 36, 26, 52))
    tot = 0
    for k, (a, b) in enumerate(zip(order, order[1:])):
        r = M[(a, b)]; la, lo = zip(*r["coords"]); tot += r["totals"]["fuel_kg"]
        ax.plot(lo, la, lw=2.2, color=plt.cm.viridis(k / 7)); mid = len(la) // 2
        ax.annotate(str(k + 1), (lo[mid], la[mid]), fontsize=9, weight="bold", color="white",
                    bbox=dict(boxstyle="circle,pad=0.2", fc=plt.cm.viridis(k / 7), ec="none"))
    for s in stops.itertuples():
        ax.plot(s.lon, s.lat, "k^", ms=8); ax.annotate(s.icao, (s.lon, s.lat), xytext=(4, 4), textcoords="offset points", weight="bold")
    ax.set_title(f"{lab} : {tot / 1000:.1f} t de carburant")
fig.suptitle("Croisière aérienne Méditerranée (A320, 8 jours) : ordonnancement des escales")
fig.tight_layout(); fig.savefig(C.RESULTS / "carte_circuit.png", dpi=130); plt.close(fig)

# Balayage FL x Mach
sw = ro.sweep("A359", "LFPG", "KJFK", {"cost_eur": 1})
fig, ax = plt.subplots(figsize=(7.5, 5))
for fl, g in sw.groupby("fl"):
    ax.plot(g.block_min, g.fuel_kg / 1000, "o-", label=f"FL{fl}")
    for r in g.itertuples():
        ax.annotate(f"M{r.mach:.2f}", (r.block_min, r.fuel_kg / 1000), fontsize=7, xytext=(3, 3), textcoords="offset points")
nd = sw[sw.non_domine].sort_values("block_min")
ax.plot(nd.block_min, nd.fuel_kg / 1000, "r--", lw=1, label="Front de Pareto")
ax.set_xlabel("Temps bloc (min)"); ax.set_ylabel("Carburant (t)"); ax.legend(); ax.grid(alpha=0.3)
ax.set_title("A350 CDG→JFK (hiver) : arbitrage durée / carburant (FL × Mach)")
fig.tight_layout(); fig.savefig(C.RESULTS / "pareto_FL_mach_LFPG_KJFK.png", dpi=130); plt.close(fig)

# Sensibilité de la rotation
base = optimize_rotation(kg, ro, "ROT_ORY_A320", save=False); cache = (base["opts"], base["routes"])
rows = []
for leg in ["L1", "L5"]:
    for dly in range(0, 181, 5):
        for lab, fm in [("Optimisé (OR-Tools)", None), ("Mach fixe 0,78", 0.78)]:
            k = optimize_rotation(kg, ro, "ROT_ORY_A320", delays={f"ROT_ORY_A320_{leg}": dly}, fixed_mach=fm,
                                  save=False, opts_routes=cache)["kpi"]
            rows.append(dict(vol=leg, retard=dly, politique=lab, cout=k["cout_total_eur"]))
sens = pd.DataFrame(rows)
rot = base["rot"].set_index("id")
fig, axs = plt.subplots(1, 2, figsize=(11, 4.2), sharey=True)
for ax, (leg, g) in zip(axs, sens.groupby("vol")):
    for lab, h in g.groupby("politique"):
        ax.plot(h.retard, h.cout / 1000, "o-", ms=3, label=lab)
    r = rot.loc[f"ROT_ORY_A320_{leg}"]
    ax.set_title(f"Retard au départ du tronçon {leg} ({r.origin}→{r.dest})"); ax.set_xlabel("Retard (min)"); ax.grid(alpha=0.3)
axs[0].set_ylabel("Coût total de la rotation (k€)"); axs[0].legend()
fig.tight_layout(); fig.savefig(C.RESULTS / "sensibilite_rotation.png", dpi=130); plt.close(fig)
sens.to_csv(C.RESULTS / "sensibilite_rotation.csv", index=False)
print("figures OK")
