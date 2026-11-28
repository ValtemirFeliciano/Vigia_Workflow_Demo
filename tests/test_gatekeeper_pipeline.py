"""Testes de integração da esteira em disco, SQLite WAL e DemoRunner."""
import os
from pathlib import Path

from bot.demo_runner import DemoRunner
from bot.pipeline.gatekeeper import extrair_data_e_site_id, validar_pasta_site
from bot.sim_adapters import SimInboxAdapter


def test_extrair_data_e_site_id():
    site, data = extrair_data_e_site_id("14_09_26_SP001")
    assert site == "SP001"
    assert data == "14/09/2026"


def test_gatekeeper_bloqueia_sem_xlsx(tmp_path: Path):
    pasta = tmp_path / "RJ-ALFA-003"
    pasta.mkdir()
    res = validar_pasta_site(pasta)
    assert res.valido is False
    assert "ausente" in res.motivo_bloqueio.lower()


def test_demo_runner_cenario_e_avancar_ciclo(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("VIGIA_FILA_ROOT", str(tmp_path / "fila"))
    monkeypatch.setenv("VIGIA_DIR_DB", str(tmp_path / "db"))
    monkeypatch.setenv("VIGIA_DB_PATH", str(tmp_path / "db" / "historico_vigia.db"))

    # Recarrega caminhos nos módulos para usar tmp_path
    import importlib
    from bot.pipeline import db_vigia, vigia_worker_core
    importlib.reload(db_vigia)
    importlib.reload(vigia_worker_core)
    import bot.demo_runner as dr
    importlib.reload(dr)

    res1 = dr.DemoRunner.executar_cenario()
    assert res1["contagens"] == {
        "01_Entrada": 0,
        "02_Pendencias": 1,
        "03_Pronto_para_Envio": 1,
        "04_Concluidos": 4,
    }

    res2 = dr.DemoRunner.avancar_ciclo()
    assert res2["avancados"] == ["BA-ALFA-004"]
    assert res2["contagens"] == {
        "01_Entrada": 0,
        "02_Pendencias": 1,
        "03_Pronto_para_Envio": 0,
        "04_Concluidos": 5,
    }


def test_guardrails_triagem():
    ok_re, m_re = SimInboxAdapter.validar_email_triagem({
        "internet_message_id": "x1",
        "remetente": "ana.silva@towergrid.example",
        "assunto": "Re: Site 1",
        "operadora": "OPERADORA_ALFA",
    })
    assert not ok_re and m_re == "REJEITADO_RESPOSTA_RE_FW"
