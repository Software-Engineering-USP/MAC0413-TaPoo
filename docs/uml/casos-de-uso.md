# Diagrama de casos de uso

Os casos de uso abaixo correspondem a funções que **existem hoje** nas telas do
frontend (`frontend/src/routes/`, `frontend/src/components/`) e nas rotas da API
(`backend/app/api/routers/`). A fonte PlantUML equivalente, para exportar em PNG/SVG,
está em [`casos-de-uso.puml`](casos-de-uso.puml).

## Atores

| Ator | Tipo | Papel |
|---|---|---|
| Cidadão | Primário (humano) | Pessoa que abre o site para saber se há risco de inundação perto de onde mora, trabalha ou vai passar. Não precisa de conta. |
| Operador | Primário (humano) | Quem implanta e mantém o serviço: escolhe a fonte de dados, o banco, o intervalo de coleta e confere o healthcheck. Não há tela de administração; tudo é feito por variáveis de ambiente. |
| Agendador | Primário (tempo) | `AgendadorColeta` dispara a coleta a cada `COLETA_INTERVALO_MINUTOS`. |
| ANA — Hidro Webservice | Secundário (sistema externo) | Fornece inventário de estações e séries telemétricas de nível, vazão e chuva. |
| Open-Meteo | Secundário (sistema externo) | Fornece a previsão horária de chuva usada pela regra `RegraChuvaPrevisao`. |
| INMET | Secundário (dados de referência) | Normais climatológicas 1991–2020 de precipitação. Não é chamado em tempo de execução: os dados foram importados para um JSON versionado. |

O CEMADEN foi avaliado como fonte (issue #1), mas **não** é usado pelo código; por isso
não aparece como ator. Ver [`../apis.md`](../apis.md).

## Diagrama

```mermaid
flowchart LR
    Cidadao(["👤 Cidadão"])
    Operador(["👤 Operador"])
    Tempo(["⏱ Agendador"])
    ANA[["ANA<br/>Hidro Webservice"]]
    OM[["Open-Meteo"]]
    INMET[["INMET<br/>normais 1991–2020"]]

    subgraph TaPoo["Sistema TaPoo"]
        direction TB
        UC01(["UC01 Ver mapa de estações com severidade"])
        UC02(["UC02 Buscar estação por cidade, nome ou rio"])
        UC03(["UC03 Filtrar estações por UF"])
        UC04(["UC04 Ver detalhe da estação"])
        UC05(["UC05 Ver gráficos de nível e chuva por período"])
        UC06(["UC06 Ver limites (cotas) da estação"])
        UC07(["UC07 Comparar chuva do mês com a normal"])
        UC08(["UC08 Ver alertas ativos e explicação"])
        UC09(["UC09 Ver histórico de alertas da estação"])
        UC10(["UC10 Salvar / remover local de interesse"])
        UC11(["UC11 Ver situação dos locais salvos"])
        UC12(["UC12 Consultar emergência e orientações"])
        UC13(["UC13 Consultar situação de um município"])
        UC20(["UC20 Sincronizar inventário de estações"])
        UC21(["UC21 Coletar medições novas"])
        UC22(["UC22 Avaliar regras e emitir / escalar / encerrar alertas"])
        UC23(["UC23 Configurar fonte, banco e intervalo"])
        UC24(["UC24 Verificar saúde da API"])
    end

    Cidadao --- UC01 & UC02 & UC03 & UC04 & UC08 & UC09 & UC10 & UC11 & UC12 & UC13
    UC04 -. include .-> UC05 & UC06 & UC07
    UC01 -. include .-> UC20
    UC02 -. include .-> UC20
    UC05 -. include .-> UC21
    Tempo --- UC21
    UC21 -. include .-> UC22
    Operador --- UC23 & UC24
    UC20 --- ANA
    UC21 --- ANA
    UC22 --- OM
    UC07 --- INMET
```

Mermaid não tem notação própria de casos de uso; o diagrama usa elipses (`([ ])`) para
casos de uso, setas tracejadas para `<<include>>` e caixas duplas para sistemas
externos. O `.puml` usa a notação UML padrão.

## Descrição dos casos de uso

| Caso | Ator | Onde está | Fluxo principal |
|---|---|---|---|
| UC01 Ver mapa de estações com severidade | Cidadão | `MapView.jsx`, `GET /estacoes` | O mapa (Leaflet + OpenStreetMap) mostra as estações com marcador colorido pela severidade (`NORMAL`, `ATENCAO`, `ALERTA`, `EMERGENCIA`) e legenda. |
| UC02 Buscar estação | Cidadão | campo de busca do `MapView.jsx`, `GET /estacoes?q=` | Digita cidade, nome da estação ou rio; a busca ignora acentos e maiúsculas. Locais salvos também aparecem. |
| UC03 Filtrar por UF | Cidadão | seletor de UF do `MapView.jsx`, `GET /estacoes?uf=` | Escolhe a UF; com a ANA, o inventário daquela UF é baixado na primeira vez e fica em cache. |
| UC04 Ver detalhe da estação | Cidadão | `StationDetailRoute.jsx`, `GET /estacoes/{codigo}` | Abre `/estacoes/:codigo`: nome, rio, município, situação, última atualização e origem dos dados. |
| UC05 Ver gráficos | Cidadão | `StationDetailRoute.jsx`, `GET /estacoes/{codigo}/medicoes` | Escolhe o período; a API coleta na fonte o que faltar (até 31 dias) e devolve a série. |
| UC06 Ver limites | Cidadão | `StationDetailRoute.jsx`, `GET /estacoes/{codigo}/limites` | Os limiares das regras da estação aparecem como linhas no gráfico. Lista vazia = estação sem regra cadastrada. |
| UC07 Chuva do mês × normal | Cidadão | `MonthlyRainCard.jsx`, `GET /estacoes/{codigo}/chuva-mensal` | Mostra o acumulado do mês, a normal da estação INMET mais próxima e a classificação `SEM_DADOS`/`ABAIXO`/`NORMAL`/`ACIMA`. |
| UC08 Ver alertas ativos | Cidadão | `ActiveAlertsCard.jsx`, `GET /alertas` | Lista os alertas ativos (com filtro opcional por `uf`), mais graves primeiro, com a mensagem explicativa e os fatores que os geraram. |
| UC09 Histórico de alertas | Cidadão (via API) | `GET /estacoes/{codigo}/alertas` | Alertas ativos e encerrados da estação, do mais recente ao mais antigo. A rota existe e está no cliente (`listarHistoricoAlertasEstacao`), mas nenhuma tela a usa ainda. |
| UC10 Salvar / remover local | Cidadão | `SavedPlacesCard.jsx`, `AppDialogs.jsx`, `/me/locais` | Dá nome ao ponto atual do mapa; salva no `localStorage` do navegador ou, com conta opcional (`/auth/*`), persiste no servidor via `/me/locais`. |
| UC11 Situação dos locais salvos | Cidadão | `useSituacaoLocais.js`, `useNotificacoes.js`, `GET /estacoes/proximas` | Para cada local salvo, resume a pior severidade das estações num raio de 5 km e pode notificar (navegador ou e-mail via `/me/notificacoes`). |
| UC12 Emergência e orientações | Cidadão | `DashboardContent.jsx`, `CivilDefenseWarning.jsx` | Telefones 112, 190, 192, 193, 199 com links `tel:`, orientações do Ministério da Saúde e o aviso de que o site não substitui a Defesa Civil. Não depende da API. |
| UC13 Situação de um município | Cidadão (via API) | `GET /municipios/{uf}/{nome}/situacao` | Pior severidade entre as estações do município. A rota existe e está no cliente (`obterSituacaoMunicipio`), mas nenhuma tela a usa ainda. |
| UC20 Sincronizar inventário | — (incluído) | `SincronizarEstacoes` | Busca estações na fonte e guarda no repositório. Após falha, espera um tempo antes de tentar de novo e responde com o que já tem salvo. |
| UC21 Coletar medições | Agendador | `ColetarMedicoes`, `AgendadorColeta` | Para cada estação monitorada, busca na fonte as medições a partir da última já gravada e as grava com upsert (repetidas não duplicam). Falha em uma estação não interrompe as outras. |
| UC22 Avaliar regras e alertas | — (incluído) | `MonitorarEstacoes`, `AvaliadorAlertas` | Avalia as regras da estação; emite alerta novo, escala a severidade, atualiza os motivos ou encerra o alerta quando volta ao normal. |
| UC23 Configurar | Operador | `.env`, `compose.yaml`, `render.yaml` | Define `FONTE`, `CENARIO_SIMULADO`, `REGRAS_ARQUIVO`, credenciais ANA, `REPO`, `DATABASE_URL`, `COLETA_INTERVALO_MINUTOS`, `CORS_ORIGENS`, `CICLO_TOKEN` e `SMTP_*`. |
| UC24 Verificar saúde | Operador | `GET /health`, `GET /metadados` | Confere se a API responde e se a fonte ativa é `real` ou `simulado`. |
