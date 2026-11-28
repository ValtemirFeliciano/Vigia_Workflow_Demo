"""
Gera duas versões do painel:
1. frontend/dist/painel_demo.html (estática offline, com snapshot real do DemoRunner embutido).
2. backend/static/index.html (servida pelo FastAPI em modo servidor demo).
"""
import json
import os
import sys
import tempfile
from pathlib import Path

AQUI = Path(__file__).resolve().parent
REPO_ROOT = AQUI.parent.parent
sys.path.insert(0, str(REPO_ROOT / "backend"))

modelo_txt = (AQUI / "modelo.html").read_text(encoding="utf-8")

# Gera snapshot real do DemoRunner em diretório temporário para evitar drift
with tempfile.TemporaryDirectory() as tmpdir:
    tmp_path = Path(tmpdir)
    os.environ["VIGIA_FILA_ROOT"] = str(tmp_path / "fila")
    os.environ["VIGIA_DIR_DB"] = str(tmp_path / "db")
    os.environ["VIGIA_DB_PATH"] = str(tmp_path / "db" / "historico_vigia.db")

    from bot.demo_runner import DemoRunner  # noqa: E402
    from bot.pipeline.vigia_worker_core import LOG_BUFFER  # noqa: E402

    res = DemoRunner.executar_cenario()
    snapshot = {
        "contagens": res["contagens"],
        "sites": res["sites"],
        "logs": list(LOG_BUFFER),
    }

mock_js = f"window.VIGIA_STATIC_DATA = {json.dumps(snapshot, ensure_ascii=False)};"

pagina_mock = (
    modelo_txt
    .replace("/*__BUILD_FLAGS__*/", "window.VIGIA_STATIC_DEMO = true;")
    .replace("/*__MOCK__*/", mock_js)
)
dist_dir = AQUI.parent / "dist"
dist_dir.mkdir(parents=True, exist_ok=True)
(dist_dir / "painel_demo.html").write_text(pagina_mock, encoding="utf-8")

pagina_live = (
    modelo_txt
    .replace("/*__BUILD_FLAGS__*/", "window.VIGIA_STATIC_DEMO = false;")
    .replace("/*__MOCK__*/", "")
)
static_live = REPO_ROOT / "backend" / "static" / "index.html"
static_live.parent.mkdir(parents=True, exist_ok=True)
static_live.write_text(pagina_live, encoding="utf-8")

print(f"ok! Offline: {len(pagina_mock):,} bytes | Live: {len(pagina_live):,} bytes")
