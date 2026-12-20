"""Graphe de connaissances local, en mémoire : secours lorsque Neo4j est indisponible.

Construit depuis data/processed/*.csv (mêmes fichiers que le chargement Neo4j) puis complété par
data/local/state.json (itinéraires et tronçons, avec leurs résultats enregistrés). Exécute le
sous-ensemble de Cypher utilisé par le projet, sans dépendance supplémentaire :
MATCH, OPTIONAL MATCH, WHERE, WITH, UNWIND, RETURN, ORDER BY, LIMIT, UNION, SET, MERGE, CREATE, DELETE.
"""
import json
import re
import threading
from functools import lru_cache

import pandas as pd

from . import config as C

STATE = C.ROOT / "data" / "local" / "state.json"
DYNAMIC = ("Route", "Leg")  # seuls labels modifiés par l'application


class Node:
    __slots__ = ("label", "key", "props", "out", "inc")

    def __init__(self, label, key, props):
        self.label, self.key, self.props = label, key, props
        self.out, self.inc = {}, {}  # type -> {Rel: None} (ensemble ordonné)

    @property
    def eid(self):
        return f"{self.label}:{self.key}"


class Rel:
    __slots__ = ("type", "a", "b", "props", "eid")

    def __init__(self, rtype, a, b, props, eid):
        self.type, self.a, self.b, self.props, self.eid = rtype, a, b, props, eid


# ------------------------------------------------------------ analyse ---
_TOKEN = re.compile(r"""\s+|//[^\n]*|(?P<num>\d+\.\d+|\d+(?!\.\d))|(?P<str>'[^']*'|"[^"]*")|(?P<par>\$\w+)"""
                    r"""|(?P<id>[^\W\d]\w*)|(?P<op><>|<=|>=|\.\.|[-<>=(){}\[\],.:|*])""")
_AGG = {"count", "collect", "min", "max", "sum"}
_CLAUSES = {"MATCH", "OPTIONAL", "WHERE", "WITH", "UNWIND", "RETURN", "ORDER", "LIMIT", "UNION", "SET", "MERGE",
            "CREATE", "DELETE", "DETACH"}


def _tokens(text):
    out, i = [], 0
    while i < len(text):
        m = _TOKEN.match(text, i)
        if not m:
            raise ValueError(f"Cypher local : caractère inattendu « {text[i]} »")
        i = m.end()
        if m.lastgroup:
            out.append((m.lastgroup, m.group(), m.start(), m.end()))
    out.append(("eof", "", len(text), len(text)))
    return out


class _Parser:
    def __init__(self, text):
        self.text, self.t, self.i = text, _tokens(text), 0

    def peek(self, *vals, k=0):
        kind, v, *_ = self.t[min(self.i + k, len(self.t) - 1)]
        return kind in ("id", "op") and (v in vals or v.upper() in vals)

    def accept(self, *vals):
        if self.peek(*vals):
            self.i += 1
            return True
        return False

    def expect(self, val):
        if not self.accept(val):
            raise ValueError(f"Cypher local : « {val} » attendu, « {self.t[self.i][1]} » trouvé")

    def next(self):
        self.i += 1
        return self.t[self.i - 1][1]

    # ---- requête
    def query(self):
        parts = [self.single()]
        while self.accept("UNION"):
            parts.append(self.single())
        if self.t[self.i][0] != "eof":
            raise ValueError(f"Cypher local : syntaxe non prise en charge « {self.t[self.i][1]} »")
        return parts

    def single(self):
        cl = []
        while self.t[self.i][0] != "eof" and not self.peek("UNION"):
            if self.peek("OPTIONAL", "MATCH"):
                opt = self.accept("OPTIONAL"); self.expect("MATCH")
                pats = self.patterns()
                cl.append(("match", opt, pats, self.conjuncts(self.expr()) if self.accept("WHERE") else []))
            elif self.accept("UNWIND"):
                e = self.expr(); self.expect("AS"); cl.append(("unwind", e, self.next()))
            elif self.peek("WITH", "RETURN"):
                cl.append(self.projection(self.next().upper() == "RETURN"))
            elif self.accept("SET"):
                items = []
                while True:
                    var = self.next(); self.expect("."); prop = self.next(); self.expect("=")
                    items.append((var, prop, self.expr()))
                    if not self.accept(","):
                        break
                cl.append(("set", items))
            elif self.peek("MERGE", "CREATE"):
                kind = self.next().lower(); cl.append((kind, self.patterns()))
            elif self.peek("DETACH", "DELETE"):
                self.accept("DETACH"); self.expect("DELETE"); names = [self.next()]
                while self.accept(","):
                    names.append(self.next())
                cl.append(("delete", names))
            else:
                raise ValueError(f"Cypher local : clause non prise en charge « {self.t[self.i][1]} »")
        return cl

    def projection(self, final):
        distinct = self.accept("DISTINCT"); items = []
        while True:
            a = self.t[self.i][2]; e = self.expr(); b = self.t[self.i - 1][3]
            items.append((self.next() if self.accept("AS") else self.text[a:b], e))
            if not self.accept(","):
                break
        order, limit, where = [], None, None
        if self.accept("ORDER"):
            self.expect("BY")
            while True:
                e = self.expr(); desc = self.accept("DESC")
                if not desc:
                    self.accept("ASC")
                order.append((e, desc))
                if not self.accept(","):
                    break
        if self.accept("LIMIT"):
            limit = self.expr()
        if self.accept("WHERE"):
            where = self.expr()
        return ("project", final, distinct, items, order, limit, where)

    # ---- motifs
    def patterns(self):
        out = [self.pattern()]
        while self.accept(","):
            out.append(self.pattern())
        return out

    def pattern(self):
        nodes, rels = [self.node()], []
        while self.peek("-") or (self.peek("<") and self.peek("-", k=1)):
            left = self.accept("<"); self.expect("-")
            var, types, lo, hi, props = None, (), 1, 1, {}
            if self.accept("["):
                if self.t[self.i][0] == "id":
                    var = self.next()
                if self.accept(":"):
                    types = [self.next()]
                    while self.accept("|"):
                        self.accept(":"); types.append(self.next())
                if self.accept("*"):
                    lo = int(self.next()); self.expect(".."); hi = int(self.next())
                props = self.props(); self.expect("]")
            self.expect("-"); right = self.accept(">")
            rels.append((var, tuple(types), "in" if left else "out" if right else "any", lo, hi, props))
            nodes.append(self.node())
        return nodes, rels

    def node(self):
        self.expect("("); var = label = None
        if self.t[self.i][0] == "id":
            var = self.next()
        if self.accept(":"):
            label = self.next()
        props = self.props(); self.expect(")")
        return var or f"#{self.i}", label, props

    def props(self):
        out = {}
        if self.accept("{"):
            while not self.accept("}"):
                k = self.next(); self.expect(":"); out[k] = self.expr(); self.accept(",")
        return out

    # ---- expressions : tuples (opérateur, arguments...)
    def conjuncts(self, e):
        return self.conjuncts(e[1]) + self.conjuncts(e[2]) if e[0] == "and" else [e]

    def expr(self):
        e = self.and_()
        while self.accept("OR"):
            e = ("or", e, self.and_())
        return e

    def and_(self):
        e = self.not_()
        while self.accept("AND"):
            e = ("and", e, self.not_())
        return e

    def not_(self):
        return ("not", self.not_()) if self.accept("NOT") else self.comparison()

    def comparison(self):
        e = self.postfix()
        if self.accept("IS"):
            neg = self.accept("NOT"); self.expect("NULL")
            return ("notnull" if neg else "isnull", e)
        for op in ("=", "<>", "<=", ">=", "<", ">", "IN", "CONTAINS"):
            if self.accept(op):
                return (op, e, self.postfix())
        return e

    def postfix(self):
        e = self.atom()
        while True:
            if self.accept("."):
                e = ("prop", e, ("lit", self.next()))
            elif self.accept("["):
                e = ("prop", e, self.expr()); self.expect("]")
            else:
                return e

    def atom(self):
        kind, v, *_ = self.t[self.i]
        if kind == "num":
            self.i += 1; return ("lit", float(v) if "." in v else int(v))
        if kind == "str":
            self.i += 1; return ("lit", v[1:-1])
        if kind == "par":
            self.i += 1; return ("param", v[1:])
        if self.accept("("):
            e = self.expr(); self.expect(")"); return e
        if self.accept("["):
            xs = []
            while not self.accept("]"):
                xs.append(self.expr()); self.accept(",")
            return ("list", xs)
        if kind != "id":
            raise ValueError(f"Cypher local : expression inattendue « {v} »")
        up = v.upper()
        if up in ("TRUE", "FALSE", "NULL"):
            self.i += 1; return ("lit", {"TRUE": True, "FALSE": False, "NULL": None}[up])
        if up == "CASE":
            self.i += 1
            subj = None if self.peek("WHEN") else self.expr()
            whens, other = [], ("lit", None)
            while self.accept("WHEN"):
                c = self.expr(); self.expect("THEN")
                whens.append((c if subj is None else ("=", subj, c), self.expr()))
            if self.accept("ELSE"):
                other = self.expr()
            self.expect("END")
            return ("case", whens, other)
        if up in ("COUNT", "EXISTS") and self.peek("{", k=1):
            self.i += 2; self.accept("MATCH")
            pats = self.patterns()
            conj = self.conjuncts(self.expr()) if self.accept("WHERE") else []
            self.expect("}")
            return ("sub", up, pats, conj)
        if self.peek("(", k=1):
            self.i += 2; fn = v.lower()
            if fn == "any":
                var = self.next(); self.expect("IN"); xs = self.expr(); self.expect("WHERE")
                cond = self.expr(); self.expect(")")
                return ("any", var, xs, cond)
            distinct = self.accept("DISTINCT")
            if self.accept("*"):
                self.expect(")"); return ("agg", fn, False, None)
            args = []
            while not self.accept(")"):
                args.append(self.expr()); self.accept(",")
            return ("agg", fn, distinct, args[0]) if fn in _AGG else ("fn", fn, args)
        self.i += 1
        return ("var", v)


def _vars(e, out=None):
    """Variables citées dans une expression (pour appliquer les filtres au plus tôt)."""
    out = set() if out is None else out
    if isinstance(e, tuple) and e and e[0] == "var":
        out.add(e[1])
    elif isinstance(e, tuple) and e and e[0] == "sub":
        for nodes, _ in e[2]:
            out.update(n[0] for n in nodes if not n[0].startswith("#"))
        # variables locales à la sous-requête : filtre évalué en fin de motif
        out.add("*")
    elif isinstance(e, (tuple, list)):
        for x in e:
            _vars(x, out)
    return out


@lru_cache(maxsize=512)
def _parse(text):
    return _Parser(text).query()


def _hashable(v):
    if isinstance(v, list):
        return tuple(_hashable(x) for x in v)
    if isinstance(v, dict):
        return tuple(sorted((k, _hashable(x)) for k, x in v.items()))
    return v


# ---------------------------------------------------------- exécution ---
class LocalKG:
    engine = "Graphe local"
    uri = ""

    def __init__(self, state=STATE):
        from .kg import NODES, RELS, _clean, _read
        self.pk = {lbl: pk for lbl, (_, pk, _) in NODES.items()}
        self.nodes = {lbl: {} for lbl in NODES}
        self.aliases = {}  # elementId Neo4j -> elementId local
        self._n, self._lock, self._state = 0, threading.RLock(), state
        self._csv = {}

        def rows(csv):
            if csv not in self._csv:
                self._csv[csv] = _read(csv)
            return self._csv[csv]
        for lbl, (csv, pk, props) in NODES.items():
            df = rows(csv)
            for r in _clean(df[[c for c in props if c in df.columns]]).to_dict("records"):
                self._node(lbl, r[pk], r)
        for rtype, pairs in RELS.items():
            for a, b, csv, cf, ct, props in pairs:
                if not csv:
                    continue
                df = rows(csv); cols = [c for c in props if c in df.columns]
                vals = _clean(df[cols]).to_dict("records") if cols else [{}] * len(df)
                for x, y, p in zip(df[cf], df[ct], vals):
                    na, nb = self.nodes[a].get(x), self.nodes[b].get(y)
                    if na and nb:
                        self._rel(rtype, na, nb, p)
        del self._csv
        if state and state.exists():
            self.load_state(json.loads(state.read_text(encoding="utf-8")))

    # ---- stockage
    def _node(self, label, key, props):
        n = self.nodes[label][key] = Node(label, key, {k: v for k, v in props.items() if v is not None})
        return n

    def _rel(self, rtype, a, b, props):
        self._n += 1
        r = Rel(rtype, a, b, {k: v for k, v in props.items() if v is not None}, f"r{self._n}")
        a.out.setdefault(rtype, {})[r] = None
        b.inc.setdefault(rtype, {})[r] = None
        return r

    def _drop(self, x):
        if isinstance(x, Rel):
            x.a.out.get(x.type, {}).pop(x, None); x.b.inc.get(x.type, {}).pop(x, None)
        elif isinstance(x, Node):
            for d in (x.out, x.inc):
                for rels in list(d.values()):
                    for r in list(rels):
                        self._drop(r)
            self.nodes[x.label].pop(x.key, None)

    def by_eid(self, eid):
        lbl, _, key = self.aliases.get(eid, str(eid)).partition(":")
        return self.nodes.get(lbl, {}).get(key)

    # ---- état modifiable (itinéraires, tronçons)
    def dump_state(self):
        nodes = [[lbl, n.props] for lbl in DYNAMIC for n in self.nodes[lbl].values()]
        rels = [[lbl, n.key, t, r.b.label, r.b.key, r.props] for lbl in DYNAMIC for n in self.nodes[lbl].values()
                for t, rs in n.out.items() for r in rs]
        return dict(nodes=nodes, rels=rels)

    def load_state(self, st):
        with self._lock:
            for lbl in DYNAMIC:
                for n in list(self.nodes[lbl].values()):
                    self._drop(n)
            for lbl, props in st["nodes"]:
                self._node(lbl, props[self.pk[lbl]], props)
            for la, ka, t, lb, kb, props in st["rels"]:
                a, b = self.nodes[la].get(ka), self.nodes[lb].get(kb)
                if a and b:
                    self._rel(t, a, b, props)

    def save_state(self):
        if not self._state:
            return
        with self._lock:
            txt = json.dumps(self.dump_state(), ensure_ascii=False, separators=(",", ":"))
            self._state.parent.mkdir(parents=True, exist_ok=True)
            tmp = self._state.with_suffix(".tmp")
            tmp.write_text(txt, encoding="utf-8"); tmp.replace(self._state)

    # ---- évaluation
    def _ev(self, e, row, P):
        op = e[0]
        if op == "lit":
            return e[1]
        if op == "var":
            if e[1] not in row:
                raise ValueError(f"Cypher local : variable inconnue « {e[1]} »")
            return row[e[1]]
        if op == "param":
            return P[e[1]]
        if op == "prop":
            o, k = self._ev(e[1], row, P), self._ev(e[2], row, P)
            if o is None or k is None:
                return None
            if isinstance(o, (Node, Rel)):
                return o.props.get(k)
            if isinstance(o, dict):
                return o.get(k)
            return o[k] if -len(o) <= k < len(o) else None
        if op in ("and", "or"):
            a, b = self._ev(e[1], row, P), self._ev(e[2], row, P)
            stop = op == "or"
            if a is stop or b is stop:
                return stop
            return None if a is None or b is None else not stop
        if op == "not":
            a = self._ev(e[1], row, P)
            return None if a is None else not a
        if op == "isnull":
            return self._ev(e[1], row, P) is None
        if op == "notnull":
            return self._ev(e[1], row, P) is not None
        if op in ("=", "<>", "<", ">", "<=", ">=", "IN", "CONTAINS"):
            a, b = self._ev(e[1], row, P), self._ev(e[2], row, P)
            if a is None or b is None:
                return None
            if op == "=":
                return a == b
            if op == "<>":
                return a != b
            if op == "IN":
                return a in b
            if op == "CONTAINS":
                return b in a
            try:
                return a < b if op == "<" else a > b if op == ">" else a <= b if op == "<=" else a >= b
            except TypeError:
                return None
        if op == "list":
            return [self._ev(x, row, P) for x in e[1]]
        if op == "case":
            for c, v in e[1]:
                if self._ev(c, row, P) is True:
                    return self._ev(v, row, P)
            return self._ev(e[2], row, P)
        if op == "any":
            return any(self._ev(e[3], {**row, e[1]: x}, P) is True for x in self._ev(e[2], row, P) or [])
        if op == "sub":
            it = self._match(e[2], e[3], row, P)
            return sum(1 for _ in it) if e[1] == "COUNT" else next(it, None) is not None
        if op == "fn":
            a = [self._ev(x, row, P) for x in e[2]]
            f = e[1]
            if f == "coalesce":
                return next((x for x in a if x is not None), None)
            if a[0] is None:
                return None
            if f == "elementid":
                return a[0].eid
            if f == "labels":
                return [a[0].label]
            if f == "type":
                return a[0].type
            if f == "properties":
                return dict(a[0].props)
            if f == "tolower":
                return a[0].lower()
            if f == "tostring":
                return str(a[0]).lower() if isinstance(a[0], bool) else str(a[0])
        raise ValueError(f"Cypher local : fonction non prise en charge « {e[1]} »")

    # ---- motifs
    def _anchor_ids(self, var, conj, row, P):
        """Nœuds désignés par elementId(var) = x ou elementId(var) IN xs, si un tel filtre existe."""
        for c in conj:
            if c[0] in ("=", "IN") and c[1] == ("fn", "elementid", [("var", var)]) and _vars(c[2]) <= set(row):
                v = self._ev(c[2], row, P)
                found = [self.by_eid(x) for x in ([v] if c[0] == "=" else v)]
                return list(dict.fromkeys(n for n in found if n))
        return None

    def _candidates(self, node, conj, row, P):
        var, label, props = node
        if var in row:
            return [row[var]] if row[var] is not None else []
        ids = self._anchor_ids(var, conj, row, P)
        if ids is not None:
            return ids
        if label:
            pk = self.pk.get(label)
            if pk in props:
                n = self.nodes[label].get(self._ev(props[pk], row, P))
                return [n] if n else []
            return list(self.nodes.get(label, {}).values())
        return [n for d in self.nodes.values() for n in d.values()]

    def _fits(self, node, n, row, P):
        var, label, props = node
        if var in row and row[var] is not n:
            return False
        return (not label or n.label == label) and all(n.props.get(k) == self._ev(v, row, P) for k, v in props.items())

    def _steps(self, n, types, direction):
        for d, side in ((n.out, "out"), (n.inc, "in")):
            if direction in (side, "any"):
                for t in types or list(d):
                    for r in list(d.get(t, ())):
                        if side == "in" and direction == "any" and r.a is r.b:
                            continue
                        yield r, (r.b if side == "out" else r.a)

    def _match(self, pats, conj, row, P):
        names = {n[0] for nodes, _ in pats for n in nodes} | {r[0] for _, rels in pats for r in rels if r[0]} | set(row)
        # aliases elementId portés par les paramètres : comparés après traduction
        conj = [(c, _vars(c)) for c in conj]
        raw = [c for c, _ in conj]

        def check(new, before):
            for c, vs in conj:
                if "*" in vs:
                    continue
                if vs <= set(new) and not (vs <= before) and self._test(c, new, P) is not True:
                    return False
            return True

        def chain(k, cur, used):
            if k == len(pats):
                if all(self._test(c, cur, P) is True for c, vs in conj if "*" in vs or not vs):
                    yield cur
                return
            nodes, rels = pats[k]

            def cost(i):
                var, label, props = nodes[i]
                if var in cur:
                    return 0
                if self._anchor_ids(var, raw, cur, P) is not None or (label and self.pk.get(label) in props):
                    return 1
                return len(self.nodes.get(label, ())) + 2 if label else 10 ** 9
            s = min(range(len(nodes)), key=cost)
            plan = [(i, i + 1, False) for i in range(s, len(nodes) - 1)] + [(i, i - 1, True) for i in range(s, 0, -1)]

            def walk(j, cur, used, at):
                if j == len(plan):
                    yield from chain(k + 1, cur, used)
                    return
                i, to, back = plan[j]
                var, types, direction, lo, hi, props = rels[min(i, to)]
                if back:
                    direction = {"in": "out", "out": "in", "any": "any"}[direction]

                def hop(n, used, depth, last):
                    if lo <= depth:
                        yield n, used, last
                    if depth < hi:
                        for r, m in self._steps(n, types, direction):
                            if r not in used and all(r.props.get(a) == self._ev(b, cur, P) for a, b in props.items()):
                                yield from hop(m, used | {r}, depth + 1, r)
                for m, used2, r in hop(at[i], used, 0, None):
                    if var and cur.get(var, r) is not r:
                        continue
                    if self._fits(nodes[to], m, cur, P):
                        new = {**cur, nodes[to][0]: m}
                        if var:
                            new[var] = r
                        if check(new, set(cur)):
                            yield from walk(j + 1, new, used2, {**at, to: m})
            for n in self._candidates(nodes[s], raw, cur, P):
                if self._fits(nodes[s], n, cur, P):
                    new = {**cur, nodes[s][0]: n}
                    if check(new, set(cur)):
                        yield from walk(0, new, used, {s: n})
        for c, vs in conj:
            unknown = vs - names - {"*"}
            if unknown and "any" not in str(c):
                raise ValueError(f"Cypher local : variable inconnue {sorted(unknown)}")
        yield from chain(0, dict(row), frozenset())

    def _test(self, c, row, P):
        return self._ev(c, row, P)

    # ---- clauses
    def _project(self, cl, rows, P):
        _, final, distinct, items, order, limit, where = cl
        pairs = []
        if any(e[0] == "agg" for _, e in items):
            groups = {}
            for r in rows:
                vals = [None if e[0] == "agg" else self._ev(e, r, P) for _, e in items]
                groups.setdefault(tuple(_hashable(v) for v in vals), (vals, []))[1].append(r)
            if not groups and all(e[0] == "agg" for _, e in items):
                groups[()] = ([None] * len(items), [])
            for vals, rs in groups.values():
                out = {}
                for (name, e), v in zip(items, vals):
                    if e[0] == "agg":
                        _, fn, dist, arg = e
                        xs = [1] * len(rs) if arg is None else [x for x in (self._ev(arg, r, P) for r in rs) if x is not None]
                        if dist:
                            xs = list({_hashable(x): x for x in xs}.values())
                        v = {"count": len, "collect": list, "sum": sum, "min": lambda z: min(z, default=None),
                             "max": lambda z: max(z, default=None)}[fn](xs)
                    out[name] = v
                pairs.append((out, out))
        else:
            for r in rows:
                out = {name: self._ev(e, r, P) for name, e in items}
                pairs.append((out, {**r, **out}))
        if distinct:
            seen = {}
            for o, env in pairs:
                seen.setdefault(tuple(_hashable(v) for v in o.values()), (o, env))
            pairs = list(seen.values())
        for e, desc in reversed(order):
            def key(p):
                v = self._ev(e, p[1], P)
                return (v is None, 0 if v is None else v)
            pairs.sort(key=key, reverse=desc)
        if limit is not None:
            pairs = pairs[:self._ev(limit, {}, P)]
        res = [o for o, _ in pairs]
        return res if where is None else [r for r in res if self._ev(where, r, P) is True]

    def _write_path(self, pat, row, P, merge):
        nodes, rels = pat
        cur = dict(row)
        if merge and next(self._match([pat], [], cur, P), None) is not None:
            return next(self._match([pat], [], cur, P))
        for var, label, props in nodes:
            if var not in cur:
                vals = {k: self._ev(v, row, P) for k, v in props.items()}
                cur[var] = self._node(label, vals[self.pk[label]], vals)
        for i, (var, types, direction, _, _, props) in enumerate(rels):
            a, b = cur[nodes[i][0]], cur[nodes[i + 1][0]]
            if direction == "in":
                a, b = b, a
            r = self._rel(types[0], a, b, {k: self._ev(v, row, P) for k, v in props.items()})
            if var:
                cur[var] = r
        return cur

    def _single(self, clauses, P):
        rows, cols = [{}], []
        for cl in clauses:
            op = cl[0]
            if op == "match":
                _, opt, pats, conj = cl
                new = []
                names = [n[0] for nodes, _ in pats for n in nodes] + [r[0] for _, rels in pats for r in rels if r[0]]
                for r in rows:
                    found = list(self._match(pats, conj, r, P))
                    if not found and opt:
                        found = [{**{n: None for n in names}, **r}]
                    new += found
                rows = new
            elif op == "unwind":
                rows = [{**r, cl[2]: x} for r in rows for x in (self._ev(cl[1], r, P) or [])]
            elif op == "project":
                rows = self._project(cl, rows, P)
                if cl[1]:
                    cols = [n for n, _ in cl[3]]
            elif op == "set":
                for r in rows:
                    for var, prop, e in cl[1]:
                        v = self._ev(e, r, P)
                        if v is None:
                            r[var].props.pop(prop, None)
                        else:
                            r[var].props[prop] = v
            elif op in ("merge", "create"):
                for pat in cl[1]:
                    rows = [self._write_path(pat, r, P, op == "merge") for r in rows]
            elif op == "delete":
                for r in rows:
                    for n in cl[1]:
                        self._drop(r[n])
        return rows, cols

    def run(self, q, params=None):
        P = dict(params or {})
        if self.aliases:  # identifiants obtenus de Neo4j avant la bascule
            def tr(v):
                if isinstance(v, str):
                    return self.aliases.get(v, v)
                return [tr(x) for x in v] if isinstance(v, (list, tuple)) else v
            P = {k: tr(v) for k, v in P.items()}
        with self._lock:
            parts = _parse(q)
            rows, cols = self._single(parts[0], P)
            if len(parts) > 1:
                for p in parts[1:]:
                    rows = rows + self._single(p, P)[0]
                rows = list({tuple(_hashable(r[c]) for c in cols): r for r in reversed(rows)}.values())[::-1]
            if not cols:
                return pd.DataFrame()
            return pd.DataFrame([[r[c] for c in cols] for r in rows], columns=cols)
