"""
Módulo Gatekeeper (Validador de Entrada Pré-Portal).
Inspeciona os arquivos recebidos na pasta do site e valida se o template de energia (.xlsx) está presente.
"""
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import List, Optional, Tuple

from bot.models import DecisaoEnergia
from bot.rules.excel_parser import processar_template_excel


def extrair_data_e_site_id(nome_pasta: str) -> Tuple[str, Optional[str]]:
    nome = re.sub(r"^[^\w\d]+", "", nome_pasta.strip())

    def _extrair_id(s: str) -> str:
        s = s.strip()
        if "_" in s:
            partes = s.split("_")
            if len(partes) == 2 and len(partes[1]) >= 3:
                return partes[1].strip()
        return s

    m1 = re.match(r"^(\d{1,2})[_\.\-\s](\d{1,2})[_\.\-\s](\d{2,4})[_\.\-\s]+(.+)$", nome)
    if m1:
        dia, mes, ano, site = m1.groups()
        ano = f"20{ano}" if len(ano) == 2 else ano
        return _extrair(site) if False else _extrair_id(site), f"{dia.zfill(2)}/{mes.zfill(2)}/{ano}"

    m2 = re.match(r"^(.+)[_\.\-\s]+(\d{1,2})[_\.\-\s](\d{1,2})[_\.\-\s](\d{2,4})$", nome)
    if m2:
        site, dia, mes, ano = m2.groups()
        ano = f"20{ano}" if len(ano) == 2 else ano
        return _extrair_id(site), f"{dia.zfill(2)}/{mes.zfill(2)}/{ano}"

    return _extrair_id(nome), None


@dataclass
class ResultadoGatekeeper:
    site_id: str
    valido: bool
    motivo_bloqueio: str = ""
    template_path: Optional[Path] = None
    decisao_energia: Optional[DecisaoEnergia] = None
    arquivos_anexos: List[Path] = field(default_factory=list)
    data_rfi: Optional[str] = None
    id_detentora: Optional[str] = None
    id_operadora: Optional[str] = None


def validar_pasta_site(pasta_site: Path) -> ResultadoGatekeeper:
    """Inspeciona a pasta de um site para determinar se pode seguir na esteira."""
    site_id, data_rfi_pasta = extrair_data_e_site_id(pasta_site.name)
    id_detentora = None
    id_operadora = None

    meta_json = pasta_site / "metadados.json"
    if meta_json.exists():
        try:
            meta = json.loads(meta_json.read_text(encoding="utf-8"))
            data_rfi_pasta = meta.get("data_aprovacao_rfi") or data_rfi_pasta
            id_detentora = meta.get("id_towergrid") or meta.get("id_detentora")
            id_operadora = meta.get("id_operadora") or meta.get("site_id")
        except Exception:
            pass

    planilhas = sorted(p for p in pasta_site.iterdir() if p.is_file() and p.suffix.lower() == ".xlsx")
    outros = sorted(p for p in pasta_site.iterdir() if p.is_file() and p.suffix.lower() != ".xlsx" and not p.name.startswith("."))

    for xlsx in planilhas:
        try:
            decisao = processar_template_excel(xlsx)
            return ResultadoGatekeeper(
                site_id=decisao.site_id or id_operadora or site_id,
                valido=True,
                template_path=xlsx,
                decisao_energia=decisao,
                arquivos_anexos=outros,
                data_rfi=decisao.data_rfi or data_rfi_pasta,
                id_detentora=id_detentora,
                id_operadora=id_operadora or site_id,
            )
        except Exception:
            continue

    return ResultadoGatekeeper(
        site_id=id_operadora or site_id,
        valido=False,
        motivo_bloqueio="Template de energia (.xlsx) ausente ou inválido na pasta do site.",
        arquivos_anexos=outros,
        data_rfi=data_rfi_pasta,
        id_detentora=id_detentora,
        id_operadora=id_operadora or site_id,
    )
