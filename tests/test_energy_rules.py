"""Testes unitários das regras puras de energia, parser Excel e nomenclatura."""
from pathlib import Path

from bot.models import DadosTemplateEnergia, TipoEnergia
from bot.rules.document_naming import derivar_uf_site, gerar_nome_documento_signflow
from bot.rules.energy_rules import decidir_tipo_energia, normalizar_valor_campo
from bot.rules.excel_parser import eh_rotulo, extrair_dados_template_excel, processar_template_excel
from bot.sim_adapters import SimInboxAdapter


def test_energia_definitiva_operadora_alfa():
    dados = DadosTemplateEnergia(
        sigla_operadora="SP-ALFA-001",
        titular="Operadora Alfa S.A.",
        tipo_declarado="Definitiva",
        numero_uc="9001122",
        numero_medidor="MED-01",
        concessionaria="ENEL SP",
    )
    decisao = decidir_tipo_energia(dados)
    assert decisao.tipo == TipoEnergia.DEFINITIVA
    assert decisao.cedente is None
    assert decisao.numero_uc == "9001122"


def test_energia_provisoria_terceiro_com_cedente():
    dados = DadosTemplateEnergia(
        sigla_operadora="MG-ALFA-002",
        titular="Construtora Exemplo Ltda",
        tipo_declarado="Definitiva",
        numero_uc="-",
        numero_medidor="N/A",
    )
    decisao = decidir_tipo_energia(dados)
    assert decisao.tipo == TipoEnergia.PROVISORIA
    assert decisao.cedente == "Construtora Exemplo Ltda"
    assert decisao.numero_uc is None


def test_normalizacao_placeholders_e_rotulos():
    assert normalizar_valor_campo("-") is None
    assert normalizar_valor_campo("N/A") is None
    assert normalizar_valor_campo("Ainda não disponível") is None
    assert eh_rotulo("CONCESSIONÁRIA/COOPERATIVA") is True


def test_excel_parser_roundtrip(tmp_path: Path):
    xlsx = tmp_path / "template.xlsx"
    SimInboxAdapter.gerar_template_energia_xlsx(
        xlsx,
        site_id="SC-ALFA-007",
        titular="Operadora Alfa S.A.",
        tipo_ligacao="Definitiva",
        numero_uc="N/A",
        numero_medidor="-",
    )
    dados = extrair_dados_template_excel(xlsx)
    assert dados.sigla_operadora == "SC-ALFA-007"
    assert dados.numero_uc is None
    decisao = processar_template_excel(xlsx)
    assert decisao.tipo == TipoEnergia.DEFINITIVA
    assert decisao.numero_uc == "Ainda não disponível"


def test_derivar_uf_e_nome_documento():
    assert derivar_uf_site("", "PRCT105") == "PR"
    assert derivar_uf_site("SN001", "BABA104") == "BA"
    nome = gerar_nome_documento_signflow("OPERADORA_BETA", id_towergrid="PRCT105", municipio="Curitiba")
    assert nome == "[NDD]_PR_PRCT105_CURITIBA"
