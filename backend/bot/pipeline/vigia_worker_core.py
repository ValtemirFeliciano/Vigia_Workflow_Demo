"""
Núcleo compartilhado do Worker Vigia (Filas em disco, Logs, Lock de Concorrência).
"""
from __future__ import annotations

import os
import shutil
import threading
import time
from collections import deque
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
FILA_ROOT = Path(os.environ.get("VIGIA_FILA_ROOT", str(REPO_ROOT / "demo_data" / "fila_processamento")))
DIR_ENTRADA = FILA_ROOT / "01_Entrada"
DIR_PENDENCIAS = FILA_ROOT / "02_Pendencias"
DIR_PRONTO = FILA_ROOT / "03_Pronto_para_Envio"
DIR_CONCLUIDOS = FILA_ROOT / "04_Concluidos"
DIR_DB = Path(os.environ.get("VIGIA_DIR_DB", str(REPO_ROOT / "demo_data" / "db")))
LOG_FILE = DIR_DB / "vigia.log"

FILAS_POR_ETAPA: List[Tuple[Path, str]] = [
    (DIR_ENTRADA, "01_Entrada"),
    (DIR_PENDENCIAS, "02_Pendencias"),
    (DIR_PRONTO, "03_Pronto_para_Envio"),
    (DIR_CONCLUIDOS, "04_Concluidos"),
]

LOG_BUFFER: deque = deque(maxlen=2000)
DEMO_LOCK = threading.Lock()


def garantir_diretorios() -> None:
    for d in (DIR_ENTRADA, DIR_PENDENCIAS, DIR_PRONTO, DIR_CONCLUIDOS, DIR_DB):
        d.mkdir(parents=True, exist_ok=True)


def reset_fila_em_disco() -> None:
    """Recria apenas as 4 subpastas de fila, preservando o arquivo SQLite WAL."""
    for d, _ in FILAS_POR_ETAPA:
        if d.exists():
            shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True, exist_ok=True)
    DIR_DB.mkdir(parents=True, exist_ok=True)


def registrar_log(
    nivel: str,
    origem: str,
    mensagem: str,
    operadora: str = "",
    site_id: str = "",
    extra: Optional[dict] = None,
) -> dict:
    agora = datetime.now()
    item = {
        "id": f"log_{int(time.time() * 1000)}_{len(LOG_BUFFER)}",
        "timestamp": agora.strftime("%H:%M:%S"),
        "data_hora": agora.strftime("%d/%m/%Y %H:%M:%S"),
        "nivel": (nivel or "INFO").upper(),
        "origem": (origem or "SISTEMA").upper(),
        "operadora": operadora.upper() if operadora else "",
        "site_id": site_id.upper() if site_id else "",
        "mensagem": str(mensagem),
        "extra": extra or {},
    }
    LOG_BUFFER.append(item)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(
                f"{item['data_hora']} [{item['nivel']}] "
                f"[{item['operadora'] or '-'}] [{item['origem']}] {item['mensagem']}\n"
            )
    except Exception:
        pass
    return item


def contagens_por_pasta() -> Dict[str, int]:
    garantir_diretorios()
    return {
        nome: sum(1 for p in d.iterdir() if p.is_dir())
        for d, nome in FILAS_POR_ETAPA
    }
