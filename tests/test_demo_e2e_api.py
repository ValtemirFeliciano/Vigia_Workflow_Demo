"""Testes E2E da API FastAPI usando TestClient."""
from pathlib import Path
from fastapi.testclient import TestClient


def test_api_demo_fluxo_completo(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("VIGIA_FILA_ROOT", str(tmp_path / "fila"))
    monkeypatch.setenv("VIGIA_DIR_DB", str(tmp_path / "db"))
    monkeypatch.setenv("VIGIA_DB_PATH", str(tmp_path / "db" / "historico_vigia.db"))

    import importlib
    from bot.pipeline import db_vigia, vigia_worker_core
    import bot.demo_runner as dr
    import app.main as main_mod
    importlib.reload(db_vigia)
    importlib.reload(vigia_worker_core)
    importlib.reload(dr)
    importlib.reload(main_mod)

    client = TestClient(main_mod.app)

    r_health = client.get("/health")
    assert r_health.status_code == 200
    assert r_health.json() == {"status": "ok", "demo_mode": True}

    # Antes de executar cenário, avançar ciclo retorna 409
    db_vigia.reset_db_tables()
    r_409 = client.post("/demo/avancar-ciclo")
    assert r_409.status_code == 409

    # Executa cenário
    r_exec = client.post("/demo/executar-cenario")
    assert r_exec.status_code == 200
    assert r_exec.json()["contagens"]["03_Pronto_para_Envio"] == 1
    assert r_exec.json()["contagens"]["04_Concluidos"] == 4

    # Avança ciclo
    r_adv = client.post("/demo/avancar-ciclo")
    assert r_adv.status_code == 200
    assert r_adv.json()["contagens"]["03_Pronto_para_Envio"] == 0
    assert r_adv.json()["contagens"]["04_Concluidos"] == 5

    # Estado consolidado
    r_est = client.get("/vigia/estado")
    assert r_est.status_code == 200
    assert len(r_est.json()["sites"]) == 6
    assert len(r_est.json()["logs"]) > 0
