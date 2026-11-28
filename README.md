# Vigia Workflow Demo

Versão de demonstração pública e sanitizada do orquestrador de esteira de RFI (**Vigia**).  
O projeto preserva a arquitetura real de produção — esteira em disco com 4 pastas, persistência SQLite em modo WAL, regras de negócio puras em Python e painel FastAPI + Alpine.js — substituindo integrações externas por adaptadores simulados locais para execução imediata sem VPN, navegador headless ou credenciais.

## Arquitetura da Esteira

```mermaid
flowchart LR
    UI["Painel Web (Alpine.js)"] -->|"POST /demo/executar-cenario"| API["FastAPI (backend/app/main.py)"]
    CLI["scripts/run_demo.py"] --> Runner["DemoRunner (backend/bot/demo_runner.py)"]
    API --> Runner

    Runner -->|"7 casos fictícios"| Inbox["SimInboxAdapter"]
    Inbox --> Queue["Esteira em Disco (./demo_data/fila/)"]

    subgraph Pipeline Real
        Queue -->|"01_Entrada -> 02_Pendencias"| GK["Gatekeeper"]
        GK -->|"03_Pronto_para_Envio"| Kit["Espera Elaborar Kit"]
        Kit -->|"04_Concluidos"| Sign["SimSignFlowAdapter"]
        GK <--> Rules["backend/bot/rules/ (Regras Puras)"]
        GK <--> DB[("SQLite WAL (historico_vigia.db)")]
    end

    GK <--> Portal["SimPortalAdapter (SQLite)"]
    Runner <--> Asset["SimAssetHubAdapter"]
```

## Os 7 Casos Canônicos da Demonstração

| Caso | Site ID | Operadora | Regra Exercitada | Destino Inicial | Após `Avançar Ciclo` |
| --- | --- | --- | --- | --- | --- |
| 1 | `SP-ALFA-001` | `OPERADORA_ALFA` | Energia `DEFINITIVA` (titular da operadora) | `04_Concluidos` | `04_Concluidos` |
| 2 | `MG-ALFA-002` | `OPERADORA_ALFA` | Energia `PROVISORIA` via `cedente` (terceiro) | `04_Concluidos` | `04_Concluidos` |
| 3 | `RJ-ALFA-003` | `OPERADORA_ALFA` | Bloqueio no Gatekeeper por ausência de `.xlsx` | `02_Pendencias` | `02_Pendencias` |
| 4 | `BA-ALFA-004` | `OPERADORA_ALFA` | Retenção em `REVISAR RFI` antes de `ELABORAR KIT` | `03_Pronto_para_Envio` | `04_Concluidos` |
| 5 | `PR-BETA-005` | `OPERADORA_BETA` | Geração de planilha NDD + derivação de UF (`PR`) | `04_Concluidos` | `04_Concluidos` |
| 6 | *Triagem* | *Diversas* | Guardrails (`Re:`, remetente externo, idempotência, `OPERADORA_GAMA`) | *Descartado* | *Descartado* |
| 7 | `SC-ALFA-007` | `OPERADORA_ALFA` | Normalização de placeholders (`-`, `N/A`) | `04_Concluidos` | `04_Concluidos` |

## Como Executar

### 1. Modo Estático Offline (Zero Setup)
Abra diretamente no navegador o arquivo:
- `frontend/dist/painel_demo.html`

### 2. Servidor FastAPI + Botão Único no Painel
```bash
pip install -r backend/requirements.txt
python frontend/fonte/gerar.py
uvicorn backend.app.main:app --host 127.0.0.1 --port 8005
```
Acesse `http://127.0.0.1:8005/` e clique em **Executar Cenário Demo** e depois em **Avançar Ciclo (ELABORAR KIT)**.

### 3. Script CLI e Testes Automatizados
```bash
python scripts/run_demo.py
pytest
```

## Código Original para Consulta
As integrações reais de produção (sem credenciais ou IPs) estão preservadas apenas para leitura em `docs/referencia_integracoes/` e não são importadas em tempo de execução.
