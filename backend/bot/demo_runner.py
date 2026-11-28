"""
Orquestrador do cenário de demonstração (7 casos canônicos cobrindo regras puras e esteira em disco).
"""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any, Dict

from bot.config import OPERADORA_ALFA, OPERADORA_BETA, OPERADORA_GAMA
from bot.pipeline import db_vigia as db
from bot.pipeline import espera_elaborar_kit
from bot.pipeline.gatekeeper import validar_pasta_site
from bot.pipeline.vigia_worker_core import (
    DEMO_LOCK,
    DIR_CONCLUIDOS,
    DIR_ENTRADA,
    DIR_PENDENCIAS,
    DIR_PRONTO,
    LOG_BUFFER,
    contagens_por_pasta,
    registrar_log,
    reset_fila_em_disco,
)
from bot.sim_adapters import (
    SimAssetHubAdapter,
    SimInboxAdapter,
    SimPortalAdapter,
    SimSignFlowAdapter,
)


class DemoRunner:
    """Executa a esteira completa em disco + SQLite WAL com os 7 casos fictícios."""

    @staticmethod
    def _processar_site_entrada(pasta_entrada: Path, portal: SimPortalAdapter) -> str:
        meta = json.loads((pasta_entrada / "metadados.json").read_text(encoding="utf-8"))
        site_id = meta["site_id"]
        id_towergrid = meta["id_towergrid"]
        operadora = meta["operadora"]
        municipio = meta["municipio"]

        if operadora == OPERADORA_BETA:
            SimAssetHubAdapter.gerar_planilha_ndd(pasta_entrada, id_towergrid, municipio)
            destino_pronto = DIR_PRONTO / pasta_entrada.name
            shutil.move(str(pasta_entrada), str(destino_pronto))
            destino_final = SimSignFlowAdapter.enviar_envelope(
                destino_pronto, DIR_CONCLUIDOS, operadora, id_towergrid, municipio
            )
            db.upsert_site_esteira(
                site_id, id_towergrid, operadora, str(destino_final),
                "04_Concluidos", "CONCLUIDO", 1, [".esign_envelope.txt"],
                "NDD gerado e enviado via SignFlow", {"tipo": "NDD"},
            )
            db.registrar_evento(site_id, operadora, "04_Concluidos", "SUCESSO", "Operadora Beta concluída com UF derivada.")
            registrar_log("INFO", "SIGNFLOW", f"{site_id} ({operadora}) enviado para 04_Concluidos.", operadora, site_id)
            return "04_Concluidos"

        res = validar_pasta_site(pasta_entrada)
        if not res.valido:
            (pasta_entrada / ".sem_template_energia.txt").write_text(
                res.motivo_bloqueio, encoding="utf-8"
            )
            destino_pend = DIR_PENDENCIAS / pasta_entrada.name
            shutil.move(str(pasta_entrada), str(destino_pend))
            db.upsert_site_esteira(
                site_id, id_towergrid, operadora, str(destino_pend),
                "02_Pendencias", "PENDENTE_TEMPLATE", 0, [".sem_template_energia.txt"],
                res.motivo_bloqueio, {},
            )
            db.registrar_evento(site_id, operadora, "02_Pendencias", "AVISO", res.motivo_bloqueio)
            registrar_log("AVISO", "GATEKEEPER", f"{site_id} bloqueado em 02_Pendencias: sem template .xlsx", operadora, site_id)
            return "02_Pendencias"

        decisao = res.decisao_energia
        dados_energia = {
            "tipo": decisao.tipo.value,
            "numero_uc": decisao.numero_uc,
            "numero_medidor": decisao.numero_medidor,
            "concessionaria": decisao.concessionaria,
            "cedente": decisao.cedente,
            "justificativa": decisao.justificativa,
        }
        destino_pronto = DIR_PRONTO / pasta_entrada.name
        shutil.move(str(pasta_entrada), str(destino_pronto))

        acao, texto_kit = espera_elaborar_kit.conferir_pasta(portal, destino_pronto)
        proc = portal.obter_processo(site_id) or {}
        estagio_portal = proc.get("taskName", "DESCONHECIDO")

        if acao == espera_elaborar_kit.ENVIAR:
            destino_final = SimSignFlowAdapter.enviar_envelope(
                destino_pronto, DIR_CONCLUIDOS, operadora, id_towergrid, municipio
            )
            db.upsert_site_esteira(
                site_id, id_towergrid, operadora, str(destino_final),
                "04_Concluidos", estagio_portal, 1, [".elaborar_kit_conferido.txt", ".esign_envelope.txt"],
                f"Concluído ({decisao.tipo.value})", dados_energia,
            )
            db.registrar_evento(site_id, operadora, "04_Concluidos", "SUCESSO", f"Energia {decisao.tipo.value}; SignFlow enviado.")
            registrar_log("INFO", "PIPELINE", f"{site_id} classificado como {decisao.tipo.value} e concluído.", operadora, site_id)
            return "04_Concluidos"

        db.upsert_site_esteira(
            site_id, id_towergrid, operadora, str(destino_pronto),
            "03_Pronto_para_Envio", estagio_portal, 0, [espera_elaborar_kit.MARCADOR],
            f"Retido em 03 ({texto_kit})", dados_energia,
        )
        db.registrar_evento(site_id, operadora, "03_Pronto_para_Envio", "AVISO", f"SignFlow bloqueado: {texto_kit}")
        registrar_log("AVISO", "ELABORAR_KIT", f"{site_id} retido em 03_Pronto_para_Envio ({estagio_portal}).", operadora, site_id)
        return "03_Pronto_para_Envio"

    @classmethod
    def executar_cenario(cls) -> Dict[str, Any]:
        with DEMO_LOCK:
            reset_fila_em_disco()
            db.reset_db_tables()
            LOG_BUFFER.clear()
            portal = SimPortalAdapter()

            registrar_log("INFO", "DEMO", "Iniciando execução do cenário canônico (7 casos).")

            # Caso 6: Guardrails de Triagem
            guardrail_emails = [
                {"internet_message_id": "msg-re-1", "remetente": "ana.silva@towergrid.example", "assunto": "Re: Site SP01", "operadora": OPERADORA_ALFA},
                {"internet_message_id": "msg-ext-2", "remetente": "desconhecido@externo.example", "assunto": "RFI Site SP02", "operadora": OPERADORA_ALFA},
                {"internet_message_id": "msg-gama-3", "remetente": "carlos.mendes@towergrid.example", "assunto": "RFI Site CL01", "operadora": OPERADORA_GAMA},
            ]
            for em in guardrail_emails:
                ok, motivo = SimInboxAdapter.validar_email_triagem(em)
                db.registrar_email(em["internet_message_id"], em["remetente"], em["assunto"], "28/11/2026", em["operadora"], "", "", "DESCARTADO", motivo, "", motivo)
                registrar_log("INFO", "TRIAGEM", f"Guardrail bloqueou '{em['assunto']}' -> {motivo}", em["operadora"])

            # Casos 1, 2, 3, 4, 5, 7
            casos = [
                {
                    "msg_id": "msg-caso-1", "site_id": "SP-ALFA-001", "id_towergrid": "SPSP101",
                    "operadora": OPERADORA_ALFA, "municipio": "São Paulo", "estagio": "ELABORAR KIT",
                    "xlsx": {"titular": "Operadora Alfa S.A.", "tipo": "Definitiva", "uc": "9001122", "med": "MED-01", "conc": "ENEL SP"},
                },
                {
                    "msg_id": "msg-caso-2", "site_id": "MG-ALFA-002", "id_towergrid": "MGMG102",
                    "operadora": OPERADORA_ALFA, "municipio": "Belo Horizonte", "estagio": "VALIDAR KIT",
                    "xlsx": {"titular": "Construtora Exemplo Ltda", "tipo": "Provisória", "uc": "-", "med": "MED-02", "conc": "CEMIG"},
                },
                {
                    "msg_id": "msg-caso-3", "site_id": "RJ-ALFA-003", "id_towergrid": "RJRJ103",
                    "operadora": OPERADORA_ALFA, "municipio": "Rio de Janeiro", "estagio": "LIBERAR RFI",
                    "xlsx": None,
                },
                {
                    "msg_id": "msg-caso-4", "site_id": "BA-ALFA-004", "id_towergrid": "BABA104",
                    "operadora": OPERADORA_ALFA, "municipio": "Salvador", "estagio": "REVISAR RFI",
                    "xlsx": {"titular": "Operadora Alfa S.A.", "tipo": "Definitiva", "uc": "778899", "med": "MED-04", "conc": "COELBA"},
                },
                {
                    "msg_id": "msg-caso-5", "site_id": "PR-BETA-005", "id_towergrid": "PRCT105",
                    "operadora": OPERADORA_BETA, "municipio": "Curitiba", "estagio": "CONCLUIDO",
                    "xlsx": None,
                },
                {
                    "msg_id": "msg-caso-7", "site_id": "SC-ALFA-007", "id_towergrid": "SCSC107",
                    "operadora": OPERADORA_ALFA, "municipio": "Florianópolis", "estagio": "ELABORAR KIT",
                    "xlsx": {"titular": "Operadora Alfa S.A.", "tipo": "Definitiva", "uc": "N/A", "med": "-", "conc": "CELESC"},
                },
            ]

            for c in casos:
                email_payload = {
                    "internet_message_id": c["msg_id"],
                    "remetente": "ana.silva@towergrid.example",
                    "assunto": f"RFI Aprovado - {c['site_id']}",
                    "operadora": c["operadora"],
                }
                ok, motivo = SimInboxAdapter.validar_email_triagem(email_payload)
                if ok:
                    portal.definir_estagio(c["site_id"], c["estagio"], c["id_towergrid"])
                    pasta_site = DIR_ENTRADA / c["site_id"]
                    pasta_site.mkdir(parents=True, exist_ok=True)
                    (pasta_site / "metadados.json").write_text(
                        json.dumps({
                            "site_id": c["site_id"],
                            "id_operadora": c["site_id"],
                            "id_towergrid": c["id_towergrid"],
                            "operadora": c["operadora"],
                            "municipio": c["municipio"],
                            "data_aprovacao_rfi": "28/11/2026",
                        }, ensure_ascii=False, indent=2),
                        encoding="utf-8",
                    )
                    if c["xlsx"]:
                        SimInboxAdapter.gerar_template_energia_xlsx(
                            pasta_site / f"template_{c['site_id']}.xlsx",
                            site_id=c["site_id"],
                            titular=c["xlsx"]["titular"],
                            tipo_ligacao=c["xlsx"]["tipo"],
                            numero_uc=c["xlsx"]["uc"],
                            numero_medidor=c["xlsx"]["med"],
                            concessionaria=c["xlsx"]["conc"],
                            id_detentora=c["id_towergrid"],
                        )
                    db.registrar_email(
                        c["msg_id"], email_payload["remetente"], email_payload["assunto"],
                        "28/11/2026", c["operadora"], c["site_id"], c["id_towergrid"],
                        "APROVADO", motivo, str(pasta_site), "",
                    )
                    cls._processar_site_entrada(pasta_site, portal)

            # Testa idempotência com reenvio do msg-caso-1
            ok_dup, motivo_dup = SimInboxAdapter.validar_email_triagem({
                "internet_message_id": "msg-caso-1",
                "remetente": "ana.silva@towergrid.example",
                "assunto": "RFI Aprovado - SP-ALFA-001",
                "operadora": OPERADORA_ALFA,
            })
            registrar_log("INFO", "TRIAGEM", f"Idempotência msg-caso-1 -> ok={ok_dup}, motivo={motivo_dup}", OPERADORA_ALFA, "SP-ALFA-001")

            return {
                "status": "ok",
                "contagens": contagens_por_pasta(),
                "sites": db.listar_sites(),
            }

    @classmethod
    def avancar_ciclo(cls) -> Dict[str, Any]:
        with DEMO_LOCK:
            sites = db.listar_sites()
            if not sites:
                raise RuntimeError("DEMO_NOT_INITIALIZED")

            portal = SimPortalAdapter()
            avancados = []
            for pasta in sorted(DIR_PRONTO.iterdir()):
                if not pasta.is_dir():
                    continue
                meta = json.loads((pasta / "metadados.json").read_text(encoding="utf-8"))
                site_id = meta["site_id"]
                portal.avancar_estagio(site_id, "ELABORAR KIT")
                acao, texto = espera_elaborar_kit.conferir_pasta(portal, pasta)
                if acao == espera_elaborar_kit.ENVIAR:
                    destino = SimSignFlowAdapter.enviar_envelope(
                        pasta, DIR_CONCLUIDOS, meta["operadora"], meta["id_towergrid"], meta["municipio"]
                    )
                    db.upsert_site_esteira(
                        site_id, meta["id_towergrid"], meta["operadora"], str(destino),
                        "04_Concluidos", "ELABORAR KIT", 1,
                        [".elaborar_kit_conferido.txt", ".esign_envelope.txt"],
                        "Liberado após avanço para ELABORAR KIT", {},
                    )
                    db.registrar_evento(site_id, meta["operadora"], "04_Concluidos", "SUCESSO", f"Ciclo avançado: {texto}")
                    registrar_log("INFO", "ELABORAR_KIT", f"{site_id} avançou para ELABORAR KIT e foi concluído.", meta["operadora"], site_id)
                    avancados.append(site_id)

            return {
                "status": "ok",
                "avancados": avancados,
                "contagens": contagens_por_pasta(),
                "sites": db.listar_sites(),
            }
