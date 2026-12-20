"""Couche graphe de connaissances — Neo4j.

Connexion : fichier .env à la racine du projet (ou variables d'environnement)
    NEO4J_URI=bolt://localhost:7687
    NEO4J_USER=neo4j              (ou NEO4J_USERNAME, format des fichiers Neo4j Aura)
    NEO4J_PASSWORD=votre_mot_de_passe
    NEO4J_DATABASE=neo4j            (optionnel)

Secours : si Neo4j est absent, coupé ou vide, les requêtes passent sur un graphe local en mémoire
(src/localkg.py). Le journal du serveur signale la bascule ; les écritures faites entre-temps sont
conservées dans data/local/pending.jsonl puis rejouées dès que Neo4j répond à nouveau.

Mode test hors ligne (développement uniquement) : KG_BACKEND=kuzu exécute les mêmes
requêtes Cypher sur une base embarquée Kùzu, sans serveur.
"""
import json
import logging
import math
import os
import re
import threading
from urllib.parse import urlparse
import numpy as np
import pandas as pd
from . import config as C

log = logging.getLogger("uvicorn.error")

# ----------------------------------------------------------------- schéma ---
S, D, I, B = "STRING", "DOUBLE", "INT64", "BOOLEAN"
LEG_RESULTS = {"status": S, "season": S, "scenario": S, "fl": I, "mach": D, "dist_km": D, "block_min": D,
               "fuel_kg": D, "co2_kg": D, "cost_eur": D, "turbulence_min": D, "risk_min": D, "compliant": B,
               "opt_dep": S, "opt_arr": S, "delay_min": D, "wkt": S, "updated_at": S}
ROUTE_RESULTS = {"status": S, "season": S, "objective": S, "dist_km": D, "block_min": D, "fuel_kg": D, "co2_kg": D,
                 "cost_eur": D, "turbulence_min": D, "compliant": B, "n_violations": I, "updated_at": S}

NODES = {  # label: (csv, clé, propriétés)
    "Aircraft": ("aircraft", "code", {
        "code": S, "name": S, "engines": I, "engine_model": S, "mtow_kg": D, "oew_kg": D, "max_fuel_kg": D,
        "mmo": D, "mach_cruise": D, "ceiling_ft": D, "range_km": D, "pax_max": I, "pax_typical": I,
        "runway_req_m": D, "etops_min": D, "oei_speed_kt": D, "nat_hla": B, "rvsm": B, "lto_fuel_kg": D,
        "taxi_min": D, "mach_options": S, "operator_region": S, "openap_code": S}),
    "Airport": ("airports", "icao", {
        "icao": S, "iata": S, "name": S, "city": S, "country": S, "lat": D, "lon": D, "elevation_ft": D, "type": S,
        "runway_m": D, "n_runways": I, "eea": B, "utc_offset_hiver": I, "utc_offset_ete": I, "min_turnaround_min": I}),
    "Waypoint": ("waypoints", "id", {"id": S, "lat": D, "lon": D, **{f"{c}_{s}_{fl}": D for s in C.SEASONS
                                                                       for fl in C.FLIGHT_LEVELS for c in "uv"}}),
    "Airspace": ("airspaces", "id", {"id": S, "name": S, "type": S, "fl_min": I, "fl_max": I, "wkt": S}),
    "WeatherScenario": ("weather_scenarios", "id", {"id": S, "name": S, "season": S, "date": S, "description": S}),
    "WeatherZone": ("weather_zones", "id", {"id": S, "scenario": S, "type": S, "severity": I, "fl_min": I,
                                            "fl_max": I, "valid_from": S, "valid_to": S, "description": S, "wkt": S}),
    "Regulation": ("regulations", "id", {"id": S, "name": S, "category": S, "authority": S, "hard": B,
                                         "parameter": S, "description": S}),
    "Constraint": ("constraints", "id", {"id": S, "source_type": S, "source": S, "name": S, "type": S, "subject": S,
                                         "attribute": S, "operator": S, "value": S, "unit": S, "hard": B,
                                         "description": S}),
    "Route": ("routes", "id", {"id": S, "type": S, "name": S, "aircraft": S, "pax": I, "start_local": S,
                               "max_duration_h": D, **ROUTE_RESULTS}),
    "Leg": ("legs", "id", {"id": S, "route": S, "seq": I, "number": S, "origin": S, "dest": S, "sched_dep": S,
                           "sched_arr": S, "pax": I, **LEG_RESULTS}),
}

# type -> [(from, to, csv, colonne from, colonne to, propriétés)] ; csv=None : relation créée par les modèles
RELS = {
    "AIRWAY": [("Waypoint", "Waypoint", "airways", "src", "dst",
                {"dist_km": D, "course_deg": D, "airspaces": S, "weather": S})],
    "CONNECTS_TO": [("Airport", "Waypoint", "airport_waypoint", "airport", "waypoint", {"dist_km": D})],
    "LOCATED_IN": [("Waypoint", "Airspace", "waypoint_airspace", "waypoint", "zone", {})],
    "EXPOSED_TO": [("Waypoint", "WeatherZone", "waypoint_weather", "waypoint", "zone", {})],
    "PART_OF": [("WeatherZone", "WeatherScenario", "weatherzone_scenario", "id", "scenario", {})],
    "APPLIES_TO": [("Regulation", "Airspace", "regulation_airspace", "regulation", "airspace", {}),
                   ("Regulation", "Airport", "regulation_airport", "regulation", "airport", {})],
    "SUBJECT_TO": [("Aircraft", "Regulation", "aircraft_regulation", "aircraft", "regulation", {"source": S}),
                   ("Route", "Regulation", "route_regulation", "route", "regulation", {"source": S}),
                   ("Leg", "Regulation", None, None, None, {"source": S})],
    "IMPOSES": [("Regulation", "Constraint", "regulation_constraint", "regulation", "constraint", {}),
                ("WeatherZone", "Constraint", "weatherzone_constraint", "zone", "constraint", {})],
    "COMPATIBLE_WITH": [("Aircraft", "Airport", "aircraft_airport", "aircraft", "airport", {"runway_margin_m": D})],
    "HAS_LEG": [("Route", "Leg", "route_leg", "route", "leg", {"seq": I})],
    "OPERATED_BY": [("Route", "Aircraft", "route_aircraft", "id", "aircraft", {})],
    "DEPARTS_FROM": [("Route", "Airport", "route_departs", "route", "airport", {}),
                     ("Leg", "Airport", "legs", "id", "origin", {})],
    "ARRIVES_AT": [("Route", "Airport", "route_arrives", "route", "airport", {}),
                   ("Leg", "Airport", "legs", "id", "dest", {})],
    "NEXT_LEG": [("Leg", "Leg", "leg_next", "leg", "next", {})],
    "CALLS_AT": [("Route", "Airport", "route_stops", "route", "airport",
                  {"role": S, "stay_min_h": D, "stay_max_h": D, "window_start_h": D, "window_end_h": D,
                   "catalogue_seq": I, "note": S})],
    "PASSES_THROUGH": [("Leg", "Waypoint", None, None, None, {"seq": I})],
    "CROSSES": [("Leg", "Airspace", None, None, None, {}), ("Leg", "WeatherZone", None, None, None, {})],
}


def _read(name):
    return pd.read_csv(C.PROC / f"{name}.csv", keep_default_na=False, na_values=[""])


def _clean(df):
    return df.astype(object).where(df.notna(), None)


def _read_env():
    f = C.ROOT / ".env"
    if f.exists():
        for line in f.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def _json_safe(v):
    if v is None:
        return None
    if isinstance(v, (np.bool_, bool)):
        return bool(v)
    if isinstance(v, (np.integer, int)):
        return int(v)
    if isinstance(v, (np.floating, float)):
        return None if math.isnan(v) or math.isinf(v) else float(v)
    if isinstance(v, (list, tuple, np.ndarray)):
        return [_json_safe(x) for x in v]
    if isinstance(v, dict):
        return {str(k): _json_safe(x) for k, x in v.items()}
    if isinstance(v, pd.Timestamp):
        return v.isoformat()
    return v


class Unavailable(ConnectionError):
    """Neo4j ne peut pas répondre (serveur arrêté, en pause, vide, accès refusé...)."""


# ------------------------------------------------------------------ Neo4j ---
class Neo4jKG:
    engine = "Neo4j"

    def __init__(self, uri, user, password, database=None):
        from neo4j import GraphDatabase
        from neo4j.exceptions import ServiceUnavailable
        self.uri = uri
        self.database = database or None
        self._auth = (user, password)
        self._http_url = None
        self._local = threading.local()
        driver = GraphDatabase.driver(uri, auth=self._auth, connection_timeout=5.0,
                                      connection_acquisition_timeout=10.0)
        try:
            driver.verify_connectivity()
            self.driver = driver
        except (ServiceUnavailable, OSError):
            driver.close()
            parsed = urlparse(uri)
            if parsed.scheme not in ("neo4j+s", "neo4j+ssc", "bolt+s", "bolt+ssc", "https", "http") or not parsed.hostname:
                raise
            scheme = "http" if parsed.scheme == "http" else "https"
            db = self.database or "neo4j"
            self.driver = None
            self._http_url = f"{scheme}://{parsed.hostname}/db/{db}/query/v2"
            self.engine = "Neo4j (HTTPS)"
            self.run("RETURN 1 AS ok")

    def _http_session(self):
        s = getattr(self._local, "session", None)
        if s is None:
            import requests
            s = requests.Session()
            s.auth = self._auth
            s.headers.update({"Content-Type": "application/json", "Accept": "application/json"})
            self._local.session = s
        return s

    def run(self, q, params=None):
        if self.driver is not None:
            with self.driver.session(database=self.database) as s:
                res = s.run(q, params or {})
                keys = res.keys()
                return pd.DataFrame([r.data() for r in res], columns=keys)
        payload = {"statement": q}
        if params:
            payload["parameters"] = _json_safe(params)
        resp = self._http_session().post(self._http_url, json=payload, timeout=(5, 120))
        if resp.status_code >= 500 or resp.status_code in (401, 403, 404):
            raise Unavailable(f"HTTP {resp.status_code}")
        body = resp.json()
        if body.get("errors"):
            err = body["errors"][0]
            if not str(err.get("code", "")).startswith("Neo.ClientError.Statement"):
                raise Unavailable(err.get("code", "Neo4jError"))
            raise ValueError(f"{err.get('code', 'Neo4jError')}: {err.get('message', resp.text)}")
        resp.raise_for_status()
        data = body.get("data", {})
        return pd.DataFrame(data.get("values", []), columns=data.get("fields", []))

    def reset(self):
        """Vide la base (toutes les données du projet)."""
        self.run("MATCH (n) CALL { WITH n DETACH DELETE n } IN TRANSACTIONS OF 10000 ROWS")

    def build(self, batch=5000):
        for label, (_, pk, _) in NODES.items():
            self.run(f"CREATE CONSTRAINT {label.lower()}_pk IF NOT EXISTS FOR (n:{label}) REQUIRE n.{pk} IS UNIQUE")
        for label, (csv, pk, props) in NODES.items():
            df = _read(csv)
            df = _clean(df[[c for c in props if c in df.columns]])
            for i in range(0, len(df), batch):
                self.run(f"UNWIND $rows AS row MERGE (n:{label} {{{pk}: row.{pk}}}) SET n += row",
                         {"rows": df.iloc[i:i + batch].to_dict("records")})
        for rtype, pairs in RELS.items():
            for a, b, csv, cf, ct, props in pairs:
                if not csv:
                    continue
                pka, pkb = NODES[a][1], NODES[b][1]
                raw = _read(csv)
                for c in props:
                    if c not in raw.columns:
                        raw[c] = None
                df = _clean(raw[[cf, ct] + list(props)].rename(columns={cf: "_f", ct: "_t"}))
                setp = (" SET " + ", ".join(f"r.{k} = row.{k}" for k in props)) if props else ""
                q = (f"UNWIND $rows AS row MATCH (x:{a} {{{pka}: row._f}}), (y:{b} {{{pkb}: row._t}}) "
                     f"MERGE (x)-[r:{rtype}]->(y){setp}")
                for i in range(0, len(df), batch):
                    self.run(q, {"rows": df.iloc[i:i + batch].to_dict("records")})


# ------------------------------------------- Kùzu (tests hors ligne seulement) ---
class KuzuKG:
    engine = "Kùzu (mode test hors ligne)"

    def __init__(self, path=C.ROOT / "data" / "kg_test_kuzu"):
        import kuzu
        self.path = path
        self.db = kuzu.Database(str(path))
        self.conn = kuzu.Connection(self.db)

    def run(self, q, params=None):
        import threading
        if not hasattr(self, "_lock"):
            self._lock = threading.Lock()
        with self._lock:
            return self.conn.execute(q, params or {}).get_as_df()

    def reset(self):
        pass

    def build(self):
        for label, (_, pk, props) in NODES.items():
            self.conn.execute(f"CREATE NODE TABLE {label}({', '.join(f'{k} {t}' for k, t in props.items())}, PRIMARY KEY({pk}))")
        for rtype, pairs in RELS.items():
            fr = ", ".join(f"FROM {a} TO {b}" for a, b, *_ in pairs)
            props = {k: t for p in pairs for k, t in p[5].items()}
            self.conn.execute(f"CREATE REL TABLE {rtype}({fr}{''.join(f', {k} {t}' for k, t in props.items())})")
        tmp = C.PROC / "_kuzu"; tmp.mkdir(exist_ok=True)
        for label, (csv, _, props) in NODES.items():
            df = _read(csv)
            for c in props:
                if c not in df.columns:
                    df[c] = None
            f = tmp / f"n_{label}.csv"; df[list(props)].to_csv(f, index=False)
            self.conn.execute(f"COPY {label} FROM '{f.as_posix()}' (header=true)")
        for rtype, pairs in RELS.items():
            for a, b, csv, cf, ct, props in pairs:
                if not csv:
                    continue
                f = tmp / f"r_{rtype}_{a}_{b}.csv"
                raw = _read(csv)
                for c in props:
                    if c not in raw.columns:
                        raw[c] = None
                raw[[cf, ct] + list(props)].to_csv(f, index=False)
                opt = f", from='{a}', to='{b}'" if len(pairs) > 1 else ""
                self.conn.execute(f"COPY {rtype} FROM '{f.as_posix()}' (header=true{opt})")


# --------------------------------------------------- Neo4j avec secours local ---
PENDING = C.ROOT / "data" / "local" / "pending.jsonl"
_WRITE = re.compile(r"\b(SET|MERGE|CREATE|DELETE)\b")


def _is_outage(e):
    """Vrai pour une panne de Neo4j ; une erreur de requête Cypher doit rester visible."""
    if isinstance(e, OSError):  # inclut Unavailable et les erreurs réseau de requests
        return True
    from neo4j import exceptions as X
    return isinstance(e, (X.ServiceUnavailable, X.SessionExpired, X.AuthError, X.TransientError, X.DatabaseError,
                          X.ConnectionAcquisitionTimeoutError))


class FailoverKG:
    """Neo4j tant qu'il répond, graphe local sinon ; retour automatique à Neo4j."""

    def __init__(self, factory, retry_s=60, pending=PENDING, state=None):
        self._factory, self._retry_s, self._pending, self._state = factory, retry_s, pending, state
        self._lock, self._local, self._remote = threading.RLock(), None, None
        self._stop = threading.Event()
        try:
            self._attach(factory())
        except Exception as e:  # au démarrage, toute impossibilité de se connecter déclenche le secours
            self._down(e)

    @property
    def engine(self):
        return (self._remote or self.local).engine

    @property
    def uri(self):
        return getattr(self._remote, "uri", "") if self._remote else ""

    @property
    def local(self):
        with self._lock:
            if self._local is None:
                from .localkg import LocalKG, STATE
                self._local = LocalKG(self._state or STATE)
            return self._local

    def close(self):
        self._stop.set()

    # ---- bascule
    def _attach(self, remote):
        if not int(remote.run("MATCH (n:Waypoint) RETURN count(n) AS n").iloc[0, 0]):
            raise Unavailable("base Neo4j vide")
        with self._lock:
            if self._pending.exists():
                lines = self._pending.read_text(encoding="utf-8").splitlines()
                for ln in lines:
                    w = json.loads(ln); remote.run(w["q"], w["p"])
                self._pending.unlink()
                log.info("Neo4j : %d écriture(s) en attente rejouée(s).", len(lines))
            self._remote = remote
        threading.Thread(target=self._sync, args=(remote,), daemon=True).start()

    def _sync(self, remote):
        """Copie dans le graphe local les itinéraires et résultats présents dans Neo4j."""
        try:
            with self._lock:
                nodes, rels = [], []
                for lbl in ("Route", "Leg"):
                    nodes += [[lbl, p] for p in remote.run(f"MATCH (n:{lbl}) RETURN properties(n) AS p ORDER BY n.id").p]
                    rels += remote.run(f"""MATCH (a:{lbl})-[r]->(b) RETURN '{lbl}' AS la, a.id AS ka, type(r) AS t,
                        labels(b)[0] AS lb, coalesce(b.id, b.code, b.icao) AS kb, properties(r) AS p
                        ORDER BY ka, t, kb""").values.tolist()
                self.local.load_state(dict(nodes=nodes, rels=rels))
                self.local.save_state()
        except Exception as e:
            log.warning("Copie locale du graphe non actualisée : %s", type(e).__name__)

    def _down(self, e):
        with self._lock:
            was, self._remote = self._remote, None
            if was is None and getattr(self, "_probing", False):
                return
            self._probing = True
        log.warning("Neo4j indisponible (%s) : utilisation du graphe local.", type(e).__name__)
        threading.Thread(target=self._probe, daemon=True).start()

    def _probe(self):
        while not self._stop.wait(self._retry_s):
            try:
                self._attach(self._factory())
            except Exception:
                continue
            self._probing = False
            log.info("Neo4j de nouveau disponible.")
            return

    # ---- requêtes
    def run(self, q, params=None):
        remote, write = self._remote, bool(_WRITE.search(q))
        if remote is not None:
            try:
                df = remote.run(q, params)
            except Exception as e:
                if not _is_outage(e):
                    raise
                self._down(e)
            else:
                if write:
                    with self._lock:
                        self.local.run(q, _json_safe(params or {})); self.local.save_state()
                elif "eid" in df.columns and "props" in df.columns:
                    self._remember(df)
                return df
        if not write:
            return self.local.run(q, params)
        with self._lock:
            p = _json_safe(params or {})
            df = self.local.run(q, p); self.local.save_state()
            self._pending.parent.mkdir(parents=True, exist_ok=True)
            with open(self._pending, "a", encoding="utf-8") as f:
                f.write(json.dumps(dict(q=q, p=p), ensure_ascii=False) + "\n")
            return df

    def _remember(self, df):
        """Associe les identifiants Neo4j déjà envoyés à l'interface à ceux du graphe local."""
        for eid, labels, props in zip(df.eid, df.labels, df.props):
            lbl = labels[0] if labels else None
            if lbl in NODES:
                self.local.aliases[eid] = f"{lbl}:{props.get(NODES[lbl][1])}"


def _remote():
    uri = os.environ.get("NEO4J_URI")
    if not uri:
        raise RuntimeError("Neo4j n'est pas configuré : créez le fichier .env à la racine du projet avec "
                           "NEO4J_URI, NEO4J_USER et NEO4J_PASSWORD (voir GUIDE_NEO4J.md).")
    user = os.environ.get("NEO4J_USER") or os.environ.get("NEO4J_USERNAME") or "neo4j"
    return Neo4jKG(uri, user, os.environ.get("NEO4J_PASSWORD", ""),
                   os.environ.get("NEO4J_DATABASE"))


def connect(fallback=True):
    """Connexion au graphe. fallback=False : Neo4j obligatoire (chargement de la base)."""
    _read_env()
    if os.environ.get("KG_BACKEND", "").lower() == "kuzu":
        return KuzuKG()
    return FailoverKG(_remote) if fallback else _remote()
