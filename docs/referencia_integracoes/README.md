# Referência das Integrações Originais (Somente Leitura)

Esta pasta preserva cópias sanitizadas dos módulos originais de integração externa para consulta técnica e comparação com os adaptadores simulados em `backend/bot/sim_adapters.py`:

- `fly_api/`: cliente HTTP/Keycloak para o portal da operadora.
- `docusign_api/`: cliente de emissão de envelopes de assinatura eletrônica.
- `sytex/`: wrapper CLI para consulta e download de planilhas de obra (PPI).

> Estes arquivos **não** são importados pelo servidor demo nem pela suíte `pytest`.
