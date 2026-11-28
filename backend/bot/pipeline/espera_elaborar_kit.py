"""
Regra de bloqueio de envio no SignFlow enquanto o site não atingir 'ELABORAR KIT' no CarrierPortal.
"""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from typing import Optional

from bot.models import classificar_posicao_estagio_portal

MARCADOR = ".aguardando_elaborar_kit_signflow_bloqueado.txt"
LIBERADO = ".elaborar_kit_conferido.txt"
INDICE_ELABORAR_KIT = 8
ENVIAR, AGUARDAR, CONFERIR = "ENVIAR", "AGUARDAR", "CONFERIR"


def decidir(processo: Optional[dict]) -> tuple:
    """Retorna (acao, descricao) conforme estágio no CarrierPortal."""
    if not processo:
        return CONFERIR, "processo não encontrado no CarrierPortal"
    estagio = (processo.get("taskName") or "").strip()
    status = (processo.get("status") or "").strip().lower()
    if status.startswith("cancelad"):
        return CONFERIR, f"processo cancelado no portal (estágio '{estagio}')"
    if status.startswith("conclu"):
        return ENVIAR, f"processo concluído no portal (estágio '{estagio}')"
    zona, indice, _ = classificar_posicao_estagio_portal(estagio)
    if indice >= INDICE_ELABORAR_KIT:
        return ENVIAR, f"estágio '{estagio}'"
    if zona == "POS_LIBERAR_RFI":
        return AGUARDAR, f"estágio '{estagio}'"
    if zona in ("PRE_LIBERAR_RFI", "LIBERAR_RFI"):
        return CONFERIR, f"estágio '{estagio}' (antes de Elaborar Kit)"
    return AGUARDAR, f"estágio '{estagio}' (não mapeado)"


def marcar_aguardando(pasta: Path, situacao: str) -> None:
    (Path(pasta) / MARCADOR).write_text(
        "AGUARDANDO 'ELABORAR KIT' NO CARRIERPORTAL - SIGNFLOW BLOQUEADO\n"
        f"Situação: {situacao}\n"
        f"Conferido em: {datetime.now():%d/%m/%Y %H:%M:%S}\n",
        encoding="utf-8",
    )


def liberado(pasta: Path) -> bool:
    return (Path(pasta) / LIBERADO).exists() and not (Path(pasta) / MARCADOR).exists()


def conferir_pasta(portal_adapter, pasta: Path) -> tuple:
    """Consulta o estágio simulado no CarrierPortal e libera o marcador se >= ELABORAR KIT."""
    meta_file = Path(pasta) / "metadados.json"
    meta = json.loads(meta_file.read_text(encoding="utf-8")) if meta_file.exists() else {}
    sigla = meta.get("site_id") or meta.get("id_operadora") or pasta.name
    proc = portal_adapter.obter_processo(sigla)
    acao, texto = decidir(proc)
    if acao != ENVIAR:
        marcar_aguardando(pasta, texto)
        return acao, texto
    (Path(pasta) / LIBERADO).write_text(
        f"Liberado para SignFlow em {datetime.now():%d/%m/%Y %H:%M:%S}: {texto}\n",
        encoding="utf-8",
    )
    (Path(pasta) / MARCADOR).unlink(missing_ok=True)
    return ENVIAR, texto
