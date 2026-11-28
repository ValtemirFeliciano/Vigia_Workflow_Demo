# Vigia Workflow Demo

> **Apresentação do Projeto:** O **Vigia** é um orquestrador autônomo de esteira operacional desenvolvido do zero em Python (**FastAPI + SQLite WAL + Alpine.js**) e utilizado diariamente em ambiente real de produção para automatizar o fluxo de **RFI (Ready For Installation)** em infraestrutura de telecomunicações.  
> O sistema original conta com **~11.174 linhas de código puro** integrando leitura de e-mails corporativos, portais web via Playwright, assinatura eletrônica, sistema de gestão de ativos e classificação documental.  
> **Este repositório público** é um retrato sanitizado e autocontido para demonstração: preserva a arquitetura real, a esteira em disco de 4 pastas, o banco SQLite em modo WAL e todas as regras de negócio puras em Python, substituindo as integrações externas por adaptadores simulados locais para rodar imediatamente sem VPN, navegador headless ou credenciais.

---

## Arquitetura da Esteira

A esteira funciona como uma máquina de estados baseada em **4 diretórios físicos em disco**, arquivos-marcadores ocultos e persistência transacional em **SQLite (modo WAL)**:

1. `01_Entrada/` — Recebe os pacotes validados na triagem inicial.
2. `02_Pendencias/` — Retém sites bloqueados por falta de documento obrigatório (ex.: ausência de planilha de energia `.xlsx`).
3. `03_Pronto_para_Envio/` — Aguarda a liberação de estágio no portal da operadora antes de disparar a assinatura eletrônica.
4. `04_Concluidos/` — Destino final após emissão do envelope eletrônico (`.esign_envelope.txt`).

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

---

## Regras de Negócio Implementadas

Todas as regras abaixo são executadas de verdade pela demonstração e podem ser lidas diretamente nos módulos Python indicados:

### 1. Triagem e Guardrails de E-mail (`backend/bot/sim_adapters.py` / `backend/bot/config.py`)
- **Bloqueio de respostas e encaminhamentos:** Assuntos iniciados por `Re:`, `Res:`, `Fw:`, `Fwd:` ou `Enc:` são descartados automaticamente para evitar reprocessamento de threads antigas.
- **Lista de especialistas (`ESPECIALISTAS_RFI`):** Apenas submissões de remetentes autorizados entram na esteira.
- **Idempotência por `internet_message_id`:** Cada e-mail é registrado na tabela `emails_triagem`; reenvios com o mesmo ID são ignorados.
- **Descarte por escopo:** E-mails da `OPERADORA_GAMA` são descartados na triagem por estarem fora do fluxo automatizado.

### 2. Gatekeeper de Entrada (`backend/bot/pipeline/gatekeeper.py`)
- Para a `OPERADORA_ALFA`, a presença de uma planilha de energia (`.xlsx`) válida é **impeditivo obrigatório**.
- Se o `.xlsx` estiver ausente ou inválido, o Gatekeeper grava `.sem_template_energia.txt` e move a pasta para `02_Pendencias/`.
- Também extrai automaticamente `site_id` e data da RFI a partir do padrão do nome da pasta (ex.: `14_09_26_SP001`) ou de `metadados.json`.

### 3. Classificação de Energia (`backend/bot/rules/energy_rules.py`)
- **Energia `DEFINITIVA`:** Quando o titular da conta pertence à `Operadora Alfa` **e** o tipo declarado na planilha é `Definitiva`. Preenche `numero_uc`, `numero_medidor` e `concessionaria`.
- **Energia `PROVISORIA`:** Quando o tipo declarado é `Provisória`, **ou** quando a titularidade está em nome de terceiros (construtora/parceira). Nesse caso, preenche `cedente` (com fallback para `TOWERGRID INFRA S.A.`).

### 4. Higienização de Planilhas e Proteção contra Rótulos (`backend/bot/rules/excel_parser.py`)
- **Normalização de placeholders:** Valores como `"-"`, `"N/A"`, `"a definir"` ou `"ainda não disponível"` são convertidos em `None` (`normalizar_valor_campo`).
- **Rejeição de rótulos (`ROTULOS_TEMPLATE`):** O parser identifica se uma célula contém o próprio rótulo do formulário (ex.: `"CONCESSIONÁRIA/COOPERATIVA"`) em vez de um dado preenchido, ignorando o falso valor e evitando que texto de cabeçalho chegue ao portal.

### 5. Trava de Estágio `ELABORAR KIT` (`backend/bot/pipeline/espera_elaborar_kit.py` e `backend/bot/models.py`)
- O portal da operadora possui **12 estágios oficiais** (`ESTAGIOS_OFICIAIS_PORTAL`), classificados em `PRE_LIBERAR_RFI` (índices 0–4), `LIBERAR_RFI` (índice 5) e `POS_LIBERAR_RFI` (índices 6–11).
- O envio para assinatura eletrônica (`SignFlow`) só é permitido quando o site atinge o índice `>= 8` (`ELABORAR KIT` ou posterior).
- Se estiver em estágio anterior (ex.: `REVISAR RFI`, índice 7), a pasta fica retida em `03_Pronto_para_Envio/` com o marcador `.aguardando_elaborar_kit_signflow_bloqueado.txt` até o próximo ciclo.

### 6. Derivação de UF e Nomenclatura de Documentos (`backend/bot/rules/document_naming.py`)
- **Derivação de UF (`derivar_uf_site`):** Extrai as 2 letras do estado a partir de `id_operadora[:2]` (quando não começa com `SN`) ou faz fallback para `id_towergrid[:2]`.
- **Padronização de nomes (`gerar_nome_documento_signflow`):** Gera nomes determinísticos para os pacotes de assinatura (`[NDD]_UF_...` para `OPERADORA_BETA`, `RFI_UF_...` ou `NOTIFICACAO_CONCLUSAO_OBRA_...`).

---

## Os 7 Casos Canônicos da Demonstração

Ao clicar em **Executar Cenário Demo** (ou rodar `scripts/run_demo.py`), o `DemoRunner` executa os 7 casos abaixo pela esteira real em disco e SQLite:

| Caso | Site ID | Operadora | Regra Exercitada | Destino Inicial | Após `Avançar Ciclo` |
| --- | --- | --- | --- | --- | --- |
| 1 | `SP-ALFA-001` | `OPERADORA_ALFA` | Energia `DEFINITIVA` (titular da operadora) | `04_Concluidos` | `04_Concluidos` |
| 2 | `MG-ALFA-002` | `OPERADORA_ALFA` | Energia `PROVISORIA` via `cedente` (terceiro) | `04_Concluidos` | `04_Concluidos` |
| 3 | `RJ-ALFA-003` | `OPERADORA_ALFA` | Bloqueio no Gatekeeper por ausência de `.xlsx` | `02_Pendencias` | `02_Pendencias` |
| 4 | `BA-ALFA-004` | `OPERADORA_ALFA` | Retenção em `REVISAR RFI` antes de `ELABORAR KIT` | `03_Pronto_para_Envio` | `04_Concluidos` |
| 5 | `PR-BETA-005` | `OPERADORA_BETA` | Geração de planilha NDD + derivação de UF (`PR`) | `04_Concluidos` | `04_Concluidos` |
| 6 | *Triagem* | *Diversas* | Guardrails (`Re:`, remetente externo, idempotência, `OPERADORA_GAMA`) | *Descartado* | *Descartado* |
| 7 | `SC-ALFA-007` | `OPERADORA_ALFA` | Normalização de placeholders (`-`, `N/A`) | `04_Concluidos` | `04_Concluidos` |

---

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
pytest -v
```

---

## NDD Forge (Componente Dedicado)

O **NDD Forge** também foi criado de forma independente (em **React + TypeScript + ExcelJS**) para extrair dados técnicos de PDFs de engenharia com IA multimodal e gerar planilhas `[NDD]` padronizadas, e posteriormente foi integrado como componente headless dentro da esteira do Vigia via CLI Node.js + cliente Python.

Veja a apresentação completa e o código-fonte dedicado em [`ndd_forge/README.md`](./ndd_forge/README.md).

---

## Código Original das Integrações (Somente Leitura)
Os módulos originais de produção (sem credenciais ou IPs) estão preservados apenas para leitura e estudo em `docs/referencia_integracoes/` (`fly_api/`, `docusign_api/`, `sytex/`) e não são importados em tempo de execução.
