"""
Persistência SQLite em modo WAL para a esteira, triagem, eventos e estado simulado do portal.
"""
import json
import os
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Optional

REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
DB_PATH = Path(os.environ.get("VIGIA_DB_PATH", str(REPO_ROOT / "demo_data" / "db" / "historico_vigia.db")))


def get_connection() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH), timeout=30.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    return conn


def init_db() -> None:
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("""
        CREATE TABLE IF NOT EXISTS emails_triagem (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            internet_message_id TEXT UNIQUE,
            remetente TEXT,
            assunto TEXT,
            data_envio TEXT,
            operadora TEXT,
            site_id TEXT,
            id_towergrid TEXT,
            status_email TEXT,
            decisao_triagem TEXT,
            pasta_criada TEXT,
            motivo_descarte TEXT,
            data_criacao DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS sites_esteira (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            site_id TEXT,
            id_towergrid TEXT,
            operadora TEXT,
            pasta_atual TEXT,
            etapa_esteira TEXT,
            estagio_portal TEXT,
            pronto_signflow INTEGER DEFAULT 0,
            marcadores TEXT,
            situacao TEXT,
            dados_energia TEXT,
            ultima_atualizacao DATETIME DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(site_id, operadora)
        );
        """)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS eventos_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            site_id TEXT,
            operadora TEXT,
            etapa TEXT,
            tipo_evento TEXT,
            descricao TEXT,
            detalhes_json TEXT,
            timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """)
        cur.execute("""
        CREATE TABLE IF NOT EXISTS sim_portal_state (
            site_id TEXT PRIMARY KEY,
            id_detentora TEXT,
            workflow_id TEXT,
            task_name TEXT,
            status TEXT DEFAULT 'ATIVO',
            rfi_anexado INTEGER DEFAULT 0,
            atualizado_em DATETIME DEFAULT CURRENT_TIMESTAMP
        );
        """)
        conn.commit()
    finally:
        conn.close()


def reset_db_tables() -> None:
    """Limpa todas as tabelas em transação única sem apagar o arquivo SQLite WAL."""
    init_db()
    conn = get_connection()
    try:
        cur = conn.cursor()
        for tbl in ("emails_triagem", "sites_esteira", "eventos_log", "sim_portal_state"):
            cur.execute(f"DELETE FROM {tbl};")
        conn.commit()
    finally:
        conn.close()


def obter_email_processado(internet_message_id: str) -> Optional[Dict[str, Any]]:
    msg_id = (internet_message_id or "").strip()
    if not msg_id:
        return None
    conn = get_connection()
    try:
        cur = conn.cursor()
        cur.execute("SELECT * FROM emails_triagem WHERE internet_message_id = ?", (msg_id,))
        row = cur.fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def registrar_email(
    internet_message_id: str,
    remetente: str,
    assunto: str,
    data_envio: str,
    operadora: str,
    site_id: str,
    id_towergrid: str,
    status_email: str,
    decisao_triagem: str,
    pasta_criada: str = "",
    motivo_descarte: str = "",
) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT OR IGNORE INTO emails_triagem
            (internet_message_id, remetente, assunto, data_envio, operadora, site_id,
             id_towergrid, status_email, decisao_triagem, pasta_criada, motivo_descarte)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                internet_message_id, remetente, assunto, data_envio, operadora, site_id,
                id_towergrid, status_email, decisao_triagem, pasta_criada, motivo_descarte,
            ),
        )
        conn.commit()
    finally:
        conn.close()


def upsert_site_esteira(
    site_id: str,
    id_towergrid: str,
    operadora: str,
    pasta_atual: str,
    etapa_esteira: str,
    estagio_portal: str,
    pronto_signflow: int,
    marcadores: List[str],
    situacao: str,
    dados_energia: Optional[Dict[str, Any]] = None,
) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO sites_esteira
            (site_id, id_towergrid, operadora, pasta_atual, etapa_esteira, estagio_portal,
             pronto_signflow, marcadores, situacao, dados_energia, ultima_atualizacao)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
            ON CONFLICT(site_id, operadora) DO UPDATE SET
                id_towergrid=excluded.id_towergrid,
                pasta_atual=excluded.pasta_atual,
                etapa_esteira=excluded.etapa_esteira,
                estagio_portal=excluded.estagio_portal,
                pronto_signflow=excluded.pronto_signflow,
                marcadores=excluded.marcadores,
                situacao=excluded.situacao,
                dados_energia=excluded.dados_energia,
                ultima_atualizacao=CURRENT_TIMESTAMP
            """,
            (
                site_id, id_towergrid, operadora, pasta_atual, etapa_esteira, estagio_portal,
                pronto_signflow, json.dumps(marcadores, ensure_ascii=False), situacao,
                json.dumps(dados_energia or {}, ensure_ascii=False),
            ),
        )
        conn.commit()
    finally:
        conn.close()


def registrar_evento(
    site_id: str,
    operadora: str,
    etapa: str,
    tipo_evento: str,
    descricao: str,
    detalhes: Optional[Dict[str, Any]] = None,
) -> None:
    conn = get_connection()
    try:
        conn.execute(
            """
            INSERT INTO eventos_log (site_id, operadora, etapa, tipo_evento, descricao, detalhes_json)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (site_id, operadora, etapa, tipo_evento, descricao, json.dumps(detalhes or {}, ensure_ascii=False)),
        )
        conn.commit()
    finally:
        conn.close()


def listar_sites() -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        rows = conn.execute("SELECT * FROM sites_esteira ORDER BY ultima_atualizacao DESC, id DESC").fetchall()
        res = []
        for r in rows:
            d = dict(r)
            d["marcadores"] = json.loads(d.get("marcadores") or "[]")
            d["dados_energia"] = json.loads(d.get("dados_energia") or "{}")
            res.append(d)
        return res
    finally:
        conn.close()


def listar_eventos(site_id: Optional[str] = None) -> List[Dict[str, Any]]:
    conn = get_connection()
    try:
        if site_id:
            rows = conn.execute(
                "SELECT * FROM eventos_log WHERE site_id = ? ORDER BY id DESC", (site_id,)
            ).fetchall()
        else:
            rows = conn.execute("SELECT * FROM eventos_log ORDER BY id DESC LIMIT 200").fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()
