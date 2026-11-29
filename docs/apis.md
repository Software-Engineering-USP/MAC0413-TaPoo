# Fontes de dados externas

Este documento registra **quais fontes externas o TaPoo usa, para quê e por quê**
(issues #1, #34 e #35). Ele descreve o que está implementado em `backend/app/infra/`;
as alternativas avaliadas e não adotadas estão no fim.

## Resumo da decisão

| Necessidade | Fonte escolhida | Implementação | Situação |
|---|---|---|---|
| Inventário de estações e dados fluviais (nível, vazão) | ANA — Hidro Webservice, séries telemétricas adotadas | `infra/fontes/ana.py` (`FonteAna`) | Em uso quando há credenciais |
| Chuva observada | ANA — mesmas séries telemétricas (campo de chuva) | `FonteAna` | Em uso |
| Previsão de chuva | Open-Meteo — Forecast API, precipitação horária, 7 dias | `infra/fontes/openmeteo.py` (`FonteOpenMeteo`) | Em uso pela regra `RegraChuvaPrevisao` |
| Referência climatológica de chuva | INMET — Normais Climatológicas 1991–2020 | `infra/normais/inmet.py` + JSON versionado | Em uso pela rota `/chuva-mensal` |
| Dados de demonstração | Fonte simulada própria | `infra/fontes/fake.py` (`FonteFake`) | Em uso sem credenciais ou com `FONTE=simulada` |
| Mapa base | OpenStreetMap (tiles) | `frontend/src/components/MapView.jsx` | Em uso no frontend |

A fonte hidrológica é escolhida por `FONTE` (`ana`, `fake`/`simulada` ou vazio) em
`criar_fonte()` (`backend/app/api/dependencias.py`). Como todas implementam a mesma
porta (`FonteDadosHidrologicos`), trocar de fonte não muda domínio nem casos de uso.

## ANA — Hidro Webservice

- **O que é:** serviço da Agência Nacional de Águas e Saneamento Básico com o inventário
  e as séries da Rede Hidrometeorológica Nacional.
- **Endereço:** `https://www.ana.gov.br/hidrowebservice/EstacoesTelemetricas`
  (configurável em `ANA_BASE_URL`).
- **Acesso:** exige cadastro na ANA. A autenticação (`OAUth/v1`) recebe os cabeçalhos
  `Identificador` e `Senha` e devolve um token, que o adaptador guarda até pouco antes de
  expirar e renova quando a ANA recusa a sessão (401/403).
- **Rotas usadas:**
  - `HidroInventarioEstacoes/v1` por UF: lista de estações, carregada sob demanda na
    primeira consulta de cada UF e guardada em cache no processo;
  - `HidroinfoanaSerieTelemetricaAdotada/v1`: medições adotadas de cota, vazão e chuva
    de uma estação, pedidas em janelas compatíveis com os intervalos aceitos pela ANA.
- **Formato:** JSON com envelope `{ status, code, message, items }`. As datas vêm sem
  fuso; o adaptador as interpreta em `America/Sao_Paulo` e converte para UTC.
- **Por que foi escolhida:** é a fonte oficial de nível de rio no Brasil, cobre todas as
  UFs, oferece séries telemétricas próximas do tempo real e expõe tanto estações
  fluviométricas quanto pluviométricas, o que permite medir rio e chuva com um único
  adaptador.
- **Limitações conhecidas:** a ANA **não fornece cotas de alerta** nem severidade (essas
  regras são do TaPoo, configuradas por estação; ver "Limitações" no README); a resposta
  pode ser lenta e há períodos de indisponibilidade, tratados como `FonteIndisponivel`
  (HTTP 503 com `Retry-After`); o OpenAPI oficial não tipa o conteúdo de `items`, então
  os nomes de campo foram mapeados a partir de respostas observadas.
- **Testes:** `backend/tests/infra/test_fonte_ana.py`, com as respostas em
  `backend/tests/fixtures/ana/`. Os testes não chamam a ANA de verdade.

O resumo das rotas da ANA que guiou o modelo está na seção 0 de
[`diagramas-de-classe-ana.md`](diagramas-de-classe-ana.md).

## Open-Meteo — previsão de chuva

- **Endereço:** `https://api.open-meteo.com/v1/forecast?latitude=…&longitude=…&hourly=precipitation&timezone=GMT&forecast_days=7`.
- **Acesso:** sem cadastro nem chave para uso não comercial.
- **Uso no TaPoo:** `MonitorarEstacoes` pede a previsão para a coordenada da estação
  quando ela tem uma `RegraChuvaPrevisao`; a regra soma a chuva prevista nas próximas
  horas da janela configurada.
- **Por que foi escolhida:** é gratuita, sem cadastro, aceita qualquer coordenada e
  devolve séries horárias simples de ler.
- **Falhas:** erro de rede ou resposta inválida vira `FonteIndisponivel`; a falha é
  registrada no log e a avaliação continua com as demais regras.
- **Testes:** `backend/tests/infra/test_fonte_openmeteo.py`, com resposta simulada.

## INMET — Normais Climatológicas 1991–2020

- **Origem:** planilhas oficiais em <https://portal.inmet.gov.br/normais>
  (`Normal-Climatologica-PREC.xlsx` e `Normal-Climatologica-ESTAÇÕES.xlsx`).
- **Uso no TaPoo:** `CompararChuvaComNormal` compara a chuva acumulada no mês corrente
  em uma estação ANA com a normal mensal da estação INMET mais próxima e classifica o
  resultado (`ABAIXO` < 80 %, `NORMAL` 80–120 %, `ACIMA` > 120 %).
- **Por que um arquivo e não uma API:** as normais mudam a cada 30 anos. Os dados de
  221 estações foram convertidos uma vez para
  `backend/app/infra/normais/dados/inmet-1991-2020-precipitacao.json` por
  `backend/scripts/importar_normais_inmet.py` (instruções no README), o que evita uma
  dependência de rede em tempo de execução.

## Fonte simulada (`FonteFake`)

Cinco estações **fictícias** (códigos `90000001` a `90000005`) em cidades reais, com
séries horárias determinísticas que terminam no instante atual e cobrem os cenários
de alerta (rio subindo até `ALERTA`, chuva forte até `EMERGENCIA`, estações normais e
uma convencional sem coleta). É a única fonte que traz regras de alerta prontas
(`regras_de_exemplo()`) e a API a identifica em `GET /metadados` como
`{"origem_dados": "simulado"}`, o que faz o frontend exibir o aviso de demonstração.
Serve para desenvolvimento, testes e demonstração sem credenciais
(ver [`demo.md`](demo.md)).

## Alternativas avaliadas e não adotadas

| Fonte | Por que não foi integrada |
|---|---|
| CEMADEN | Monitora riscos de desastres e publica dados de pluviômetros, mas o projeto não validou um acesso programático estável e documentado aos dados; os alertas do CEMADEN são enviados às defesas civis, e o TaPoo não os redistribui. A ANA já cobre chuva observada e nível de rio. |
| INMET (estações automáticas em tempo real) | Só as normais climatológicas são usadas. A chuva observada vem das estações da ANA, para que nível e chuva da mesma estação venham de uma única fonte. |
| IBGE (API de localidades) | O município de cada estação vem do inventário da ANA. O código de município da base Hidro não é o do IBGE, e a busca por município é feita pelo nome normalizado (`Municipio.corresponde`), sem precisar do código IBGE. |

Possíveis evoluções: usar o código IBGE para cruzar municípios com dados
socioeconômicos e incluir uma fonte de risco geológico (deslizamentos), que hoje está
fora do escopo.
