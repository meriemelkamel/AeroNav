"""Étape 2 — Chargement du graphe de connaissances dans Neo4j.

Prérequis : Neo4j démarré + fichier .env (NEO4J_URI, NEO4J_USER, NEO4J_PASSWORD).
Usage : python scripts/load_kg.py          (ajoute / met à jour, idempotent grâce à MERGE)
        python scripts/load_kg.py --reset  (vide d'abord la base)
"""
import sys, os, shutil, time, argparse
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.kg import connect, NODES, RELS, _read_env

if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("--reset", action="store_true")
    args = ap.parse_args()
    _read_env()
    t = time.time()
    if os.environ.get("KG_BACKEND", "").lower() == "kuzu":
        from src.kg import KuzuKG
        p = Path(KuzuKG.__init__.__defaults__[0])
        if p.exists():
            shutil.rmtree(p) if p.is_dir() else p.unlink()
    kg = connect(fallback=False)
    print("Connexion :", kg.engine, getattr(kg, "uri", ""))
    if args.reset:
        kg.reset(); print("Base vidée.")
    kg.build()
    for label in NODES:
        n = kg.run(f"MATCH (n:{label}) RETURN count(n) AS n").iloc[0, 0]
        print(f"  {label:16s} {n:6d} nœuds")
    for r in RELS:
        n = kg.run(f"MATCH ()-[e:{r}]->() RETURN count(e) AS n").iloc[0, 0]
        print(f"  {r:16s} {n:6d} relations")
    print(f"Graphe chargé en {time.time() - t:.1f} s")
