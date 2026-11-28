"""
Leitor e analisador de templates de energia em formato Excel (.xlsx).
"""
import datetime
from pathlib import Path
from typing import Optional

import openpyxl

from bot.models import DadosTemplateEnergia, DecisaoEnergia
from bot.rules.energy_rules import decidir_tipo_energia, normalizar_texto, normalizar_valor_campo

ROTULOS_TEMPLATE = {
    "concessionaria cooperativa", "concessionaria", "cooperativa", "concessionaria cooperativa terceiros",
    "fornecedor de energia", "fornecedor energia", "tipo fornecimento de energia", "tipo fornecimento",
    "titularidade uc", "titularidade", "titular", "titular uc", "cnpj cpf titular uc",
    "numero do medidor", "numero medidor", "medidor", "n do medidor", "n medidor",
    "unidade consumidora", "uc", "numero da uc", "numero uc",
    "tipo de ligacao", "tipo ligacao", "ligacao", "tipo do medidor", "tipo de energia", "terceiros",
}


def _chave_comparacao(texto: str) -> str:
    return " ".join(normalizar_texto(texto).split())


def eh_rotulo(valor, rotulo_linha: str = "") -> bool:
    """True quando o valor lido é um rótulo do template e não um dado preenchido."""
    if valor is None:
        return False
    bruto = str(valor).strip()
    if not bruto:
        return False
    if bruto.endswith(":"):
        return True
    norm = _chave_comparacao(bruto)
    if not norm:
        return False
    return norm in ROTULOS_TEMPLATE or (bool(rotulo_linha) and norm == _chave_comparacao(rotulo_linha))


def extrair_dados_template_excel(caminho_excel: Path) -> DadosTemplateEnergia:
    """Lê a planilha Excel (.xlsx) de energia e extrai os campos normalizados."""
    wb = openpyxl.load_workbook(caminho_excel, data_only=True)

    ws = None
    for nome_aba in ["template medidor", "Template Medidor", "MEDIDOR", "Template"]:
        if nome_aba in wb.sheetnames:
            ws = wb[nome_aba]
            break
    if ws is None:
        for s in wb.sheetnames:
            if "medidor" in s.lower() or "energia" in s.lower():
                ws = wb[s]
                break
    if ws is None:
        ws = wb.active

    dados_brutos = {}
    for row in ws.iter_rows(values_only=True):
        if not row:
            continue
        if len(row) >= 3 and row[1] is not None and str(row[1]).strip() != "":
            rotulo_b = normalizar_texto(str(row[1]))
            valor_c = str(row[2]).strip() if row[2] is not None else ""
            if rotulo_b and rotulo_b not in dados_brutos:
                dados_brutos[rotulo_b] = valor_c
        if len(row) >= 2 and row[0] is not None and str(row[0]).strip() != "":
            rotulo_a = normalizar_texto(str(row[0]))
            valor_b = str(row[1]).strip() if row[1] is not None else ""
            if rotulo_a and not rotulo_a.isdigit() and rotulo_a not in dados_brutos:
                dados_brutos[rotulo_a] = valor_b

    wb.close()

    def buscar_campo(*palavras_chave, excluir=(), rejeitar_rotulo=False) -> Optional[str]:
        for chave, val in dados_brutos.items():
            if any(exc in chave for exc in excluir):
                continue
            if all(p in chave for p in palavras_chave):
                if rejeitar_rotulo and eh_rotulo(val, chave):
                    continue
                return val
        return None

    def extrair_prioritario(buscas: list) -> str:
        for item in buscas:
            if isinstance(item, tuple) and len(item) == 2 and isinstance(item[0], (tuple, list)):
                palavras, excl = item
            elif isinstance(item, (tuple, list)):
                palavras, excl = item, ()
            else:
                palavras, excl = (item,), ()
            res = buscar_campo(*palavras, excluir=excl, rejeitar_rotulo=True)
            if res is not None:
                return res
        return ""

    def formatar_data(val) -> Optional[str]:
        if not val:
            return None
        if isinstance(val, (datetime.datetime, datetime.date)):
            return val.strftime("%d/%m/%Y")
        val_str = str(val).strip()
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%Y/%m/%d"):
            try:
                return datetime.datetime.strptime(val_str[:19].strip(), fmt).strftime("%d/%m/%Y")
            except Exception:
                pass
        return val_str or None

    sigla_operadora = extrair_prioritario([("sigla", "operadora"), ("sigla", "site"), ("site",)])
    titular = extrair_prioritario([("titularidade",), ("titular",)])
    tipo_declarado = extrair_prioritario([("tipo", "ligacao"), ("tipo", "liga"), ("ligacao",), ("tipo", "energia")])
    numero_uc = extrair_prioritario([
        (("unidade", "consumidora"), ()),
        (("uc",), ("titular", "cnpj", "cpf", "titularidade")),
    ])
    numero_medidor = extrair_prioritario([
        (("numero", "medidor"), ()),
        (("medidor",), ("endereco", "capacidade", "tensao", "tipo", "situacao")),
    ])
    concessionaria = extrair_prioritario([("fornecedor", "energia"), ("concessionaria",)])
    tipo_fornecimento = buscar_campo("tipo", "fornecimento")
    id_detentora = buscar_campo("id", "detentora")
    data_instalacao = formatar_data(buscar_campo("data", "instalacao") or buscar_campo("data", "rfi") or buscar_campo("data"))
    empresa = buscar_campo("empresa")

    return DadosTemplateEnergia(
        sigla_operadora=sigla_operadora,
        titular=titular,
        tipo_declarado=tipo_declarado,
        numero_uc=normalizar_valor_campo(numero_uc),
        numero_medidor=normalizar_valor_campo(numero_medidor),
        concessionaria=normalizar_valor_campo(concessionaria),
        tipo_fornecimento=tipo_fornecimento or None,
        id_detentora=id_detentora or None,
        data_instalacao=data_instalacao,
        empresa=empresa or None,
    )


def processar_template_excel(caminho_excel: Path) -> DecisaoEnergia:
    """Extrai os dados da planilha e retorna a decisão de negócio."""
    dados = extrair_dados_template_excel(caminho_excel)
    return decidir_tipo_energia(dados)
