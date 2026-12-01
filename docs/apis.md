# Fontes de dados

## Decisões

- **Medições hidrológicas observadas:** HidroWebService da ANA, por meio dos
  endpoints de inventário de estações e série telemétrica adotada. A integração
  está isolada em `backend/app/infra/fontes/ana.py`.
- **Previsão de chuva:** API de previsão do Open-Meteo, consultando precipitação
  horária por coordenada. A integração está em
  `backend/app/infra/fontes/openmeteo.py`.
- **Normais climatológicas:** Normais 1991–2020 de precipitação do INMET, lidas de
  `backend/app/infra/normais/dados/inmet-1991-2020-precipitacao.json` (gerado por
  `scripts/importar_normais_inmet.py`). Sem chamada de rede em tempo de execução. São
  usadas em dois lugares, sempre com a estação do INMET mais próxima que tem normal
  para o mês:
  - **chuva do mês:** compara o acumulado do mês com a normal (#166);
  - **regra genérica de chuva:** dá limites de 24 h às estações sem regra de chuva
    própria, ajustados ao clima do lugar (decisão 13).
- **Demonstração e execução offline:** `FonteSimulada` carrega estações, perfis
  horários e limiares fictícios de `backend/app/infra/fontes/dados/cenario-demo.json`.
  Esse arquivo não é uma captura da ANA e não valida o contrato real do serviço.

`FONTE=ana` seleciona a ANA e exige `ANA_IDENTIFICADOR` e `ANA_SENHA`.
`FONTE=simulada` seleciona o cenário JSON sem chamadas de rede; `FONTE=fake` é
mantido como alias por compatibilidade. Sem `FONTE`, credenciais ANA completas
selecionam a ANA e a ausência delas seleciona o cenário simulado.

`CENARIO_SIMULADO` permite apontar para outro JSON de estações/perfis da fonte
simulada. `REGRAS_ARQUIVO` configura os limiares. Ao usar a ANA, configure esse arquivo
com regras que referenciem códigos de estações reais; sem ele, a aplicação carrega zero
regras em vez de associar limites fictícios às estações da ANA. O arquivo precisa ter
uma lista `regras` no formato do JSON de demonstração. Com a fonte simulada, uma regra
para estação que o cenário não tem impede a API de subir; com a ANA, o ciclo de coleta
traz as estações das regras e registra no log, uma vez, os códigos que a ANA não
conhece.

Para testar com estações reais, `backend/app/infra/fontes/dados/regras-piloto-sgb-mundau.json`
traz as cotas de referência de oito estações da bacia do rio Mundaú (SGB/CPRM,
relatório de atividades de 2023). Use com `FONTE=ana` e
`REGRAS_ARQUIVO=app/infra/fontes/dados/regras-piloto-sgb-mundau.json`.

## Contrato e tratamento de falhas

Os adaptadores convertem as respostas externas para as entidades do domínio e
implementam as portas de `backend/app/aplicacao/portas.py`. Credenciais ficam em
variáveis de ambiente ou no `.env` local, não nos arquivos de exemplo. Falhas de
comunicação ou respostas inválidas são convertidas em `FonteIndisponivel` (ou em
`ErroFonteAna`, que a especializa), para que rotas e serviços não dependam do
formato de erro de cada provedor.

As respostas de teste em `backend/tests/fixtures/ana/` são exemplos montados a
partir dos mocks existentes. Até haver capturas reais autorizadas, elas não devem
ser descritas como respostas verificadas da API.
