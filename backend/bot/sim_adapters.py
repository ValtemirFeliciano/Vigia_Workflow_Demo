"""
Adaptadores simulados locais para substituir dependências externas:
- SimInboxAdapter (substitui Microsoft Graph)
- SimPortalAdapter (substitui CarrierPortal / Playwright + VPN, persistido em SQLite WAL)
- SimSignFlowAdapter (substitui SignFlow / DocuSign)
- SimAssetHubAdapter (substitui AssetHub / Sytex CLI)
"""
from __future__ import annotations

import re
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional

import openpyxl

from bot.config import ESPECIALISTAS_RFI, OPERADORA_ALFA, OPERADORA_BETA, OPERADORA_GAMA
from bot.pipeline import db_vigia as db
from bot.rules.document_naming import gerar_nome_documento_signflow

RE_RESPOSTA = re.compile(r"^\s*(re|res|fw|fwd|enc)\s*:", re.IGNORECASE)


class SimInboxAdapter:
    """Valida guardrails de triagem (remetente, prefixo de resposta, idempotência, operadora) e cria planilhas."""

    @staticmethod
    def validar_email_triagem(email: Dict[str, Any]) -> tuple[bool, str]:
        msg_id = (email.get("internet_message_id") or "").strip()
        remetente = (email.get("remetente") or "").strip().lower()
        assunto = (email.get("assunto") or "").strip()
        operadora = (email.get("operadora") or "").strip().upper()

        if msg_id and db.obter_email_processado(msg_id):
            return False, "DUPLICADO_IDEMPOTENCIA"
        if RE_RESPOSTA.match(assunto):
            return False, "REJEITADO_RESPOSTA_RE_FW"
        if remetente not in ESPECIALISTAS_RFI:
            return False, "REJEITADO_REMETENTE_NAO_ESPECIALISTA"
        if operadora == OPERADORA_GAMA:
            return False, "DESCARTADO_OPERADORA_GAMA"
        return True, "ACEITO"

    @staticmethod
    def gerar_template_energia_xlsx(
        destino: Path,
        site_id: str,
        titular: str,
        tipo_ligacao: str,
        numero_uc: str = "100200300",
        numero_medidor: str = "MED-998877",
        concessionaria: str = "ENEL SP",
        id_detentora: str = "SPSP001",
        empresa: str = "TOWERGRID INFRA S.A.",
    ) -> Path:
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "template medidor"
        linhas = [
            ("", "Sigla Operadora", site_id),
            ("", "ID Detentora", id_detentora),
            ("", "Empresa", empresa),
            ("", "Titularidade UC", titular),
            ("", "Tipo de Ligação", tipo_ligacao),
            ("", "Unidade Consumidora", numero_uc),
            ("", "Número do Medidor", numero_medidor),
            ("", "Concessionária", concessionaria),
            ("", "Data Instalação", "28/11/2026"),
        ]
        for row in linhas:
            ws.append(list(row))
        destino.parent.mkdir(parents=True, exist_ok=True)
        wb.save(destino)
        wb.close()
        return destino


class SimPortalAdapter:
    """Máquina de estados do CarrierPortal persistida na tabela SQLite `sim_portal_state`."""

    WORKFLOW_SITE_NOVO = "SITE_NOVO_SHARING"

    def definir_estagio(self, site_id: str, task_name: str, id_detentora: str = "", status: str = "ATIVO") -> None:
        conn = db.get_connection()
        try:
            conn.execute(
                """
                INSERT INTO sim_portal_state (site_id, id_detentora, workflow_id, task_name, status, atualizado_em)
                VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(site_id) DO UPDATE SET
                    id_detentora=excluded.id_detentora,
                    task_name=excluded.task_name,
                    status=excluded.status,
                    atualizado_em=CURRENT_TIMESTAMP
                """,
                (site_id.upper(), id_detentora, self.WORKFLOW_SITE_NOVO, task_name, status),
            )
            conn.commit()
        finally:
            conn.close()

    def obter_processo(self, site_id: str) -> Optional[Dict[str, Any]]:
        conn = db.get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM sim_portal_state WHERE site_id = ?", (site_id.upper(),)
            ).fetchone()
            if not row:
                return None
            return {
                "site_id": row["site_id"],
                "id_detentora": row["id_detentora"],
                "workflowId": row["workflow_id"],
                "taskName": row["task_name"],
                "status": row["status"],
            }
        finally:
            conn.close()

    def avancar_estagio(self, site_id: str, novo_estagio: str) -> None:
        self.definir_estagio(site_id, novo_estagio)


class SimSignFlowAdapter:
    """Simula a emissão de envelope eletrônico e move a pasta para 04_Concluidos."""

    @staticmethod
    def enviar_envelope(pasta_site: Path, dir_concluidos: Path, operadora: str, id_towergrid: str, municipio: str) -> Path:
        envelope_id = str(uuid.uuid4())
        nome_doc = gerar_nome_documento_signflow(
            operadora=operadora,
            id_operadora=pasta_site.name,
            id_towergrid=id_towergrid,
            municipio=municipio,
        )
        (pasta_site / ".esign_envelope.txt").write_text(
            f"Envelope ID: {envelope_id}\nDocumento: {nome_doc}.pdf\nStatus: ENVIADO\nData: {datetime.now():%d/%m/%Y %H:%M:%S}\n",
            encoding="utf-8",
        )
        destino = dir_concluidos / pasta_site.name
        if destino.exists():
            shutil.rmtree(destino, ignore_errors=True)
        shutil.move(str(pasta_site), str(destino))
        return destino


class SimAssetHubAdapter:
    """Fornece metadados de sites e gera planilha de obra simulada para Operadora Beta."""

    @staticmethod
    def gerar_planilha_ndd(pasta_site: Path, id_towergrid: str, municipio: str) -> Path:
        nome = gerar_nome_documento_signflow("OPERADORA_BETA", id_operadora="", id_towergrid=id_towergrid, municipio=municipio)
        caminho = pasta_site / f"{nome}.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "NDD"
        ws.append(["Site ID", id_towergrid])
        ws.append(["Município", municipio])
        ws.append(["Data Emissão", datetime.now().strftime("%d/%m/%Y")])
        wb.save(caminho)
        wb.close()
        return caminho
