"""
Configurações globais da versão de demonstração.
"""
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    REPO_ROOT = Path(__file__).resolve().parent.parent.parent
    load_dotenv(REPO_ROOT / ".env")
except Exception:
    REPO_ROOT = Path(__file__).resolve().parent.parent.parent

SIGNFLOW_SO_EM_ELABORAR_KIT = (
    os.getenv("SIGNFLOW_SO_EM_ELABORAR_KIT", "true").strip().lower()
    in ("1", "true", "sim", "s", "yes")
)
VIGIA_CONFERIR_KIT_MIN = int(os.getenv("VIGIA_CONFERIR_KIT_MIN", "30") or 30)

ESPECIALISTAS_RFI = {
    "ana.silva@towergrid.example",
    "carlos.mendes@towergrid.example",
    "mariana.costa@towergrid.example",
}

OPERADORA_ALFA = "OPERADORA_ALFA"
OPERADORA_BETA = "OPERADORA_BETA"
OPERADORA_GAMA = "OPERADORA_GAMA"
