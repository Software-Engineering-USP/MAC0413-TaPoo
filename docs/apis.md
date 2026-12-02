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
