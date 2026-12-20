"""Modèle 1 — Routage météo-optimal (plus court chemin multi-objectif sous contraintes).

Formulation
-----------
Graphe orienté G = (V, A) extrait de Neo4j : V = waypoints (grille 1°) + nœuds de départ (DEP_x)
et d'arrivée (ARR_x) des aéroports, A = segments AIRWAY (voisinage à 16) dans les deux sens.
Les vents et zones météo dépendent du scénario saisonnier (hiver / été).

Variables de décision : chemin (suite d'arcs), niveau de vol FL ∈ {330, 350, 370, 390} et
Mach M ∈ options du type d'avion. Pour chaque arc a = (i, j), à FL et M donnés :
    TAS = M · a_son(FL)                       GS_a = f(TAS, cap_a, vent_i,j)
    t_a = d_a / GS_a                          m_a = FF(masse, M, FL) · t_a      (carburant)
    co2_a = 3,16 · m_a                        c_a = p_fuel·m_a + p_CO2·co2_a + p_temps·t_a
    turb_a = sévérité · t_a (si zone de turbulence)   risk_a = t_a (si zone orageuse CB)

Contraintes dures (issues du raisonnement Cypher sur le graphe de connaissances) :
    - waypoints et segments dans un espace aérien fermé / interdit à l'avion (Regulation -APPLIES_TO-> Airspace),
    - NAT HLA si l'avion n'est pas approuvé,
    - ETOPS : distance au dégagement adéquat le plus proche <= t_ETOPS · V_monomoteur,
    - (option) évitement des cellules orageuses (CB).

Objectif (somme pondérée normalisée par la route de distance minimale) :
    min  Σ_a  Σ_k  w_k · f_k(a) / F_k^ref
Résolution : Dijkstra (NetworkX) — poids positifs — pour chaque couple (FL, M) ;
puis lissage « any-angle » : les waypoints successifs sont reliés par des segments orthodromiques
directs lorsque le raccourci est légal (intersection exacte avec les polygones interdits / orageux,
rayon ETOPS vérifié tous les 25 km) et ne coûte pas plus cher selon les mêmes poids (vent compris).
Chaque segment final est intégré tous les 25 km (vent, part du temps en zone de turbulence / orage) ;
la masse est intégrée par pas de 5 min ; la montée et la descente (profils OpenAP WRAP au-dessus de
3 000 ft) remplacent la croisière fictive sur ces portions ;
énumération des couples (FL, M), puis sélection selon les poids. Remarque : à FL et M
fixés, durée et carburant sont proportionnels (même chemin optimal) ; le conflit
temps / carburant apparaît via le choix de M et FL, le conflit coût / confort via le chemin.
Le front de Pareto est obtenu par sommes pondérées (points supportés) et par énumération.
"""
from dataclasses import dataclass, field
import numpy as np
import pandas as pd
import networkx as nx
from scipy.interpolate import RegularGridInterpolator
import shapely
from shapely import wkt as shp_wkt
from shapely.geometry import LineString

from . import config as C
from .geo import haversine_km, bearing_deg, ground_speed_kt, mach_to_tas_kt, great_circle_points, wp_id
from .performance import fuel_flow_kg_s, zero_fuel_mass, reserve_fuel, climb_descent
from .queries import q, waypoint_winds_query

SAMPLE_KM = 25      # pas d'intégration le long d'un segment (vent, turbulence, orages, ETOPS)
LOOKAHEAD = 40      # nombre maximal de waypoints sautés par un raccourci lors du lissage
SEG_KEYS = ["dist_km", "time_min", "fuel_kg", "co2_kg", "cost_eur", "turbulence_min", "risk_min"]

OBJECTIVES = ["cost_eur", "time_min", "co2_kg", "turbulence_min", "risk_min"]
OBJ_LABELS = {"cost_eur": "Coût (€)", "time_min": "Durée (min)", "co2_kg": "CO₂ (kg)",
              "turbulence_min": "Inconfort (min·sévérité)", "risk_min": "Exposition orages (min)", "dist_km": "Distance (km)"}

SCENARIOS = {
    "Distance minimale (référence)": {"dist_km": 1},
    "Coût minimal": {"cost_eur": 1},
    "Temps minimal": {"time_min": 1},
    "Émissions minimales": {"co2_kg": 1},
    "Confort passagers": {"cost_eur": 0.4, "turbulence_min": 0.6},
    "Compromis équilibré": {"cost_eur": 0.35, "time_min": 0.2, "co2_kg": 0.25, "turbulence_min": 0.2},
}


@dataclass
class Context:
    """Données d'un problème (avion, FL, origine, destination) extraites du graphe."""
    ac: dict
    fl: int
    machs: list
    origin: str
    dest: str
    G: nx.DiGraph
    season: str = "hiver"
    forbidden: dict = field(default_factory=dict)  # waypoint -> [règles]
    weather: pd.DataFrame = None
    coords: dict = field(default_factory=dict)
    mass_mid: float = 0.0
    co2_price: float = C.CO2_PRICE_EUR_PER_T
    prices: dict = field(default_factory=dict)
    refs: dict = field(default_factory=dict)
    geo: dict = field(default_factory=dict)        # géométries des contraintes (lissage, intégration)
    ff: list = field(default_factory=list)         # débit carburant (kg/s) à masse moyenne, par Mach
    tas: list = field(default_factory=list)        # vitesse propre (kt), par Mach
    seg_cache: dict = field(default_factory=dict)

    def mi(self, mach):
        return int(np.argmin(np.abs(np.array(self.machs) - mach)))

    def release(self):
        """Libère le graphe pondéré (~110 Mo) une fois les routes calculées ; le reste du contexte demeure."""
        if self.G is not None:
            self.G.clear()
        self.G, self.seg_cache = None, {}


class RouteOptimizer:
    def __init__(self, kg):
        self.kg = kg
        e = kg.run(q("network_edges"))
        self.edges = pd.concat([e, e.rename(columns={"src": "dst", "dst": "src"})], ignore_index=True)
        self._winds, self._ac, self._interp = {}, {}, {}
        self._wx_cache = {}

    # ------------------------------------------------------ extraction KG ---
    def aircraft(self, code):
        if code not in self._ac:
            a = self.kg.run(q("aircraft_card"), {"ac": code}).iloc[0].to_dict()
            a["machs"] = [float(x) for x in str(a["mach_options"]).split(";")]
            self._ac[code] = a
        return self._ac[code]

    def winds(self, fl, season="hiver"):
        key = (fl, season)
        if key not in self._winds:
            w = self.kg.run(waypoint_winds_query(fl, season)).set_index("id")
            self._winds[key] = w
            g = w.sort_values(["lat", "lon"])
            lats, lons = np.sort(g.lat.unique()), np.sort(g.lon.unique())
            U = g.u.values.reshape(len(lats), len(lons)); V = g.v.values.reshape(len(lats), len(lons))
            self._interp[key] = (RegularGridInterpolator((lats, lons), U, bounds_error=False, fill_value=None),
                                 RegularGridInterpolator((lats, lons), V, bounds_error=False, fill_value=None))
        return self._winds[key]

    def wind_at(self, fl, lat, lon, season="hiver"):
        self.winds(fl, season)
        iu, iv = self._interp[(fl, season)]
        pts = np.column_stack([np.atleast_1d(lat), np.atleast_1d(lon)])
        return iu(pts), iv(pts)

    def forbidden_waypoints(self, ac_code, fl, disabled=(), avoid_cb=True, season="hiver"):
        """Contraintes dures déduites du graphe : waypoint -> liste des règles violées."""
        dis = list(disabled) or ["-"]
        df = self.kg.run(q("forbidden_waypoints"), {"ac": ac_code, "fl": int(fl), "disabled": dis})
        forb = df.groupby("waypoint").regulation.apply(list).to_dict()
        et = self.etops(ac_code, disabled)
        if et is not None:  # ETOPS (bimoteurs)
            wp = self.winds(fl, season)
            alat, alon, lim_km = et
            d = haversine_km(wp.lat.values[:, None], wp.lon.values[:, None], alat[None, :], alon[None, :])
            for w in wp.index[d.min(axis=1) > lim_km]:
                forb.setdefault(w, []).append("REG_ETOPS")
        wx = self.kg.run(q("weather_exposure"), {"fl": int(fl), "season": season})
        if avoid_cb:
            for w in wx.waypoint[wx.type == "ORAGE_CB"]:
                forb.setdefault(w, []).append("METEO_CB")
        return forb, wx

    def etops(self, ac_code, disabled=()):
        """Dégagements ETOPS : (lat, lon, rayon autorisé en km) ou None si la règle ne s'applique pas."""
        alt = self.kg.run(q("etops_alternates"), {"ac": ac_code, "disabled": list(disabled) or ["-"]})
        if not len(alt) or alt.etops_min.iloc[0] <= 0:
            return None
        return alt.lat.values.astype(float), alt.lon.values.astype(float), \
            float(alt.etops_min.iloc[0] / 60 * alt.oei_speed_kt.iloc[0] * 1.852)

    def airspace_geoms(self):
        if not hasattr(self, "_as_geom"):
            df = self.kg.run(q("airspaces"))
            self._as_geom = {}
            for i, w in zip(df.id, df.wkt):
                if isinstance(w, str) and w:
                    g = shp_wkt.loads(w); shapely.prepare(g); self._as_geom[i] = g
        return self._as_geom

    def airport(self, icao):
        return self.kg.run(q("airport_info"), {"icao": icao}).iloc[0].to_dict()

    # ------------------------------------------------------ construction ---
    def build_context(self, ac_code, fl, origin, dest, disabled=(), avoid_cb=True, pax=None,
                      fuel_price=C.FUEL_PRICE_EUR_PER_KG, time_cost=C.TIME_COST_EUR_PER_MIN, machs=None,
                      season="hiver", airports=None, ref_dist_km=None):
        """Construit le graphe pondéré à partir des données extraites de Neo4j.
        airports : liste d'aéroports à connecter (par défaut origine et destination)."""
        ac = self.aircraft(ac_code)
        machs = machs or ac["machs"]
        wp = self.winds(fl, season)
        forb, wx = self.forbidden_waypoints(ac_code, fl, disabled, avoid_cb, season)
        airports = list(dict.fromkeys(airports or [origin, dest]))
        info = {a: self.airport(a) for a in airports}
        all_eea = all(info[a]["eea"] for a in airports)
        co2_price = C.CO2_PRICE_EUR_PER_T if all_eea else C.CORSIA_PRICE_EUR_PER_T

        # masse moyenne estimée à partir de la distance orthodromique
        m0 = ac["mach_cruise"]
        if ref_dist_km is None:
            o, d = info[origin], info[dest]
            ref_dist_km = haversine_km(o["lat"], o["lon"], d["lat"], d["lon"])
        zfw = zero_fuel_mass(ac, pax)
        burn = float(fuel_flow_kg_s(ac_code, zfw + 0.3 * ac["max_fuel_kg"], m0, fl)) * 3600
        trip = burn * ref_dist_km / (mach_to_tas_kt(m0, fl) * 1.852)
        mass_mid = zfw + reserve_fuel(trip, burn) + trip / 2

        coords = {i: (r.lat, r.lon) for i, r in zip(wp.index, wp[["lat", "lon"]].itertuples())}
        # contraintes au niveau des segments : un arc ne doit pas couper une zone interdite
        bad_as = set(self.kg.run(q("forbidden_airspaces"), {"ac": ac_code, "fl": int(fl),
                                                            "disabled": list(disabled) or ["-"]}).airspace)
        bad_wx = set(wx.zone[wx.type == "ORAGE_CB"]) if avoid_cb else set()
        split = lambda s: set(s.split(";")) if isinstance(s, str) and s else set()
        cut = self.edges.airspaces.map(lambda s: bool(bad_as & split(s))) | \
            self.edges.weather.map(lambda s: bool(bad_wx & split(s)))
        e = self.edges[~cut & ~self.edges.src.isin(forb) & ~self.edges.dst.isin(forb)][["src", "dst", "dist_km", "weather"]]
        # zones météo actives (saison + niveau de vol) : sévérité des segments qui les traversent
        zall = self.kg.run(q("weather_zones"), {"season": season})
        zall = zall[(zall.fl_min <= fl) & (zall.fl_max >= fl)]
        turb_z = dict(zip(zall.id[zall.type.str.startswith("TURBULENCE")], zall.severity[zall.type.str.startswith("TURBULENCE")]))
        cb_z = set(zall.id[zall.type == "ORAGE_CB"])
        seg_sev = e.weather.map(lambda s: max([turb_z.get(z, 0) for z in split(s)] or [0])).values
        seg_cb = e.weather.map(lambda s: float(bool(cb_z & split(s)))).values
        e = e[["src", "dst", "dist_km"]]
        acc = []
        for apt in airports:
            coords[f"DEP_{apt}"] = coords[f"ARR_{apt}"] = (info[apt]["lat"], info[apt]["lon"])
            for _, r in self.kg.run(q("airport_access"), {"icao": apt}).iterrows():
                if r.waypoint not in forb:
                    acc.append((f"DEP_{apt}", r.waypoint, r.dist_km))
                    acc.append((r.waypoint, f"ARR_{apt}", r.dist_km))
        n_acc = len(acc)
        e = pd.concat([e, pd.DataFrame(acc, columns=["src", "dst", "dist_km"])], ignore_index=True)
        seg_sev = np.concatenate([seg_sev, np.zeros(n_acc)]); seg_cb = np.concatenate([seg_cb, np.zeros(n_acc)])

        lat1 = np.array([coords[s][0] for s in e.src]); lon1 = np.array([coords[s][1] for s in e.src])
        lat2 = np.array([coords[t][0] for t in e.dst]); lon2 = np.array([coords[t][1] for t in e.dst])
        u1, v1 = self.wind_at(fl, lat1, lon1, season); u2, v2 = self.wind_at(fl, lat2, lon2, season)
        um, vm = self.wind_at(fl, (lat1 + lat2) / 2, (lon1 + lon2) / 2, season)
        course = bearing_deg(lat1, lon1, lat2, lon2)
        dist = e.dist_km.values
        turb_map = wx[wx.type.str.startswith("TURBULENCE")].groupby("waypoint").severity.max().to_dict()
        cb = set(wx.waypoint[wx.type == "ORAGE_CB"])
        sev = np.maximum((e.src.map(turb_map).fillna(0).values + e.dst.map(turb_map).fillna(0).values) / 2, seg_sev)
        isc = np.maximum((e.src.isin(cb).values.astype(float) + e.dst.isin(cb).values.astype(float)) / 2, seg_cb)

        K = len(machs)
        T = np.zeros((len(e), K)); F = np.zeros((len(e), K))
        for k, m in enumerate(machs):
            tas = mach_to_tas_kt(m, fl)
            # règle de Simpson sur 1/GS (vent aux deux extrémités et au milieu du segment)
            inv = (1 / ground_speed_kt(tas, course, u1, v1) + 4 / ground_speed_kt(tas, course, um, vm)
                   + 1 / ground_speed_kt(tas, course, u2, v2)) / 6
            T[:, k] = dist * inv / 1.852 * 60
            F[:, k] = float(fuel_flow_kg_s(ac_code, mass_mid, m, fl)) * T[:, k] * 60
        CO2 = C.CO2_PER_KG_FUEL * F
        COST = fuel_price * F + co2_price / 1000 * CO2 + time_cost * T
        TURB = sev[:, None] * T; RISK = isc[:, None] * T
        G = nx.DiGraph()
        G.add_edges_from((s, t, {"dist_km": dist[i], "time_min": T[i], "fuel_kg": F[i], "co2_kg": CO2[i],
                                 "cost_eur": COST[i], "turbulence_min": TURB[i], "risk_min": RISK[i]})
                         for i, (s, t) in enumerate(zip(e.src.values, e.dst.values)))
        ctx = Context(ac=ac, fl=fl, machs=list(machs), origin=origin, dest=dest, G=G, season=season, forbidden=forb,
                      weather=wx, coords=coords, mass_mid=mass_mid, co2_price=co2_price,
                      prices=dict(fuel=fuel_price, time=time_cost))
        ctx.ff = [float(fuel_flow_kg_s(ac_code, mass_mid, m, fl)) for m in machs]
        ctx.tas = [float(mach_to_tas_kt(m, fl)) for m in machs]
        ag = self.airspace_geoms()
        zg = {}
        for i, w in zip(zall.id, zall.wkt):
            if isinstance(w, str) and w:
                g = shp_wkt.loads(w); shapely.prepare(g); zg[i] = g
        season_wx = self.kg.run(q("weather_zones"), {"season": season})
        wx_all = []
        for i, w in zip(season_wx.id, season_wx.wkt):
            if isinstance(w, str) and w:
                g = shp_wkt.loads(w); shapely.prepare(g); wx_all.append((i, g))
        ctx.geo = dict(bad=[ag[a] for a in bad_as if a in ag] + [zg[z] for z in bad_wx if z in zg],
                       turb=[(zg[z], float(v)) for z, v in turb_z.items() if z in zg],
                       cb=[zg[z] for z in cb_z if z in zg],
                       etops=self.etops(ac_code, disabled), as_all=list(ag.items()), wx_all=wx_all)
        ctx.refs = self._refs(ctx, origin, dest) if origin and dest and origin != dest else {}
        return ctx

    def _refs(self, ctx, origin, dest):
        """Normalisation : route de distance minimale au Mach de croisière nominal."""
        try:
            path = nx.dijkstra_path(ctx.G, f"DEP_{origin}", f"ARR_{dest}", weight="dist_km")
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return {}
        ref = self.evaluate(ctx, path, ctx.ac["mach_cruise"], integrate=False)["totals"]
        refs = {k: max(ref[k], 1.0) for k in OBJECTIVES}
        refs["turbulence_min"] = max(ref["turbulence_min"], 0.05 * ref["time_min"])
        refs["risk_min"] = max(ref["risk_min"], 0.05 * ref["time_min"])
        refs["dist_km"] = ref["dist_km"]
        return refs

    def pair_matrix(self, ctx, airports, weights=None, mach=None):
        """Matrice asymétrique (vent) des meilleures routes entre tous les couples d'aéroports :
        un Dijkstra par aéroport de départ sur un même graphe -> entrées du modèle d'ordonnancement."""
        weights = weights or {"cost_eur": 1}
        mach = mach if mach is not None else ctx.ac["mach_cruise"]
        k = ctx.mi(mach)
        rows = {}
        for a in airports:
            fn = lambda u, v, d: sum(w * d[key][k] for key, w in weights.items())
            try:
                _, paths = nx.single_source_dijkstra(ctx.G, f"DEP_{a}", weight=fn)
            except nx.NodeNotFound:
                continue
            for b in airports:
                if a != b and f"ARR_{b}" in paths:
                    path = self._smooth(ctx, paths[f"ARR_{b}"], k, list(weights.items()))
                    rows[(a, b)] = self.evaluate(ctx, path, ctx.machs[k])
        return rows

    # ------------------------------------------------------------ solveur ---
    def solve(self, ctx, weights, mach=None):
        """Plus court chemin pondéré pour un Mach donné (Dijkstra, NetworkX)."""
        if not ctx.refs:
            return None
        mach = mach if mach is not None else ctx.ac["mach_cruise"]
        k = ctx.mi(mach)
        w = [(key, v / ctx.refs[key]) for key, v in weights.items() if v > 0]
        if w == [("dist_km", w[0][1])]:
            fn = "dist_km"
        else:
            def fn(u, v, d):
                return sum(c * (d[key] if key == "dist_km" else d[key][k]) for key, c in w)
        try:
            path = nx.dijkstra_path(ctx.G, f"DEP_{ctx.origin}", f"ARR_{ctx.dest}", weight=fn)
        except (nx.NetworkXNoPath, nx.NodeNotFound):
            return None
        path = self._smooth(ctx, path, k, w)
        res = self.evaluate(ctx, path, ctx.machs[k])
        res["scenario_weights"] = weights
        return res

    # ------------------------------------------- segments et lissage ---
    def _segment(self, ctx, a, b, k):
        """Segment direct a -> b sur l'orthodromie, intégré tous les SAMPLE_KM : vent (vitesse sol),
        turbulence et orages (part du temps passé dans chaque zone), légalité (espaces interdits,
        cellules orageuses si évitées, rayon ETOPS) et zones traversées."""
        key = (a, b, k)
        if key in ctx.seg_cache:
            return ctx.seg_cache[key]
        (la1, lo1), (la2, lo2) = ctx.coords[a], ctx.coords[b]
        dist = float(haversine_km(la1, lo1, la2, lo2))
        n = max(2, int(np.ceil(dist / SAMPLE_KM)))
        if dist > 1:
            lat, lon = great_circle_points(la1, lo1, la2, lo2, n + 1)
        else:
            lat, lon = np.linspace(la1, la2, n + 1), np.linspace(lo1, lo2, n + 1)
        d = haversine_km(lat[:-1], lon[:-1], lat[1:], lon[1:])
        mlat, mlon = (lat[:-1] + lat[1:]) / 2, (lon[:-1] + lon[1:]) / 2
        u, v = self.wind_at(ctx.fl, mlat, mlon, ctx.season)
        gs = ground_speed_kt(ctx.tas[k], bearing_deg(lat[:-1], lon[:-1], lat[1:], lon[1:]), u, v)
        dt = d / (gs * 1.852) * 60
        sev = np.zeros(n); cbm = np.zeros(n)
        for g, sv in ctx.geo.get("turb", []):
            sev = np.maximum(sev, sv * shapely.contains_xy(g, mlon, mlat))
        for g in ctx.geo.get("cb", []):
            cbm = np.maximum(cbm, shapely.contains_xy(g, mlon, mlat).astype(float))
        T = float(dt.sum()); F = ctx.ff[k] * T * 60; CO2 = C.CO2_PER_KG_FUEL * F
        line = LineString(list(zip(lon, lat)))
        legal = not any(g.intersects(line) for g in ctx.geo.get("bad", []))
        et = ctx.geo.get("etops")
        if legal and et is not None:
            alat, alon, lim = et
            dmin = haversine_km(mlat[:, None], mlon[:, None], alat[None, :], alon[None, :]).min(axis=1)
            legal = bool((dmin <= lim).all())
        seg = dict(dist_km=float(d.sum()), time_min=T, fuel_kg=F, co2_kg=CO2,
                   cost_eur=ctx.prices["fuel"] * F + ctx.co2_price / 1000 * CO2 + ctx.prices["time"] * T,
                   turbulence_min=float((sev * dt).sum()), risk_min=float((cbm * dt).sum()), legal=legal,
                   airspaces={i for i, g in ctx.geo.get("as_all", []) if g.intersects(line)},
                   weather={i for i, g in ctx.geo.get("wx_all", []) if g.intersects(line)})
        ctx.seg_cache[key] = seg
        return seg

    def _smooth(self, ctx, path, k, w):
        """Lissage « any-angle » du chemin de grille : depuis chaque nœud, on rejoint directement le nœud
        le plus lointain (au plus LOOKAHEAD) si le segment direct est légal et ne coûte pas plus cher
        que la portion de chemin qu'il remplace, selon les mêmes poids (vent compris).
        Supprime l'essentiel du détour dû à la grille à 1° tout en respectant les contraintes dures."""
        if len(path) < 3 or not ctx.geo:
            return path

        def ecost(a, b):
            d = ctx.G[a][b]
            return sum(c * (d[key] if key == "dist_km" else d[key][k]) for key, c in w)
        cum = np.concatenate([[0.0], np.cumsum([ecost(a, b) for a, b in zip(path, path[1:])])])
        out, i, n = [path[0]], 0, len(path)
        while i < n - 1:
            nxt = i + 1
            for j in range(min(n - 1, i + LOOKAHEAD), i + 1, -1):
                sg = self._segment(ctx, path[i], path[j], k)
                if sg["legal"] and sum(c * sg[key] for key, c in w) <= cum[j] - cum[i] + 1e-9:
                    nxt = j
                    break
            out.append(path[nxt]); i = nxt
        return out

    def evaluate(self, ctx, path, mach, integrate=True):
        """Évalue une route (liste de nœuds) ; intègre la diminution de masse le long du vol."""
        k = ctx.mi(mach); G = ctx.G
        rows = []
        extra = {"airspaces": set(), "weather": set()}
        for i, (a, b) in enumerate(zip(path, path[1:])):
            if ctx.geo:  # intégration exacte du segment (vent échantillonné, part du temps en zone)
                sg = self._segment(ctx, a, b, k)
                rows.append(dict(seq=i, src=a, dst=b, **{key: sg[key] for key in SEG_KEYS}))
                if not G.has_edge(a, b):  # raccourci issu du lissage : zones traversées par géométrie
                    extra["airspaces"] |= sg["airspaces"]; extra["weather"] |= sg["weather"]
                continue
            d = G[a][b]
            rows.append(dict(seq=i, src=a, dst=b, dist_km=d["dist_km"],
                             **{key: d[key][k] for key in ["time_min", "fuel_kg", "co2_kg", "cost_eur",
                                                           "turbulence_min", "risk_min"]}))
        legs = pd.DataFrame(rows)
        legs["lat1"] = [ctx.coords[a][0] for a in legs.src]; legs["lon1"] = [ctx.coords[a][1] for a in legs.src]
        legs["lat2"] = [ctx.coords[b][0] for b in legs.dst]; legs["lon2"] = [ctx.coords[b][1] for b in legs.dst]
        legs["gs_kt"] = legs.dist_km / 1.852 / (legs.time_min / 60)
        legs["wind_along_kt"] = legs.gs_kt - mach_to_tas_kt(ctx.machs[k], ctx.fl)
        if integrate:
            legs = self._integrate_mass(ctx, legs, ctx.machs[k])
        return self._summary(ctx, legs, path, ctx.machs[k], extra)

    def _integrate_mass(self, ctx, legs, mach):
        ac = ctx.ac
        zfw = zero_fuel_mass(ac)
        trip = legs.fuel_kg.sum()
        for _ in range(3):  # point fixe sur le carburant d'étape
            burn_h = float(fuel_flow_kg_s(ac["code"], zfw + trip / 2, mach, ctx.fl)) * 3600
            m = zfw + reserve_fuel(trip, burn_h) + trip
            fuel = []
            for t in legs.time_min.values:
                # sous-pas de 5 min au plus : la précision ne dépend pas de la longueur des segments
                n = max(1, int(np.ceil(t / 5.0))); f = 0.0
                for _ in range(n):
                    df = float(fuel_flow_kg_s(ac["code"], m, mach, ctx.fl)) * t / n * 60
                    f += df; m -= df
                fuel.append(f)
            trip = sum(fuel)
        legs = legs.copy()
        legs["fuel_kg"] = fuel
        legs["co2_kg"] = C.CO2_PER_KG_FUEL * legs.fuel_kg
        legs["cost_eur"] = (ctx.prices["fuel"] * legs.fuel_kg + ctx.co2_price / 1000 * legs.co2_kg
                            + ctx.prices["time"] * legs.time_min)
        return legs

    def _climb_descent(self, ctx, tot, mach):
        """Remplace la croisière fictive sur les distances de montée et de descente par les phases
        réelles (profil OpenAP WRAP, au-dessus de 3 000 ft). Indépendant du chemin : ne modifie pas
        le choix de la route, mais bien les totaux et l'arbitrage niveau de vol / Mach."""
        ac = ctx.ac; code = ac["code"]
        zfw = zero_fuel_mass(ac)
        burn_h = float(fuel_flow_kg_s(code, zfw + tot["fuel_kg"] / 2, mach, ctx.fl)) * 3600
        tow = zfw + tot["fuel_kg"] + reserve_fuel(tot["fuel_kg"], burn_h)
        cd = climb_descent(code, tow, ctx.fl, mach)
        (tc, dc, fc), (td, dd, fd) = cd["climb"], cd["descent"]
        scale = min(1.0, 0.9 * tot["dist_km"] / max(dc + dd, 1.0))  # vols très courts
        tas_kmh = float(mach_to_tas_kt(mach, ctx.fl)) * 1.852
        ff_top = float(fuel_flow_kg_s(code, tow - fc, mach, ctx.fl)) * 60       # kg/min en début de croisière
        ff_bot = float(fuel_flow_kg_s(code, tow - tot["fuel_kg"], mach, ctx.fl)) * 60  # en fin de croisière
        cruise_t = (dc / tas_kmh * 60, dd / tas_kmh * 60)
        dtime = scale * (tc + td - sum(cruise_t))
        dfuel = scale * (fc + fd - ff_top * cruise_t[0] - ff_bot * cruise_t[1])
        tot["time_min"] += dtime; tot["fuel_kg"] += dfuel
        tot["co2_kg"] += C.CO2_PER_KG_FUEL * dfuel
        tot["cost_eur"] += dfuel * (ctx.prices["fuel"] + C.CO2_PER_KG_FUEL * ctx.co2_price / 1000) + ctx.prices["time"] * dtime
        tot.update(climb_min=scale * tc, climb_km=scale * dc, climb_fuel_kg=scale * fc,
                   descent_min=scale * td, descent_km=scale * dd, descent_fuel_kg=scale * fd)

    def _summary(self, ctx, legs, path, mach, extra=None):
        ac = ctx.ac
        tot = {k: float(legs[k].sum()) for k in ["dist_km", "time_min", "fuel_kg", "co2_kg", "cost_eur",
                                                 "turbulence_min", "risk_min"]}
        self._climb_descent(ctx, tot, mach)
        lto = ac["lto_fuel_kg"]
        tot["fuel_kg"] += lto; tot["co2_kg"] += C.CO2_PER_KG_FUEL * lto
        tot["cost_eur"] += lto * (ctx.prices["fuel"] + C.CO2_PER_KG_FUEL * ctx.co2_price / 1000)
        tot["block_min"] = tot["time_min"] + ac["taxi_min"]
        zfw = zero_fuel_mass(ac)
        burn_h = float(fuel_flow_kg_s(ac["code"], zfw + tot["fuel_kg"] / 2, mach, ctx.fl)) * 3600
        tot["reserve_kg"] = reserve_fuel(tot["fuel_kg"], burn_h)
        tot["tow_kg"] = zfw + tot["fuel_kg"] + tot["reserve_kg"]
        tot["avg_wind_kt"] = float((legs.wind_along_kt * legs.time_min).sum() / legs.time_min.sum())
        gc = haversine_km(*ctx.coords[path[0]], *ctx.coords[path[-1]])
        tot["gc_km"] = float(gc); tot["detour_pct"] = 100 * (tot["dist_km"] / gc - 1)
        tot["fl"] = ctx.fl; tot["mach"] = mach
        seg = self._segment_zones(path)
        if extra:
            seg["airspaces"] |= extra["airspaces"]; seg["weather"] |= extra["weather"]
        season_zones = set(self._season_zones(ctx.season))
        crossed_wx = sorted((set(ctx.weather.zone[ctx.weather.waypoint.isin(path)]) | seg["weather"]) & season_zones)
        crossed_as = sorted(set(self._airspaces_of(path)) | seg["airspaces"])
        # tracé réel : chaque segment suit son orthodromie (point tous les ~100 km) et non une droite de la carte
        coords = [ctx.coords[path[0]]]
        for a, b in zip(path, path[1:]):
            (la1, lo1), (la2, lo2) = ctx.coords[a], ctx.coords[b]
            d = float(haversine_km(la1, lo1, la2, lo2))
            if d > 150:
                la, lo = great_circle_points(la1, lo1, la2, lo2, int(np.ceil(d / 100)) + 1)
                coords += [(float(x), float(y)) for x, y in zip(la[1:], lo[1:])]
            else:
                coords.append((la2, lo2))
        return dict(path=path, legs=legs, totals=tot, weather_zones=crossed_wx, airspaces=crossed_as,
                    wkt=LineString([(c[1], c[0]) for c in coords]).wkt, coords=coords)

    def _season_zones(self, season):
        if season not in self._wx_cache:
            self._wx_cache[season] = list(self.kg.run(q("weather_zones"), {"season": season}).id)
        return self._wx_cache[season]

    def _segment_zones(self, path):
        if not hasattr(self, "_edge_idx"):
            e = self.edges
            self._edge_idx = {(a, b): (x, y) for a, b, x, y in zip(e.src, e.dst, e.airspaces, e.weather)}
        out = {"airspaces": set(), "weather": set()}
        for a, b in zip(path, path[1:]):
            x, y = self._edge_idx.get((a, b), (None, None))
            if isinstance(x, str) and x:
                out["airspaces"] |= set(x.split(";"))
            if isinstance(y, str) and y:
                out["weather"] |= set(y.split(";"))
        return out

    def _airspaces_of(self, path):
        if not hasattr(self, "_wp_as"):
            df = self.kg.run("MATCH (w:Waypoint)-[:LOCATED_IN]->(s:Airspace) RETURN w.id AS w, s.id AS s")
            self._wp_as = df.groupby("w").s.apply(list).to_dict()
        return [s for n in path for s in self._wp_as.get(n, [])]

    # --------------------------------------------------- multi-objectif ---
    def pareto(self, ctx, obj_x="co2_kg", obj_y="turbulence_min", mach=None, n=11):
        """Front de Pareto bi-objectif par sommes pondérées (chemin seul, FL et Mach fixés)."""
        pts = []
        for lam in np.linspace(0, 1, n):
            r = self.solve(ctx, {obj_x: 1 - lam + 1e-3, obj_y: lam + 1e-3}, mach)
            if r:
                pts.append(dict(lam=lam, x=r["totals"][obj_x], y=r["totals"][obj_y], route=r))
        return mark_pareto(pd.DataFrame(pts), "x", "y")

    def sweep(self, ac_code, origin, dest, weights, fls=None, **kw):
        """Énumération des couples (FL, Mach) : une route optimale par couple."""
        out = []
        for fl in fls or C.FLIGHT_LEVELS:
            ctx = self.build_context(ac_code, fl, origin, dest, **kw)
            if not ctx.refs:
                continue
            for m in ctx.machs:
                r = self.solve(ctx, weights, m)
                if r:
                    out.append(dict(fl=fl, mach=m, **{k: r["totals"][k] for k in
                                    ["block_min", "fuel_kg", "co2_kg", "cost_eur", "turbulence_min",
                                     "dist_km", "avg_wind_kt"]}, route=r))
            ctx.release()
        df = pd.DataFrame(out)
        return mark_pareto(df, "block_min", "fuel_kg") if len(df) else df

    def great_circle(self, ctx, mach=None, n=120):
        """Route orthodromique continue (référence sans contraintes) avec vent interpolé."""
        mach = mach or ctx.ac["mach_cruise"]
        (la1, lo1), (la2, lo2) = ctx.coords[f"DEP_{ctx.origin}"], ctx.coords[f"ARR_{ctx.dest}"]
        lat, lon = great_circle_points(la1, lo1, la2, lo2, n)
        d = haversine_km(lat[:-1], lon[:-1], lat[1:], lon[1:])
        u, v = self.wind_at(ctx.fl, (lat[:-1] + lat[1:]) / 2, (lon[:-1] + lon[1:]) / 2, ctx.season)
        crs = bearing_deg(lat[:-1], lon[:-1], lat[1:], lon[1:])
        tas = mach_to_tas_kt(mach, ctx.fl)
        gs = ground_speed_kt(tas, crs, u, v)
        legs = pd.DataFrame(dict(seq=range(n - 1), src="", dst="", dist_km=d, time_min=d / (gs * 1.852) * 60))
        nearest = [wp_id(a, o) for a, o in zip(np.round(lat), np.round(lon))]
        turb = ctx.weather[ctx.weather.type.str.startswith("TURBULENCE")].groupby("waypoint").severity.max().to_dict()
        cb = set(ctx.weather.waypoint[ctx.weather.type == "ORAGE_CB"])
        sev = np.array([turb.get(w, 0) for w in nearest]); isc = np.array([w in cb for w in nearest], float)
        legs["turbulence_min"] = (sev[:-1] + sev[1:]) / 2 * legs.time_min
        legs["risk_min"] = (isc[:-1] + isc[1:]) / 2 * legs.time_min
        legs["fuel_kg"] = 0.0
        legs["lat1"], legs["lon1"], legs["lat2"], legs["lon2"] = lat[:-1], lon[:-1], lat[1:], lon[1:]
        legs["gs_kt"] = gs; legs["wind_along_kt"] = gs - tas
        legs = self._integrate_mass(ctx, legs, mach)
        path = [f"DEP_{ctx.origin}"] + nearest[1:-1] + [f"ARR_{ctx.dest}"]
        line = LineString(list(zip(lon, lat)))
        extra = {"airspaces": {i for i, g in ctx.geo.get("as_all", []) if g.intersects(line)},
                 "weather": {i for i, g in ctx.geo.get("wx_all", []) if g.intersects(line)}}
        res = self._summary(ctx, legs, path, mach, extra)
        res["coords"] = list(zip(lat, lon)); res["wkt"] = LineString(list(zip(lon, lat))).wkt
        res["violations"] = sorted({r for w in nearest for r in ctx.forbidden.get(w, [])})
        return res


def mark_pareto(df, x, y):
    if not len(df):
        return df
    df = df.drop_duplicates(subset=[x, y]).copy()
    X, Y = df[x].values, df[y].values
    df["non_domine"] = [not ((X <= a) & (Y <= b) & ((X < a) | (Y < b))).any() for a, b in zip(X, Y)]
    return df.sort_values(x).reset_index(drop=True)
