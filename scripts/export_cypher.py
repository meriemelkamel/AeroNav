"""Génère les scripts Cypher pour Neo4j (schéma, import LOAD CSV, catalogue de requêtes).
Usage : python scripts/export_cypher.py  -> neo4j/*.cypher
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.kg import NODES, RELS
from src.queries import Q
from src import config as C

OUT = C.ROOT / "neo4j"; OUT.mkdir(exist_ok=True)
CAST = {"DOUBLE": "toFloat", "INT64": "toInteger", "BOOLEAN": "toBoolean", "STRING": ""}


def conv(col, t):
    f = CAST[t]
    return f"{f}(row.{col})" if f else f"row.{col}"


schema = ["// Contraintes d'unicité (Neo4j 5)"]
for label, (_, pk, _) in NODES.items():
    schema.append(f"CREATE CONSTRAINT {label.lower()}_pk IF NOT EXISTS FOR (n:{label}) REQUIRE n.{pk} IS UNIQUE;")
(OUT / "01_schema.cypher").write_text("\n".join(schema) + "\n", encoding="utf-8")

imp = ["// Neo4j Browser : préfixer chaque bloc « CALL { ... } IN TRANSACTIONS » par :auto (cypher-shell : tel quel).",
       "// Import des CSV de data/processed/ : copier ces fichiers dans le dossier import/ de Neo4j",
       "// (ou adapter l'URL file:///). Alternative : python scripts/load_kg.py (pilote Python).", ""]
import csv as _csv


def header(name):
    with open(C.PROC / f"{name}.csv", encoding="utf-8") as f:
        return next(_csv.reader(f))


for label, (csv, pk, props) in NODES.items():
    cols = header(csv)
    sets = ",\n    ".join(f"n.{k} = {conv(k, t)}" for k, t in props.items() if k != pk and k in cols)
    imp.append(f"// {label}\nLOAD CSV WITH HEADERS FROM 'file:///{csv}.csv' AS row\n"
               f"CALL {{ WITH row MERGE (n:{label} {{{pk}: row.{pk}}})\n  SET {sets} }} IN TRANSACTIONS OF 5000 ROWS;\n")
for rtype, pairs in RELS.items():
    for a, b, csv, cf, ct, props in pairs:
        if not csv:
            continue
        pka, pkb = NODES[a][1], NODES[b][1]
        cols = header(csv)
        setp = ""
        if any(k in cols for k in props):
            setp = "\n  SET " + ", ".join(f"r.{k} = {conv(k, t)}" for k, t in props.items() if k in cols)
        imp.append(f"// {a} -[:{rtype}]-> {b}\nLOAD CSV WITH HEADERS FROM 'file:///{csv}.csv' AS row\n"
                   f"CALL {{ WITH row MATCH (x:{a} {{{pka}: row.{cf}}}), (y:{b} {{{pkb}: row.{ct}}})\n"
                   f"  MERGE (x)-[r:{rtype}]->(y){setp} }} IN TRANSACTIONS OF 5000 ROWS;\n")
(OUT / "02_import.cypher").write_text("\n".join(imp), encoding="utf-8")

qs = ["// Catalogue des requêtes Cypher utilisées par le tableau de bord et les solveurs.",
      "// Paramètres d'exemple (Neo4j Browser) :",
      "// :param ac => 'A359'; :param fl => 350; :param icao => 'LFPO'; :param disabled => ['-'];",
      "// :param rid => 'VOL_CDG_DXB'; :param season => 'hiver'", ""]
for name, (cat, desc, text) in Q.items():
    qs.append(f"// [{cat}] {name} — {desc}\n{text};\n")
(OUT / "03_queries.cypher").write_text("\n".join(qs), encoding="utf-8")
print("neo4j/01_schema.cypher, 02_import.cypher, 03_queries.cypher générés")
