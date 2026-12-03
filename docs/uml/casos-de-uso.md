# Diagrama de casos de uso

Os casos de uso abaixo correspondem a funções que **existem hoje** nas telas do
frontend (`frontend/src/routes/`, `frontend/src/components/`) e nas rotas da API
(`backend/app/api/routers/`). A fonte PlantUML equivalente, para exportar em PNG/SVG,
está em [`casos-de-uso.puml`](casos-de-uso.puml).

## Atores

| Ator | Tipo | Papel |
|---|---|---|
| Cidadão | Primário (humano) | Pessoa que abre o site para saber se há risco de inundação perto de onde mora, trabalha ou vai passar. Não precisa de conta. |
| Cidadão com conta | Primário (humano) | Especialização do Cidadão: criou uma conta opcional e pode configurar avisos por email. |
| Operador | Primário (humano) | Quem implanta e mantém o serviço: escolhe a fonte de dados, as regras, o banco, o intervalo de coleta e o email, e confere o healthcheck. Não há tela de administração; tudo é feito por variáveis de ambiente. |
| Agendador | Primário (tempo) | `AgendadorColeta` dispara a coleta a cada `COLETA_INTERVALO_MINUTOS`; no Render, o workflow `ciclo` do GitHub Actions chama `POST /interno/ciclo` a cada 15 minutos. |
| ANA - Hidro Webservice | Secundário (sistema externo) | Fornece o inventário de estações (inclusive as operadas pelo Cemaden) e as séries telemétricas de nível, vazão e chuva das estações da ANA. |
| Cemaden - PED | Secundário (sistema externo) | Fornece a chuva das estações operadas pelo Cemaden, que a ANA lista mas cujas leituras não publica (`FonteCemaden`, decisão 12). Só entra com `CEMADEN_EMAIL`/`CEMADEN_SENHA` e inventário real. |
| Open-Meteo | Secundário (sistema externo) | Fornece a previsão horária de chuva usada pela regra `RegraChuvaPrevisao`. |
| Servidor SMTP | Secundário (sistema externo) | Entrega os avisos por email quando `SMTP_HOST` está configurado. |

O **INMET não é ator**: o sistema não o consulta em tempo de execução. As normais
climatológicas 1991–2020 foram importadas uma vez das planilhas do INMET
(`backend/scripts/importar_normais_inmet.py`) para um JSON versionado dentro do sistema
(`backend/app/infra/normais/dados/inmet-1991-2020-precipitacao.json`). Por isso o
diagrama mostra esse arquivo como um depósito de dados interno, lido pela chuva do mês
(UC07) e pela regra genérica de chuva (UC22). Os **alertas** que o Cemaden envia às
defesas civis também não são usados: do Cemaden, só as leituras dos pluviômetros. Ver
[`../apis.md`](../apis.md).

## Diagrama

```mermaid
flowchart LR
    Cidadao(["👤 Cidadão"])
    Conta(["👤 Cidadão com conta"])
    Operador(["👤 Operador"])
    Tempo(["⏱ Agendador"])
    ANA[["ANA<br/>Hidro Webservice"]]
    CEM[["Cemaden<br/>PED"]]
    OM[["Open-Meteo"]]
    SMTP[["Servidor SMTP"]]

    subgraph HyBRo["Sistema HyBRo"]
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
        UC14(["UC14 Ver minha localização e estações próximas"])
        UC15(["UC15 Criar conta, entrar e sair"])
        UC16(["UC16 Configurar avisos por email"])
        UC17(["UC17 Descadastrar-se pelo link do email"])
        UC20(["UC20 Sincronizar inventário de estações"])
        UC21(["UC21 Coletar medições novas"])
        UC22(["UC22 Avaliar regras e emitir / escalar / encerrar alertas"])
        UC23(["UC23 Configurar fonte, banco e intervalo"])
        UC24(["UC24 Verificar saúde da API"])
        UC25(["UC25 Avisar donos de locais afetados"])
        NORMAIS[("Normais INMET 1991–2020<br/>(JSON versionado, sem rede)")]
    end

    Cidadao --- UC01 & UC02 & UC03 & UC04 & UC08 & UC09 & UC10 & UC11 & UC12 & UC13 & UC14 & UC15
    Conta -. especializa .-> Cidadao
    Conta --- UC16 & UC17
    UC04 -. include .-> UC05 & UC06 & UC07
    UC01 -. include .-> UC20
    UC02 -. include .-> UC20
    UC05 -. include .-> UC21
    Tempo --- UC21
    UC21 -. include .-> UC22
    UC25 -. extend .-> UC22
    UC25 --- SMTP
    Operador --- UC23 & UC24
    UC20 --- ANA
    UC21 --- ANA
    UC21 --- CEM
    UC22 --- OM
    UC07 -. lê .-> NORMAIS
    UC22 -. lê .-> NORMAIS
```

Mermaid não tem notação própria de casos de uso; o diagrama usa elipses (`([ ])`) para
casos de uso, setas tracejadas para `<<include>>`, `<<extend>>` e a generalização entre
atores, caixas duplas para sistemas externos e um cilindro para o arquivo de normais, que
fica dentro do sistema. O `.puml` usa a notação UML padrão.

## Descrição dos casos de uso

| Caso | Ator | Onde está | Fluxo principal |
|---|---|---|---|
| UC01 Ver mapa de estações com severidade | Cidadão | `MapView.jsx`, `GET /estacoes` | O mapa (Leaflet + OpenStreetMap) mostra as estações com marcador colorido pela severidade (`NORMAL`, `ATENCAO`, `ALERTA`, `EMERGENCIA`) e legenda. Estações próximas são agrupadas, e o grupo leva a cor da estação mais grave; estações sem leituras integradas têm marcador neutro e não contam na cor do grupo. As áreas sob alerta (5 km) cobrem o país inteiro, qualquer que seja a UF, e a caixa "Mostrar estações" da legenda esconde os marcadores para deixar só essas áreas; uma busca volta a mostrá-los. |
| UC02 Buscar estação | Cidadão | campo de busca do `MapView.jsx`, `GET /estacoes?q=` | Digita cidade, nome da estação ou rio; a busca ignora acentos e maiúsculas. Locais salvos também aparecem. |
| UC03 Filtrar por UF | Cidadão | seletor de UF do `MapView.jsx`, `GET /estacoes?uf=` | Escolhe a UF; com a ANA, o inventário daquela UF é baixado na primeira vez e fica em cache. |
| UC04 Ver detalhe da estação | Cidadão | `StationDetailRoute.jsx`, `GET /estacoes/{codigo}` | Abre `/estacoes/:codigo`: nome, rio, município, situação, última atualização e origem dos dados. A API informa em `leituras_integradas` se as leituras do provedor da estação estão integradas, e a rota de medições responde 409 quando não estão. Nesse caso a tela mostra o selo "Sem leituras", diz qual provedor publica as leituras e não pede medições nem chuva do mês; no mapa, a estação ganha um marcador neutro tracejado (#244). Isso é diferente de "sem leitura recente", quando a estação deveria ter transmitido e não o fez. |
| UC05 Ver gráficos | Cidadão | `StationDetailRoute.jsx`, `GET /estacoes/{codigo}/medicoes` | Escolhe o período; a API coleta na fonte o que faltar (até 31 dias) e devolve a série. |
| UC06 Ver limites | Cidadão | `StationDetailRoute.jsx`, `GET /estacoes/{codigo}/limites` | Os limiares das regras da estação aparecem como linhas no gráfico e num card, com o aviso de que as cotas não vêm da ANA e podem ser ilustrativas. Com fonte real, estação telemétrica com pluviômetro e sem regra de chuva própria mostra os limites genéricos de chuva em 24 h, identificados como tais e com a normal de origem. Lista vazia = estação sem regra. |
| UC07 Chuva do mês × normal | Cidadão | `MonthlyRainCard.jsx`, `GET /estacoes/{codigo}/chuva-mensal` | Mostra o acumulado do mês, a normal da estação INMET mais próxima e a classificação `SEM_DADOS`/`ABAIXO`/`NORMAL`/`ACIMA`. |
| UC08 Ver alertas ativos | Cidadão | `ActiveAlertsCard.jsx`, `GET /alertas?uf=` | Lista os alertas ativos da UF selecionada, mais graves primeiro, com a mensagem explicativa e os fatores que os geraram. |
| UC09 Histórico de alertas | Cidadão (via API) | `GET /estacoes/{codigo}/alertas` | Alertas ativos e encerrados da estação, do mais recente ao mais antigo. A rota existe e está no cliente (`listarHistoricoAlertasEstacao`), mas nenhuma tela a usa ainda. |
| UC10 Salvar / remover local | Cidadão | `SavedPlacesCard.jsx`, `AppDialogs.jsx`, `useLocaisSalvos.js`, `GET`/`POST /me/locais`, `PATCH`/`DELETE /me/locais/{id}` | Dá nome ao ponto atual do mapa, ou a um ponto escolhido clicando no mapa, e escolhe o raio do local (1, 2, 5, 10, 20 ou 50 km; 5 km por padrão na interface). Sem conta, a lista fica no `localStorage` do navegador; com sessão ativa, fica na conta (`/me/locais`), e no primeiro acesso o app oferece importar os locais do navegador sem apagar a cópia local. |
| UC11 Situação dos locais salvos | Cidadão | `useSituacaoLocais.js`, `GET /estacoes/proximas` | Para cada local salvo, resume a pior severidade das estações no raio escolhido para o local (5 km por padrão na interface; `POST /me/locais` sem `raio_km` grava 10 km). Também pede as estações próximas de um local salvo no mapa (UC14). |
| UC12 Emergência e orientações | Cidadão | `DashboardContent.jsx`, `CivilDefenseWarning.jsx` | Telefones 190, 192, 193 e 199 com links `tel:` (e o 112, que no Brasil só é uma alternativa para celular encaminhada à emergência local, normalmente o 190), orientações do Ministério da Saúde e o aviso de que o site não substitui a Defesa Civil. Não depende da API. |
| UC13 Situação de um município | Cidadão (via API) | `GET /municipios/{uf}/{nome}/situacao` | Pior severidade entre as estações do município. A rota existe e está no cliente (`obterSituacaoMunicipio`), mas nenhuma tela a usa ainda. |
| UC14 Minha localização e estações próximas | Cidadão | `useMinhaLocalizacao.js`, `MapView.jsx`, `GET /estacoes/proximas` | Com a permissão do navegador, mostra a posição no mapa e lista as estações num raio de 5, 10, 25 ou 50 km. Se a estação mais próxima é de outra UF, oferece trocar a UF do mapa. |
| UC15 Criar conta, entrar e sair | Cidadão | `AccountDialog.jsx`, `useSessao.js`, `POST /auth/cadastro`, `/auth/login`, `/auth/logout`, `GET /auth/me` | Cria a conta (nome, email, senha) ou entra; o token fica no `localStorage` e é validado com `/auth/me` ao reabrir o app. Sair encerra a sessão na API. |
| UC16 Configurar avisos por email | Cidadão com conta | `NotificationSettings.jsx`, `GET /me/notificacoes`, `PUT /me/notificacoes/{canal}` | Liga ou desliga os avisos por email e escolhe a severidade mínima (Atenção, Alerta ou Emergência). |
| UC17 Descadastrar-se | Cidadão com conta | `GET`/`POST /notificacoes/descadastro?token=` | Abre o link assinado do email (ou o botão "unsubscribe" do cliente de email) e confirma; a preferência é desligada sem precisar entrar na conta. |
| UC20 Sincronizar inventário | - (incluído) | `SincronizarEstacoes` | Busca estações na fonte e guarda no repositório. Após falha, espera um tempo antes de tentar de novo e responde com o que já tem salvo. |
| UC21 Coletar medições | Agendador | `ColetarMedicoes`, `AgendadorColeta`, `POST /interno/ciclo` | Para cada estação monitorada com leituras integradas, busca na fonte do provedor dela (ANA ou Cemaden, via `FonteRoteada`) as medições a partir da última já gravada e as grava com upsert (repetidas não duplicam). Falha em uma estação não interrompe as outras. |
| UC22 Avaliar regras e alertas | - (incluído) | `MonitorarEstacoes`, `AvaliadorAlertas` | Avalia as regras da estação (as cadastradas e, com fonte real, a regra genérica de chuva pelo clima local, de `RegrasComPadraoDeChuva`); emite alerta novo, escala a severidade, atualiza os motivos ou encerra o alerta quando volta ao normal. |
| UC23 Configurar | Operador | `.env`, `compose.yaml`, `render.yaml` | Define `FONTE`, credenciais ANA e Cemaden, `CENARIO_SIMULADO`, `REGRAS_ARQUIVO`, `REPO`, `DATABASE_URL`, `COLETA_INTERVALO_MINUTOS`, `CICLO_TOKEN`, `CORS_ORIGENS` e o SMTP dos avisos. |
| UC24 Verificar saúde | Operador | `GET /health`, `GET /metadados` | Confere se a API responde e se a fonte ativa é `real` ou `simulado`. |
| UC25 Avisar donos de locais afetados | - (estende UC22) | `AvisarLocaisAfetados`, `CanalEmail`, `CanalDeLog` | Quando um alerta abre ou se agrava, avisa os donos dos locais salvos no raio da estação que têm a preferência ligada e a severidade mínima atingida; respeita o intervalo mínimo entre avisos e envia por email (ou log, sem SMTP). |
