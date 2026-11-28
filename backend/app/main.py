"""
Servidor FastAPI da versão de demonstração do Vigia Workflow.
"""
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse

from bot.demo_runner import DemoRunner
from bot.pipeline import db_vigia as db
from bot.pipeline.vigia_worker_core import LOG_BUFFER, contagens_por_pasta

app = FastAPI(title="Vigia Workflow Demo", version="1.0.0")
STATIC_INDEX = BACKEND_DIR / "static" / "index.html"


@app.get("/", response_class=HTMLResponse)
def index_web_app():
    if STATIC_INDEX.exists():
        return FileResponse(STATIC_INDEX)
    return HTMLResponse("<h1>Vigia Workflow Demo</h1><p>Execute python frontend/fonte/gerar.py</p>")


@app.get("/health")
def health():
    return {"status": "ok", "demo_mode": True}


@app.get("/vigia/estado")
def estado_esteira():
    db.init_db()
    return {
        "contagens": contagens_por_pasta(),
        "sites": db.listar_sites(),
        "logs": list(LOG_BUFFER),
    }


@app.get("/vigia/eventos")
def eventos(site_id: str | None = None):
    db.init_db()
    return {"eventos": db.listar_eventos(site_id)}


@app.post("/demo/executar-cenario")
def demo_executar_cenario():
    return DemoRunner.executar_cenario()


@app.post("/demo/avancar-ciclo")
def demo_avancar_ciclo():
    try:
        return DemoRunner.avancar_ciclo()
    except RuntimeError as exc:
        if "DEMO_NOT_INITIALIZED" in str(exc):
            raise HTTPException(
                status_code=409,
                detail="Cenário demo ainda não inicializado. Execute POST /demo/executar-cenario primeiro.",
            )
        raise
