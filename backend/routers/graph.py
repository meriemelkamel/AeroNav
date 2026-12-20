"""Exploration du graphe de connaissances : schéma, statistiques, visualisation Bloom, requêtes Cypher."""
from typing import Optional
from fastapi import APIRouter, HTTPException, Query
from src import config as C
from src.kg import NODES, RELS
from src.queries import Q, q
from ..core import clean, kg, records
from ..schemas import QueryRequest

router = APIRouter(prefix="/api/graph", tags=["graphe"])

DEFAULTS = {"ac": "A359", "icao": "LFPO", "fl": 350, "disabled": ["-"], "rid": "VOL_CDG_DXB", "season": "hiver"}


@router.get("/schema")
def schema():
    g = kg()
    nodes = [dict(label=l, count=int(g.run(f"MATCH (n:{l}) RETURN count(n) AS n").iloc[0, 0]),
                  properties=list(p)) for l, (_, _, p) in NODES.items()]
    rels = []
    for t, pairs in RELS.items():
        for a, b, *_ in pairs:
            n = int(g.run(f"MATCH (:{a})-[e:{t}]->(:{b}) RETURN count(e) AS n").iloc[0, 0])
            rels.append(dict(type=t, source=a, target=b, count=n))
    return dict(nodes=nodes, relationships=rels)


@router.get("/queries")
def queries():
    return [dict(name=k, category=c, description=d, cypher=t,
                 params=[p for p in DEFAULTS if f"${p}" in t]) for k, (c, d, t) in Q.items()]


@router.post("/query")
def run_query(req: QueryRequest):
    """Exécute une requête du catalogue (lecture seule) ; aucune requête libre n'est acceptée."""
    if req.name not in Q:
        raise HTTPException(404, "Requête inconnue")
    text = q(req.name)
    params = {p: req.params.get(p, v) for p, v in DEFAULTS.items() if f"${p}" in text}
    if "fl" in params:
        params["fl"] = int(params["fl"])
    if "disabled" in params and not params["disabled"]:
        params["disabled"] = ["-"]
    df = kg().run(text, params)
    return dict(name=req.name, cypher=text, params=params, columns=[c for c in df.columns if c != "wkt"],
                rows=records(df.head(500), drop=["wkt"]), total=len(df))


# ------------------------------------------------ Exploration type Bloom ---
_SEARCH_LABELS = ["Route", "Aircraft", "Regulation", "Constraint", "Airspace", "WeatherZone", "WeatherScenario", "Leg", "Airport"]


def _format_node(eid: str, labels: list, raw_props: dict, degree: int = 0) -> dict:
    lbl = labels[0] if labels else "Node"
    pk_col = NODES.get(lbl, (None, "id", {}))[1]
    props = {}
    for k, v in (raw_props or {}).items():
        if k == "wkt":
            continue
        if lbl == "Waypoint" and (k.startswith("u_") or k.startswith("v_")):
            continue
        props[k] = clean(v)
    key = props.get(pk_col) or props.get("id") or props.get("code") or props.get("icao") or eid
    if lbl == "Airport":
        caption = props.get("icao") or str(key)
        title = f"{props.get('icao', '')} · {props.get('city') or props.get('name', '')}".strip(" ·")
        subtitle = f"{props.get('country', '')} · Piste {int(props['runway_m'])} m" if props.get("runway_m") else props.get("country", "")
    elif lbl == "Aircraft":
        caption = props.get("code") or str(key)
        title = props.get("name") or caption
        subtitle = f"ETOPS {int(props['etops_min'])} min · NAT HLA {'oui' if props.get('nat_hla') else 'non'}" if props.get("etops_min") is not None else ""
    elif lbl == "Leg":
        caption = props.get("number") or str(key).split("_")[-1]
        title = f"{props.get('number') or key} ({props.get('origin', '?')} → {props.get('dest', '?')})"
        subtitle = props.get("status") or "Planifié"
    elif lbl == "Route":
        caption = str(key).replace("VOL_", "").replace("ROT_", "ROT ")
        title = props.get("name") or str(key)
        subtitle = f"{props.get('type', '')} · {props.get('aircraft', '')}".strip(" ·")
    elif lbl == "Regulation":
        caption = str(key).replace("REG_", "")
        title = props.get("name") or str(key)
        subtitle = f"{props.get('category', '')} · {props.get('authority', '')}".strip(" ·")
    elif lbl == "Constraint":
        caption = str(key).replace("C_", "")
        title = props.get("name") or str(key)
        subtitle = f"{props.get('type', '')} ({'dure' if props.get('hard') else 'souple'})"
    elif lbl == "Airspace":
        caption = str(key).replace("ASP_", "")
        title = props.get("name") or str(key)
        subtitle = f"{props.get('type', '')} · FL{props.get('fl_min', 0)}–{props.get('fl_max', 999)}"
    elif lbl == "WeatherZone":
        caption = str(key).replace("WZ_", "")
        title = props.get("description") or str(key)
        subtitle = f"{props.get('type', '')} · Sévérité {props.get('severity', 0)} · {props.get('scenario', '')}"
    else:
        caption = str(key)
        title = props.get("name") or props.get("description") or caption
        subtitle = lbl
    return dict(id=eid, label=lbl, key=str(key), caption=str(caption), title=str(title), subtitle=str(subtitle),
                degree=int(degree or 0), props=props)


@router.get("/presets")
def graph_presets():
    """Points d'entrée recommandés pour l'explorateur visuel (type Neo4j Bloom)."""
    return [
        dict(label="Route", key="VOL_CDG_DXB", title="Vol CDG → Dubaï (A359)", tag="Routage + zones interdites"),
        dict(label="Route", key="VOL_CDG_JFK_A320", title="Vol CDG → JFK (A320 refusé)", tag="NAT HLA + ETOPS"),
        dict(label="Route", key="ROT_ORY_A320", title="Rotation Orly (A320)", tag="Couvre-feux + créneaux"),
        dict(label="Route", key="CIRCUIT_MED", title="Circuit Méditerranée", tag="7 escales + contraintes"),
        dict(label="Aircraft", key="A359", title="Airbus A350-900", tag="Règles & compatibilité"),
        dict(label="Airport", key="LFPO", title="Paris-Orly (LFPO)", tag="Couvre-feu & routes"),
        dict(label="WeatherScenario", key="WS_HIVER", title="Scénario Météo Hiver", tag="Jet-stream & turbulence"),
    ]


@router.get("/search")
def search_nodes(q_str: str = Query("", alias="q"), label: Optional[str] = None, limit: int = 20):
    """Recherche rapide de nœuds dans Neo4j pour alimenter la barre d'inspection Bloom."""
    g = kg()
    limit = max(1, min(limit, 50))
    needle = q_str.strip().lower()
    if label and label not in NODES:
        raise HTTPException(400, "Label inconnu")
    labels = [label] if label else (_SEARCH_LABELS + (["Waypoint"] if needle.startswith("wp_") else []))
    where_lbl = "any(l IN labels(n) WHERE l IN $labels)"
    if needle:
        cypher = f"""
        MATCH (n)
        WHERE {where_lbl}
          AND any(k IN ['id','code','icao','iata','name','city','number','description']
                  WHERE n[k] IS NOT NULL AND toLower(toString(n[k])) CONTAINS $needle)
        WITH n, labels(n) AS lbls
        ORDER BY CASE lbls[0]
          WHEN 'Route' THEN 0 WHEN 'Aircraft' THEN 1 WHEN 'Regulation' THEN 2
          WHEN 'Constraint' THEN 3 WHEN 'Airspace' THEN 4 WHEN 'WeatherZone' THEN 5
          WHEN 'WeatherScenario' THEN 6 WHEN 'Leg' THEN 7 WHEN 'Airport' THEN 8 ELSE 9 END,
          coalesce(n.id, n.code, n.icao, '')
        LIMIT $limit
        RETURN elementId(n) AS eid, lbls AS labels, properties(n) AS props, COUNT {{ (n)--() }} AS degree
        """
    else:
        cypher = f"""
        MATCH (n)
        WHERE {where_lbl}
        WITH n, labels(n) AS lbls
        ORDER BY CASE lbls[0]
          WHEN 'Route' THEN 0 WHEN 'Aircraft' THEN 1 WHEN 'Regulation' THEN 2
          WHEN 'Constraint' THEN 3 WHEN 'Airspace' THEN 4 WHEN 'WeatherZone' THEN 5
          WHEN 'WeatherScenario' THEN 6 WHEN 'Leg' THEN 7 ELSE 8 END,
          coalesce(n.id, n.code, n.icao, '')
        LIMIT $limit
        RETURN elementId(n) AS eid, lbls AS labels, properties(n) AS props, COUNT {{ (n)--() }} AS degree
        """
    df = g.run(cypher, {"labels": labels, "needle": needle, "limit": limit})
    return [_format_node(r.eid, r.labels, r.props, r.degree) for r in df.itertuples()]


def _subgraph(g, node_ids: list, center_id: Optional[str] = None):
    if not node_ids:
        return dict(center=center_id, nodes=[], edges=[], stats=dict(total_degree=0, in_degree=0, out_degree=0, two_hop_reach=0, label_counts={}, rel_counts={}))
    ndf = g.run("""
        MATCH (n) WHERE elementId(n) IN $ids
        RETURN elementId(n) AS eid, labels(n) AS labels, properties(n) AS props, COUNT { (n)--() } AS degree
    """, {"ids": node_ids})
    nodes = [_format_node(r.eid, r.labels, r.props, r.degree) for r in ndf.itertuples()]
    edf = g.run("""
        MATCH (a)-[r]->(b)
        WHERE elementId(a) IN $ids AND elementId(b) IN $ids
        RETURN elementId(r) AS id, elementId(a) AS source, elementId(b) AS target, type(r) AS type, properties(r) AS props
    """, {"ids": node_ids})
    edges = [dict(id=r.id, source=r.source, target=r.target, type=r.type, props=clean(r.props or {})) for r in edf.itertuples()]
    label_counts, rel_counts = {}, {}
    for n in nodes:
        label_counts[n["label"]] = label_counts.get(n["label"], 0) + 1
    for e in edges:
        rel_counts[e["type"]] = rel_counts.get(e["type"], 0) + 1
    stats = dict(total_degree=0, in_degree=0, out_degree=0, two_hop_reach=max(0, len(nodes) - 1),
                 label_counts=label_counts, rel_counts=rel_counts)
    if center_id:
        deg_df = g.run("""
            MATCH (c) WHERE elementId(c) = $cid
            RETURN COUNT { (c)-->() } AS out_deg, COUNT { (c)<--() } AS in_deg,
                   COUNT { (c)--() } AS tot_deg
        """, {"cid": center_id})
        if len(deg_df):
            r = deg_df.iloc[0]
            stats["out_degree"] = int(r["out_deg"])
            stats["in_degree"] = int(r["in_deg"])
            stats["total_degree"] = int(r["tot_deg"])
    return dict(center=center_id, nodes=nodes, edges=edges, stats=stats)


@router.get("/explore")
def explore_graph(
    node_id: Optional[str] = None,
    label: Optional[str] = None,
    key: Optional[str] = None,
    depth: int = 2,
    limit: int = 75,
    include_waypoints: bool = False,
):
    """Retourne le voisinage (ego network) d'un nœud pour la visualisation Bloom."""
    g = kg()
    depth = max(1, min(depth, 2))
    limit = max(10, min(limit, 140))

    if node_id:
        cdf = g.run("MATCH (c) WHERE elementId(c) = $cid RETURN elementId(c) AS cid, labels(c) AS labels", {"cid": node_id})
    elif label and key:
        if label not in NODES:
            raise HTTPException(400, "Label inconnu")
        pk = NODES[label][1]
        cdf = g.run(f"MATCH (c:{label} {{{pk}: $key}}) RETURN elementId(c) AS cid, labels(c) AS labels LIMIT 1", {"key": key})
    else:
        cdf = g.run("MATCH (c:Route {id: 'VOL_CDG_DXB'}) RETURN elementId(c) AS cid, labels(c) AS labels LIMIT 1")
        if not len(cdf):
            cdf = g.run("MATCH (c:Route) RETURN elementId(c) AS cid, labels(c) AS labels LIMIT 1")
    if not len(cdf):
        raise HTTPException(404, "Nœud introuvable dans le graphe")

    cid = cdf.iloc[0]["cid"]
    c_labels = cdf.iloc[0]["labels"] or []
    inc_wp = include_waypoints or ("Waypoint" in c_labels)

    # Priorité aux nœuds métier (Route, Leg, Aircraft, Regulation, Constraint, Airspace, WeatherZone) avant la saturation par les aéroports/waypoints
    h1_df = g.run("""
        MATCH (c)-[r]-(n) WHERE elementId(c) = $cid AND ($inc_wp OR NOT 'Waypoint' IN labels(n))
        WITH DISTINCT n,
             min(CASE
               WHEN type(r) IN ['COMPATIBLE_WITH', 'PASSES_THROUGH', 'AIRWAY'] THEN 3
               WHEN 'Airport' IN labels(n) AND type(r) = 'APPLIES_TO' THEN 2
               ELSE 0
             END) AS prio,
             CASE labels(n)[0]
               WHEN 'Route' THEN 0 WHEN 'Leg' THEN 1 WHEN 'Aircraft' THEN 2 WHEN 'Regulation' THEN 3
               WHEN 'Constraint' THEN 4 WHEN 'Airspace' THEN 5 WHEN 'WeatherZone' THEN 6
               WHEN 'WeatherScenario' THEN 7 WHEN 'Airport' THEN 8 ELSE 9 END AS lprio
        ORDER BY prio, lprio, coalesce(n.id, n.code, n.icao, '')
        LIMIT $lim
        RETURN elementId(n) AS nid
    """, {"cid": cid, "inc_wp": inc_wp, "lim": limit})
    ids = [cid] + [r.nid for r in h1_df.itertuples() if r.nid != cid]

    if depth == 2 and len(ids) < limit:
        rem = limit - len(ids)
        h2_df = g.run("""
            MATCH (n1)-[r]-(n2)
            WHERE elementId(n1) IN $h1 AND NOT elementId(n2) IN $seen
              AND ($inc_wp OR NOT 'Waypoint' IN labels(n2))
            WITH DISTINCT n2,
                 min(CASE
                   WHEN type(r) IN ['COMPATIBLE_WITH', 'PASSES_THROUGH', 'AIRWAY'] THEN 3
                   WHEN 'Airport' IN labels(n2) AND type(r) = 'APPLIES_TO' THEN 2
                   ELSE 0
                 END) AS prio,
                 CASE labels(n2)[0]
                   WHEN 'Route' THEN 0 WHEN 'Leg' THEN 1 WHEN 'Aircraft' THEN 2 WHEN 'Regulation' THEN 3
                   WHEN 'Constraint' THEN 4 WHEN 'Airspace' THEN 5 WHEN 'WeatherZone' THEN 6
                   WHEN 'WeatherScenario' THEN 7 WHEN 'Airport' THEN 8 ELSE 9 END AS lprio
            ORDER BY prio, lprio, coalesce(n2.id, n2.code, n2.icao, '')
            LIMIT $rem
            RETURN elementId(n2) AS nid
        """, {"h1": ids[1:], "seen": ids, "inc_wp": inc_wp, "rem": rem})
        ids.extend([r.nid for r in h2_df.itertuples() if r.nid not in ids])

    res = _subgraph(g, ids, center_id=cid)
    if depth == 2:
        reach_df = g.run("""
            MATCH (c)-[*1..2]-(m)
            WHERE elementId(c) = $cid AND elementId(m) <> $cid AND ($inc_wp OR NOT 'Waypoint' IN labels(m))
            RETURN count(DISTINCT m) AS reach
        """, {"cid": cid, "inc_wp": inc_wp})
        if len(reach_df):
            res["stats"]["two_hop_reach"] = int(reach_df.iloc[0]["reach"])
    return res


@router.get("/expand")
def expand_node(node_id: str, limit: int = 35, include_waypoints: bool = False):
    """Étend le graphe à partir d'un nœud (double-clic Bloom) et retourne ses voisins + liens."""
    g = kg()
    limit = max(5, min(limit, 80))
    cdf = g.run("MATCH (c) WHERE elementId(c) = $cid RETURN elementId(c) AS cid, labels(c) AS labels", {"cid": node_id})
    if not len(cdf):
        raise HTTPException(404, "Nœud introuvable")
    c_labels = cdf.iloc[0]["labels"] or []
    inc_wp = include_waypoints or ("Waypoint" in c_labels)
    ndf = g.run("""
        MATCH (c)-[r]-(n) WHERE elementId(c) = $cid AND ($inc_wp OR NOT 'Waypoint' IN labels(n))
        WITH DISTINCT n,
             min(CASE
               WHEN type(r) IN ['COMPATIBLE_WITH', 'PASSES_THROUGH', 'AIRWAY'] THEN 3
               WHEN 'Airport' IN labels(n) AND type(r) = 'APPLIES_TO' THEN 2
               ELSE 0
             END) AS prio,
             CASE labels(n)[0]
               WHEN 'Route' THEN 0 WHEN 'Leg' THEN 1 WHEN 'Aircraft' THEN 2 WHEN 'Regulation' THEN 3
               WHEN 'Constraint' THEN 4 WHEN 'Airspace' THEN 5 WHEN 'WeatherZone' THEN 6
               WHEN 'WeatherScenario' THEN 7 WHEN 'Airport' THEN 8 ELSE 9 END AS lprio
        ORDER BY prio, lprio, coalesce(n.id, n.code, n.icao, '')
        LIMIT $lim
        RETURN elementId(n) AS nid
    """, {"cid": node_id, "inc_wp": inc_wp, "lim": limit})
    ids = [node_id] + [r.nid for r in ndf.itertuples() if r.nid != node_id]
    return _subgraph(g, ids, center_id=node_id)
