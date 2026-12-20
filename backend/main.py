"""API FastAPI : relie le tableau de bord React au graphe Neo4j et aux modèles de recherche opérationnelle.

Lancement (depuis la racine du projet) :
    uvicorn backend.main:app --reload --port 8000
Documentation interactive : http://localhost:8000/docs
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from backend.routers import system, aircraft, network, itineraries, optimize, graph, validation

app = FastAPI(title="AeroNav API", version="1.0.0",
              description="Graphe de connaissances Neo4j + recherche opérationnelle pour la navigation aérienne")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173",
                                                  "http://localhost:3000", "http://127.0.0.1:3000"],
                   allow_methods=["*"], allow_headers=["*"])
for r in (system, aircraft, network, itineraries, optimize, graph, validation):
    app.include_router(r.router)


@app.exception_handler(RuntimeError)
async def runtime_error(_: Request, exc: RuntimeError):
    return JSONResponse(status_code=503, content={"detail": str(exc)})
