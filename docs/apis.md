# Fontes de dados externas

Este documento registra **quais fontes externas o TaPoo usa, para quê e por quê**
(issues #1, #34 e #35). Ele descreve o que está implementado em `backend/app/infra/`;
as alternativas avaliadas e não adotadas estão no fim.

## Resumo da decisão

| Necessidade | Fonte escolhida | Implementação | Situação |
|---|---|---|---|
| Inventário de estações e dados fluviais (nível, vazão) | ANA — Hidro Webservice, séries telemétricas adotadas | `infra/fontes/ana.py` (`FonteAna`) | Em uso quando há credenciais |
| Chuva observada (estações da ANA) | ANA — mesmas séries telemétricas (campo de chuva) | `FonteAna` | Em uso |
| Chuva observada (estações operadas pelo Cemaden) | Cemaden — Plataforma de Entrega de Dados (PED) | `infra/fontes/cemaden.py` (`FonteCemaden`) | Em uso com `CEMADEN_EMAIL`/`CEMADEN_SENHA` e inventário real |
| Previsão de chuva | Open-Meteo — Forecast API, precipitação horária, 7 dias | `infra/fontes/openmeteo.py` (`FonteOpenMeteo`) | Em uso pela regra `RegraChuvaPrevisao` |
| Referência climatológica de chuva | INMET — Normais Climatológicas 1991–2020 | `infra/normais/inmet.py` + JSON versionado | Em uso pela rota `/chuva-mensal` e pela regra genérica de chuva (`RegraChuvaPeloClima`) |
| Dados de demonstração e execução offline | Fonte simulada própria (`cenario-demo.json`) | `infra/fontes/simulada.py` (`FonteSimulada`; alias `FonteFake` em `fake.py`) | Em uso sem credenciais ou com `FONTE=simulada` |
| Mapa base | OpenStreetMap (tiles) | `frontend/src/components/MapView.jsx` | Em uso no frontend |

A fonte hidrológica é escolhida por `FONTE` em `criar_fonte()` (`backend/app/api/dependencias.py`):
- `FONTE=ana` seleciona a ANA e exige `ANA_IDENTIFICADOR` e `ANA_SENHA`.
- `FONTE=simulada` seleciona o cenário JSON sem chamadas de rede; `FONTE=fake` é mantido como alias por compatibilidade.
- Sem `FONTE`, credenciais ANA completas selecionam a ANA e a ausência delas seleciona a fonte simulada.

Como todas implementam a mesma porta (`FonteDadosHidrologicos` em `backend/app/aplicacao/portas.py`),
trocar de fonte não muda domínio nem casos de uso.

O inventário vem sempre da fonte escolhida acima. As **leituras** passam por
`FonteRoteada` (`backend/app/aplicacao/fonte_roteada.py`, decisão 11 de
[`decisoes.md`](decisoes.md)), que implementa a mesma porta e delega cada busca à fonte
do provedor da estação (`Estacao.provedor_leituras`: `ANA` ou `CEMADEN`, decisão 10).
`fontes_de_leituras()` monta esse roteamento: a fonte do inventário atende os provedores
que declara (a ANA só `ANA`; a simulada, todos), e o Cemaden ganha a `FonteCemaden` quando
há credenciais e o inventário é real. Estação de um provedor sem fonte registrada
responde "leituras ainda não integradas" (HTTP 409), em vez de uma série vazia.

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
- **Limitações conhecidas:** a ANA **não fornece cotas de alerta** nem severidade; os
  cotas fluviais são configuradas no TaPoo via `REGRAS_ARQUIVO` (sem esse arquivo, a ANA
  sobe sem regras de cota, para nunca associar limites fictícios a estações reais). A
  chuva tem a regra genérica pelo clima local, descrita na seção do INMET. A resposta pode
  ser lenta e há períodos de indisponibilidade, convertidos em `FonteIndisponivel` ou
  `ErroFonteAna` (HTTP 503 com `Retry-After`).
- **Piloto com estações reais:** `backend/app/infra/fontes/dados/regras-piloto-sgb-mundau.json`
  traz as cotas de referência de oito estações da bacia do rio Mundaú (SGB/CPRM, relatório
  de atividades de 2023). Use com `FONTE=ana` e
  `REGRAS_ARQUIVO=app/infra/fontes/dados/regras-piloto-sgb-mundau.json`.
- **Testes:** `backend/tests/infra/test_fonte_ana.py`, com fixtures em
  `backend/tests/fixtures/ana/`. Os testes não chamam a ANA de verdade.
  `inventario-real.json` e `medicoes-adotadas-reais.json` são capturas reais do
  HidroWebService (estação 15400000, 2026-11-29); os demais arquivos são exemplos
  sintéticos para casos de borda (detalhes no `README.md` da pasta).

## Cemaden (leituras das estações do Cemaden)

As estações operadas pelo Cemaden aparecem no inventário da ANA, mas a série
telemétrica da ANA não traz as leituras delas (decisão 10). `FonteCemaden`
(`backend/app/infra/fontes/cemaden.py`, #245) busca a chuva delas na Plataforma de
Entrega de Dados (PED) do Cemaden. O inventário continua vindo só da ANA.

**Configuração.** `CEMADEN_EMAIL` e `CEMADEN_SENHA`, o login do PED. A conta é criada
pelo Cemaden, a pedido (o manual do PED, v1.3, diz que nesta versão não há cadastro
pelo site). Com o login e o inventário da ANA, a fonte entra em `fontes_de_leituras`.
Sem ele, as estações do Cemaden continuam como "leituras ainda não integradas". Não
configure o token: ele vale 4 h e o app o renova sozinho.

**API, conferida em 2026-12-01** (o Swagger fica em `https://sws.cemaden.gov.br/PED/api/ui/`):

- Token: `POST https://sgaa.cemaden.gov.br/SGAA/rest/controle-token/tokens` com
  `{"email", "password"}` devolve `{"token", "timeToExp"}`. O token vai no header
  `token` das outras chamadas.
- Cadastro: `GET /pcds-cadastro/dados-cadastrais` sem filtros devolve as cerca de 5.700
  estações do país em JSON (3 MB). Respondeu em 1,6 s e, em outro momento, em 62 s.
- Leituras de uma estação: `GET /pcds/dados_pcd?rede=11&codigo=355030853A&sensor=10&inicio=aaaaMMddHHmm&fim=…`.
- Leituras de uma UF: `GET /pcds/dados_rede?rede=11&uf=SP&sensor=10&inicio=…&fim=…`.
- As duas de leituras respondem texto separado por `;`, não JSON (`formato=JSON` é
  ignorado), depois de um aviso de que o horário é UTC. O sensor 10 é a chuva, em mm
  acumulados desde a leitura anterior: de hora em hora sem chuva, com mais frequência
  quando chove. O sensor 240, intensidade da precipitação, é ignorado.
- Período máximo de 31 dias por consulta.

| Resposta | Significado | Tratamento |
|---|---|---|
| 401 "Token não encontrado" | token expirado ou inválido | renova o token e repete uma vez |
| 400 "O parâmetro token não pode ser vazio" | token em branco | renova o token e repete uma vez |
| 400 "…até 31 dia(s)" | período longo demais | erro (as janelas da fonte evitam) |
| 202 "Nenhum resultado…" | sem leituras no período | lista vazia |
| 500 "Erro" | falha passageira do servidor | repete uma vez |

O manual manda renovar o token em qualquer 400, mas o 400 de período longo não tem a ver
com o token. Por isso a fonte só renova quando a mensagem fala do token.

**Limite de 12 requisições por minuto.** A fonte cabe nele de três formas:

1. Toda requisição, inclusive o login, passa por `LimiteDeRequisicoes`, uma janela
   deslizante de 12 requisições em 61 s. Quem passaria do limite espera a vez.
2. Períodos que começam nas últimas 6 h, como os da coleta periódica, saem de uma consulta
   `dados_rede` da UF inteira, guardada por 5 minutos. Um ciclo gasta uma requisição por
   UF, não uma por estação. SP inteiro, 3,5 h de chuva: 556 estações, 200 kB, 2 a 10 s.
   Para isso valer sempre, a fonte declara `janela_maxima_da_coleta` de 5 h. A coleta
   nunca pede mais que isso para trás, nem na primeira vez de uma estação (que seriam
   2 dias) nem depois de uma estação ficar horas sem transmitir. Sem esse limite, um
   banco com centenas de estações do Cemaden faria um primeiro ciclo de centenas de
   requisições, perto de uma hora no limite de 12 por minuto. O que for mais antigo
   continua disponível sob demanda, na página da estação e na chuva do mês.
3. Períodos mais antigos, como a chuva do mês, usam `dados_pcd` em janelas de 31 dias,
   então um mês custa uma requisição. O cadastro é baixado uma vez por dia. Se o
   download falhar, a fonte segue com o cadastro anterior ou espera 5 minutos antes
   de tentar de novo.

O limite vale por processo. Com mais de um processo do backend, cada um teria o seu.

**Código da estação.** O `Codigo_Adicional` da ANA é o código do Cemaden sem a letra
final (`355030853` → `355030853A`, Pinheiros). Como o mesmo prefixo pode ter mais de
uma letra, a fonte procura no cadastro, nesta ordem:
- prefixo único;
- a única pluviométrica (`A` contra `H` hidrológica e `G` geotécnica);
- o nome igual ao da ANA sem o município (`SÃO PAULO_Cidade Líder` → `355030806B`).

Nas 799 estações do Cemaden que a ANA lista em SP, AL e PE:
- 672 têm prefixo único;
- 48 se resolvem pelo tipo;
- 10 se resolvem pelo nome;
- cerca de 78 (≈10%) não têm correspondente no Cemaden, nem pelo nome nem pela
  proximidade. Parecem desativadas, ficam sem leituras e geram um aviso no log, uma vez.

**Termos de uso.** O manual não traz termos de uso nem exigência de atribuição. Isso
precisa ser confirmado com o Cemaden.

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
  resultado (`SEM_DADOS`, `ABAIXO` < 80 %, `NORMAL` 80–120 %, `ACIMA` > 120 %).
- **Regra genérica de chuva (decisão 13):** com fonte real, `RegrasComPadraoDeChuva`
  dá a toda estação telemétrica que mede chuva, sem regra de chuva acumulada própria,
  uma `RegraChuvaPeloClima` de 24 h. Os limites são 20 %, 35 % e 50 % do maior valor
  entre a normal do mês e a média mensal do ano, da estação INMET mais próxima, com
  pisos de 30, 50 e 80 mm. É uma **heurística do TaPoo, não um critério oficial**; a
  página da estação diz que os limites são genéricos e de qual normal vieram.
- **Por que um arquivo e não uma API:** as normais mudam a cada 30 anos. Os dados de
  221 estações foram convertidos uma vez para
  `backend/app/infra/normais/dados/inmet-1991-2020-precipitacao.json` por
  `backend/scripts/importar_normais_inmet.py` (instruções no README), o que evita uma
  dependência de rede em tempo de execução.

## Fonte simulada (`FonteSimulada`)

`FonteSimulada` (`backend/app/infra/fontes/simulada.py`, reexportada como `FonteFake` em
`fake.py` por compatibilidade) carrega estações, perfis horários determinísticos e
limiares fictícios de `backend/app/infra/fontes/dados/cenario-demo.json` (20 estações,
códigos `90000001` a `90000020`, cobrindo todas as severidades: `NORMAL`, `ATENCAO`,
`ALERTA` e `EMERGENCIA`). Esse arquivo não é uma captura da ANA e não valida o contrato
real do serviço.

- `CENARIO_SIMULADO` permite apontar para outro JSON de estações e perfis.
- `REGRAS_ARQUIVO` substitui os limiares padrão; na fonte simulada, uma regra para
  estação ausente no cenário impede a API de subir (na ANA, o ciclo de coleta busca as
  estações das regras e registra no log, uma vez, os códigos desconhecidos).
- A API identifica a fonte em `GET /metadados` como `{"origem_dados": "simulado"}`
  (exibido no diálogo "Sobre"; o selo `DEMO` no mapa aparece quando `VITE_USAR_MOCKS=true`).
- Serve para desenvolvimento, testes e demonstração sem credenciais (ver [`demo.md`](demo.md)).

## Alternativas avaliadas e não adotadas

| Fonte | Por que não foi integrada |
|---|---|
| CEMADEN (alertas de risco) | As **leituras** dos pluviômetros do Cemaden são integradas (seção acima), mas os **alertas** que o Cemaden emite às defesas civis não são: não há API pública para eles, e o TaPoo não os redistribui. Os alertas do TaPoo vêm das regras próprias. |
| INMET (estações automáticas em tempo real) | Só as normais climatológicas são usadas. A chuva observada vem das estações da ANA, para que nível e chuva da mesma estação venham de uma única fonte. |
| IBGE (API de localidades) | O município de cada estação vem do inventário da ANA. O código de município da base Hidro não é o do IBGE, e a busca por município é feita pelo nome normalizado (`Municipio.corresponde`), sem precisar do código IBGE. |

Possíveis evoluções: usar o código IBGE para cruzar municípios com dados
socioeconômicos e incluir uma fonte de risco geológico (deslizamentos), que hoje está
fora do escopo.
