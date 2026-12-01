# Contrato da API

<!-- Gerado por backend/scripts/gerar_contrato.py; não edite à mão. -->

Formato das respostas da API do TaPoo, gerado a partir do `/openapi.json` e de chamadas reais à API com a `FonteFake` e o relógio fixo em `2026-01-10T12:00:00+00:00`. Os mesmos exemplos, completos, estão em `frontend/src/mocks/`, para o front funcionar sem o backend.

Para regerar depois de mudar uma rota ou `backend/app/api/schemas.py`:

```bash
cd backend
uv run python -m scripts.gerar_contrato
```

Datas estão em ISO 8601 com fuso (UTC). Os `id` nos exemplos são fixos e o token de sessão aparece como `token-de-exemplo`; na API real são UUIDs e tokens aleatórios.

## Mocks

| Arquivo | Requisição | Status | Conteúdo |
|---|---|---|---|
| `estacoes.json` | `GET /estacoes` | 200 | Todas as estações, com a situação de cada uma. |
| `estacoes-busca.json` | `GET /estacoes?q=tiete` | 200 | Busca por nome, município ou rio. |
| `estacoes-proximas.json` | `GET /estacoes/proximas?lat=-23.55&lon=-46.63&raio_km=100` | 200 | Estações num raio, da mais próxima para a mais distante. |
| `estacao.json` | `GET /estacoes/90000001` | 200 | Detalhe de uma estação em alerta. |
| `estacao-sem-leituras.json` | `GET /estacoes/2346728` | 200 | Estação do Cemaden: o app ainda não busca as leituras dela (`leituras_integradas: false`). |
| `erro-409-leituras.json` | `GET /estacoes/2346728/medicoes?grandeza=CHUVA` | 409 | Leituras de uma estação cujo provedor ainda não está integrado. |
| `medicoes-nivel.json` | `GET /estacoes/90000001/medicoes?grandeza=NIVEL` | 200 | Série de nível das últimas 24 h (padrão). |
| `medicoes-chuva.json` | `GET /estacoes/90000004/medicoes?grandeza=CHUVA` | 200 | Série de chuva das últimas 24 h. |
| `chuva-mensal.json` | `GET /estacoes/90000004/chuva-mensal` | 200 | Chuva do mês corrente comparada à normal do INMET mais próxima. |
| `limites-cota.json` | `GET /estacoes/90000001/limites` | 200 | Limites de uma estação fluviométrica (cotas de referência). |
| `limites-chuva.json` | `GET /estacoes/90000004/limites` | 200 | Limites de uma estação pluviométrica (chuva acumulada e previsão). |
| `alertas.json` | `GET /alertas` | 200 | Alertas ativos, do mais grave para o menos grave. |
| `alertas-estacao.json` | `GET /estacoes/90000004/alertas` | 200 | Histórico de alertas (ativos e encerrados) de uma estação. |
| `municipio-situacao.json` | `GET /municipios/RJ/Petr%C3%B3polis/situacao` | 200 | Situação de um município: a pior entre as suas estações. |
| `metadados.json` | `GET /metadados` | 200 | Origem dos dados servidos pela API. |
| `auth-cadastro.json` | `POST /auth/cadastro` | 201 | Cria a conta e já devolve uma sessão. |
| `auth-login.json` | `POST /auth/login` | 200 | Abre uma sessão com email e senha. |
| `auth-me.json` | `GET /auth/me` | 200 | Dono da sessão do token enviado. |
| `locais-criar.json` | `POST /me/locais` | 201 | Salva um local e devolve a situação das estações no raio. |
| `locais.json` | `GET /me/locais` | 200 | Locais da conta, cada um com a sua situação. |
| `locais-atualizar.json` | `PATCH /me/locais/{local}` | 200 | Renomeia o local e diminui o raio; o resto fica como estava. |
| `notificacoes.json` | `GET /me/notificacoes` | 200 | Preferências por canal; uma conta nova começa com os avisos desligados. |
| `notificacoes-email.json` | `PUT /me/notificacoes/EMAIL` | 200 | Liga os avisos por email a partir de ALERTA. |
| `erro-404.json` | `GET /estacoes/1` | 404 | Recurso inexistente. |
| `erro-422.json` | `GET /estacoes/proximas?lat=200&lon=0` | 422 | Parâmetro inválido: `detail` legível e `erros` detalhados. |
| `erro-401.json` | `GET /auth/me` | 401 | Rota que exige conta, chamada sem token; vem com `WWW-Authenticate: Bearer`. |
| `erro-409.json` | `POST /auth/cadastro` | 409 | Cadastro com um email que já tem conta. |

## Rotas

### `GET /health`

**Resposta 200:** `object`

### `GET /metadados`

Metadados da fonte ativa para distinguir dados reais de demonstração.

**Resposta 200:** `object`

Exemplo: `GET /metadados`. Origem dos dados servidos pela API. Resposta completa em `frontend/src/mocks/metadados.json`; trecho:

```json
{
  "origem_dados": "simulado"
}
```

### `GET /estacoes`

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `uf` | query | não | `string` \| `null` | tamanho ≥ 2, tamanho ≤ 2 |  |  |
| `tipo` | query | não | [`TipoEstacao`](#tipoestacao) \| `null` |  |  |  |
| `apenas_telemetricas` | query | não | `boolean` |  | `false` |  |
| `q` | query | não | `string` \| `null` | tamanho ≥ 2, tamanho ≤ 100 |  | Busca por nome da estação, município ou rio (sem acento e maiúsculas). |

**Resposta 200:** lista de [`EstacaoOut`](#estacaoout)

Exemplo: `GET /estacoes`. Todas as estações, com a situação de cada uma. Resposta completa em `frontend/src/mocks/estacoes.json`; trecho:

```json
[
  {
    "codigo": 2346728,
    "nome": "SÃO PAULO_Pinheiros",
    "tipo": "PLUVIOMETRICA",
    "latitude": -23.5631,
    "longitude": -46.7024,
    "uf": "SP",
    "municipio": "São Paulo",
    "rio": null,
    "operando": true,
    "telemetrica": true,
    "provedor_leituras": "CEMADEN",
    "leituras_integradas": false,
    "grandezas": [
      "CHUVA"
    ],
    "severidade": "NORMAL",
    "severidade_rotulo": "Normal",
    "alerta": null
  }
]
```

Exemplo: `GET /estacoes?q=tiete`. Busca por nome, município ou rio. Resposta completa em `frontend/src/mocks/estacoes-busca.json`; trecho:

```json
[
  {
    "codigo": 90000001,
    "nome": "Rio Tietê - São Paulo (exemplo)",
    "tipo": "FLUVIOMETRICA",
    "latitude": -23.52,
    "longitude": -46.63,
    "uf": "SP",
    "municipio": "São Paulo",
    "rio": "Rio Tietê",
    "operando": true,
    "telemetrica": true,
    "provedor_leituras": "ANA",
    "leituras_integradas": true,
    "grandezas": [
      "CHUVA",
      "NIVEL",
      "VAZAO"
    ],
    "severidade": "ALERTA",
    "severidade_rotulo": "Alerta",
    "alerta": {
      "id": "00000000-0000-0000-0000-000000000001",
      "codigo_estacao": 90000001,
      "severidade": "ALERTA",
      "severidade_rotulo": "Alerta",
      "status": "ATIVO",
      "mensagem": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
      "fatores": [
        {
          "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
          "severidade": "ALERTA",
          "severidade_rotulo": "Alerta"
        }
      ],
      "emitido_em": "2026-01-10T12:00:00Z",
      "encerrado_em": null
    }
  }
]
```

### `GET /estacoes/proximas`

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `lat` | query | sim | `number` | ≥ -90, ≤ 90 |  |  |
| `lon` | query | sim | `number` | ≥ -180, ≤ 180 |  |  |
| `raio_km` | query | não | `number` | > 0, ≤ 1000 | `50` |  |

**Resposta 200:** lista de [`EstacaoProximaOut`](#estacaoproximaout)

Exemplo: `GET /estacoes/proximas?lat=-23.55&lon=-46.63&raio_km=100`. Estações num raio, da mais próxima para a mais distante. Resposta completa em `frontend/src/mocks/estacoes-proximas.json`; trecho:

```json
[
  {
    "codigo": 90000001,
    "nome": "Rio Tietê - São Paulo (exemplo)",
    "tipo": "FLUVIOMETRICA",
    "latitude": -23.52,
    "longitude": -46.63,
    "uf": "SP",
    "municipio": "São Paulo",
    "rio": "Rio Tietê",
    "operando": true,
    "telemetrica": true,
    "provedor_leituras": "ANA",
    "leituras_integradas": true,
    "grandezas": [
      "CHUVA",
      "NIVEL",
      "VAZAO"
    ],
    "severidade": "ALERTA",
    "severidade_rotulo": "Alerta",
    "alerta": {
      "id": "00000000-0000-0000-0000-000000000001",
      "codigo_estacao": 90000001,
      "severidade": "ALERTA",
      "severidade_rotulo": "Alerta",
      "status": "ATIVO",
      "mensagem": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
      "fatores": [
        {
          "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
          "severidade": "ALERTA",
          "severidade_rotulo": "Alerta"
        }
      ],
      "emitido_em": "2026-01-10T12:00:00Z",
      "encerrado_em": null
    },
    "distancia_km": 3.34
  }
]
```

### `GET /estacoes/{codigo}`

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `codigo` | path | sim | `integer` |  |  |  |

**Resposta 200:** [`EstacaoOut`](#estacaoout)

Exemplo: `GET /estacoes/90000001`. Detalhe de uma estação em alerta. Resposta completa em `frontend/src/mocks/estacao.json`; trecho:

```json
{
  "codigo": 90000001,
  "nome": "Rio Tietê - São Paulo (exemplo)",
  "tipo": "FLUVIOMETRICA",
  "latitude": -23.52,
  "longitude": -46.63,
  "uf": "SP",
  "municipio": "São Paulo",
  "rio": "Rio Tietê",
  "operando": true,
  "telemetrica": true,
  "provedor_leituras": "ANA",
  "leituras_integradas": true,
  "grandezas": [
    "CHUVA",
    "NIVEL",
    "VAZAO"
  ],
  "severidade": "ALERTA",
  "severidade_rotulo": "Alerta",
  "alerta": {
    "id": "00000000-0000-0000-0000-000000000001",
    "codigo_estacao": 90000001,
    "severidade": "ALERTA",
    "severidade_rotulo": "Alerta",
    "status": "ATIVO",
    "mensagem": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
    "fatores": [
      {
        "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
        "severidade": "ALERTA",
        "severidade_rotulo": "Alerta"
      }
    ],
    "emitido_em": "2026-01-10T12:00:00Z",
    "encerrado_em": null
  }
}
```

Exemplo: `GET /estacoes/2346728`. Estação do Cemaden: o app ainda não busca as leituras dela (`leituras_integradas: false`). Resposta completa em `frontend/src/mocks/estacao-sem-leituras.json`; trecho:

```json
{
  "codigo": 2346728,
  "nome": "SÃO PAULO_Pinheiros",
  "tipo": "PLUVIOMETRICA",
  "latitude": -23.5631,
  "longitude": -46.7024,
  "uf": "SP",
  "municipio": "São Paulo",
  "rio": null,
  "operando": true,
  "telemetrica": true,
  "provedor_leituras": "CEMADEN",
  "leituras_integradas": false,
  "grandezas": [
    "CHUVA"
  ],
  "severidade": "NORMAL",
  "severidade_rotulo": "Normal",
  "alerta": null
}
```

### `GET /estacoes/{codigo}/medicoes`

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `codigo` | path | sim | `integer` |  |  |  |
| `grandeza` | query | sim | [`Grandeza`](#grandeza) |  |  |  |
| `inicio` | query | não | `string` (date-time) \| `null` |  |  | ISO 8601 com fuso |
| `fim` | query | não | `string` (date-time) \| `null` |  |  | ISO 8601 com fuso |

**Resposta 200:** [`SerieOut`](#serieout)

Exemplo: `GET /estacoes/90000001/medicoes?grandeza=NIVEL`. Série de nível das últimas 24 h (padrão). Resposta completa em `frontend/src/mocks/medicoes-nivel.json`; trecho:

```json
{
  "codigo_estacao": 90000001,
  "grandeza": "NIVEL",
  "grandeza_rotulo": "Nível",
  "unidade": "cm",
  "inicio": "2026-01-09T12:00:00Z",
  "fim": "2026-01-10T12:00:00Z",
  "medicoes": [
    {
      "data_hora_utc": "2026-01-09T12:00:00Z",
      "valor": 344.0,
      "consistencia": "BRUTO",
      "status_fonte": null,
      "origem": "TELEMETRICA",
      "atualizado_na_fonte_em": "2026-01-09T12:00:00Z"
    },
    {
      "data_hora_utc": "2026-01-09T13:00:00Z",
      "valor": 348.0,
      "consistencia": "BRUTO",
      "status_fonte": null,
      "origem": "TELEMETRICA",
      "atualizado_na_fonte_em": "2026-01-09T13:00:00Z"
    }
  ]
}
```

Exemplo: `GET /estacoes/90000004/medicoes?grandeza=CHUVA`. Série de chuva das últimas 24 h. Resposta completa em `frontend/src/mocks/medicoes-chuva.json`; trecho:

```json
{
  "codigo_estacao": 90000004,
  "grandeza": "CHUVA",
  "grandeza_rotulo": "Chuva",
  "unidade": "mm",
  "inicio": "2026-01-09T12:00:00Z",
  "fim": "2026-01-10T12:00:00Z",
  "medicoes": [
    {
      "data_hora_utc": "2026-01-09T12:00:00Z",
      "valor": 0.2,
      "consistencia": "BRUTO",
      "status_fonte": null,
      "origem": "TELEMETRICA",
      "atualizado_na_fonte_em": "2026-01-09T12:00:00Z"
    },
    {
      "data_hora_utc": "2026-01-09T13:00:00Z",
      "valor": 4.0,
      "consistencia": "BRUTO",
      "status_fonte": null,
      "origem": "TELEMETRICA",
      "atualizado_na_fonte_em": "2026-01-09T13:00:00Z"
    }
  ]
}
```

### `GET /estacoes/{codigo}/chuva-mensal`

Chuva acumulada no mês corrente comparada à normal do INMET mais próxima.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `codigo` | path | sim | `integer` |  |  |  |

**Resposta 200:** [`ChuvaMensalOut`](#chuvamensalout)

Exemplo: `GET /estacoes/90000004/chuva-mensal`. Chuva do mês corrente comparada à normal do INMET mais próxima. Resposta completa em `frontend/src/mocks/chuva-mensal.json`; trecho:

```json
{
  "codigo_estacao": 90000004,
  "ano": 2026,
  "mes": 1,
  "acumulado_mm": 125.0,
  "medicoes": 169,
  "normal_mm": 285.1,
  "percentual": 43.8,
  "classificacao": "ABAIXO",
  "classificacao_rotulo": "Abaixo do normal",
  "atualizado": true,
  "referencia": {
    "codigo": 83744,
    "nome": "TERESOPOLIS",
    "uf": "RJ",
    "latitude": -22.41722221,
    "longitude": -42.97222221,
    "distancia_km": 23.7,
    "fonte": "INMET — Normais Climatológicas 1991–2020"
  }
}
```

### `GET /estacoes/{codigo}/limites`

Limites cadastrados para avaliar a estação; lista vazia significa sem regra.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `codigo` | path | sim | `integer` |  |  |  |

**Resposta 200:** lista de [`LimiteEstacaoOut`](#limiteestacaoout)

Exemplo: `GET /estacoes/90000001/limites`. Limites de uma estação fluviométrica (cotas de referência). Resposta completa em `frontend/src/mocks/limites-cota.json`; trecho:

```json
[
  {
    "grandeza": "NIVEL",
    "tipo": "COTA",
    "descricao": "Cotas de referência do nível do rio",
    "unidade": "cm",
    "janela_horas": null,
    "atencao": 300.0,
    "alerta": 400.0,
    "emergencia": 500.0
  }
]
```

Exemplo: `GET /estacoes/90000004/limites`. Limites de uma estação pluviométrica (chuva acumulada e previsão). Resposta completa em `frontend/src/mocks/limites-chuva.json`; trecho:

```json
[
  {
    "grandeza": "CHUVA",
    "tipo": "CHUVA_ACUMULADA",
    "descricao": "Limites de chuva acumulada",
    "unidade": "mm",
    "janela_horas": 24.0,
    "atencao": 30.0,
    "alerta": 50.0,
    "emergencia": 80.0
  }
]
```

### `GET /estacoes/{codigo}/alertas`

Alertas ativos e encerrados da estação, do mais recente para o mais antigo.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `codigo` | path | sim | `integer` |  |  |  |
| `limite` | query | não | `integer` | ≥ 1, ≤ 500 | `50` |  |

**Resposta 200:** lista de [`AlertaOut`](#alertaout)

Exemplo: `GET /estacoes/90000004/alertas`. Histórico de alertas (ativos e encerrados) de uma estação. Resposta completa em `frontend/src/mocks/alertas-estacao.json`; trecho:

```json
[
  {
    "id": "00000000-0000-0000-0000-000000000002",
    "codigo_estacao": 90000004,
    "severidade": "EMERGENCIA",
    "severidade_rotulo": "Emergência",
    "status": "ATIVO",
    "mensagem": "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)",
    "fatores": [
      {
        "descricao": "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)",
        "severidade": "EMERGENCIA",
        "severidade_rotulo": "Emergência"
      }
    ],
    "emitido_em": "2026-01-10T12:00:00Z",
    "encerrado_em": null
  }
]
```

### `GET /alertas`

Alertas ativos, do mais grave para o menos grave.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `uf` | query | não | `string` \| `null` | tamanho ≥ 2, tamanho ≤ 2 |  | Só os alertas das estações desta UF (ex.: SP). |

**Resposta 200:** lista de [`AlertaOut`](#alertaout)

Exemplo: `GET /alertas`. Alertas ativos, do mais grave para o menos grave. Resposta completa em `frontend/src/mocks/alertas.json`; trecho:

```json
[
  {
    "id": "00000000-0000-0000-0000-000000000002",
    "codigo_estacao": 90000004,
    "severidade": "EMERGENCIA",
    "severidade_rotulo": "Emergência",
    "status": "ATIVO",
    "mensagem": "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)",
    "fatores": [
      {
        "descricao": "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)",
        "severidade": "EMERGENCIA",
        "severidade_rotulo": "Emergência"
      }
    ],
    "emitido_em": "2026-01-10T12:00:00Z",
    "encerrado_em": null
  }
]
```

### `GET /municipios/{uf}/{nome}/situacao`

Pior situação entre as estações do município; o nome é comparado sem acentos.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `uf` | path | sim | `string` | tamanho ≥ 2, tamanho ≤ 2 |  |  |
| `nome` | path | sim | `string` | tamanho ≥ 1 |  |  |

**Resposta 200:** [`SituacaoMunicipioOut`](#situacaomunicipioout)

Exemplo: `GET /municipios/RJ/Petr%C3%B3polis/situacao`. Situação de um município: a pior entre as suas estações. Resposta completa em `frontend/src/mocks/municipio-situacao.json`; trecho:

```json
{
  "uf": "RJ",
  "municipio": "Petrópolis",
  "severidade": "EMERGENCIA",
  "severidade_rotulo": "Emergência",
  "estacoes": [
    {
      "codigo": 90000004,
      "nome": "Petrópolis (exemplo)",
      "tipo": "PLUVIOMETRICA",
      "latitude": -22.51,
      "longitude": -43.18,
      "uf": "RJ",
      "municipio": "Petrópolis",
      "rio": null,
      "operando": true,
      "telemetrica": true,
      "provedor_leituras": "ANA",
      "leituras_integradas": true,
      "grandezas": [
        "CHUVA"
      ],
      "severidade": "EMERGENCIA",
      "severidade_rotulo": "Emergência",
      "alerta": {
        "id": "00000000-0000-0000-0000-000000000002",
        "codigo_estacao": 90000004,
        "severidade": "EMERGENCIA",
        "severidade_rotulo": "Emergência",
        "status": "ATIVO",
        "mensagem": "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)",
        "fatores": [
          {
            "descricao": "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)",
            "severidade": "EMERGENCIA",
            "severidade_rotulo": "Emergência"
          }
        ],
        "emitido_em": "2026-01-10T12:00:00Z",
        "encerrado_em": null
      }
    }
  ]
}
```

### `POST /auth/cadastro`

Cria a conta e já abre uma sessão. 409 se o email já tem conta.

**Corpo (JSON):** [`CadastroIn`](#cadastroin)

**Resposta 201:** [`SessaoOut`](#sessaoout)

Exemplo: `POST /auth/cadastro` com o corpo:

```json
{
  "nome": "Ana Souza",
  "email": "ana@exemplo.com",
  "senha": "senha-de-exemplo"
}
```

Cria a conta e já devolve uma sessão. Resposta completa em `frontend/src/mocks/auth-cadastro.json`; trecho:

```json
{
  "token": "token-de-exemplo",
  "tipo": "Bearer",
  "expira_em": "2026-02-09T12:00:00Z",
  "usuario": {
    "id": "00000000-0000-0000-0000-00000000000d",
    "nome": "Ana Souza",
    "email": "ana@exemplo.com",
    "status": "ATIVO",
    "criado_em": "2026-01-10T12:00:00Z"
  }
}
```

### `POST /auth/login`

Abre uma sessão. 401 para email ou senha errados, sem dizer qual; 403 se suspensa.

**Corpo (JSON):** [`LoginIn`](#loginin)

**Resposta 200:** [`SessaoOut`](#sessaoout)

Exemplo: `POST /auth/login` com o corpo:

```json
{
  "email": "ana@exemplo.com",
  "senha": "senha-de-exemplo"
}
```

Abre uma sessão com email e senha. Resposta completa em `frontend/src/mocks/auth-login.json`; trecho:

```json
{
  "token": "token-de-exemplo",
  "tipo": "Bearer",
  "expira_em": "2026-02-09T12:00:00Z",
  "usuario": {
    "id": "00000000-0000-0000-0000-00000000000d",
    "nome": "Ana Souza",
    "email": "ana@exemplo.com",
    "status": "ATIVO",
    "criado_em": "2026-01-10T12:00:00Z"
  }
}
```

### `POST /auth/logout`

Encerra a sessão do token enviado. O token deixa de valer na hora.

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

**Resposta 204:** sem corpo

### `GET /auth/me`

Dono da sessão. 401 sem sessão válida.

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

**Resposta 200:** [`UsuarioOut`](#usuarioout)

Exemplo: `GET /auth/me`. Dono da sessão do token enviado. Resposta completa em `frontend/src/mocks/auth-me.json`; trecho:

```json
{
  "id": "00000000-0000-0000-0000-00000000000d",
  "nome": "Ana Souza",
  "email": "ana@exemplo.com",
  "status": "ATIVO",
  "criado_em": "2026-01-10T12:00:00Z"
}
```

### `GET /me/locais`

Locais da conta, do mais antigo para o mais recente, com a situação de cada um.

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

**Resposta 200:** lista de [`LocalSalvoOut`](#localsalvoout)

Exemplo: `GET /me/locais`. Locais da conta, cada um com a sua situação. Resposta completa em `frontend/src/mocks/locais.json`; trecho:

```json
[
  {
    "id": "00000000-0000-0000-0000-00000000000e",
    "rotulo": "Casa",
    "latitude": -23.55,
    "longitude": -46.63,
    "nome_local": "Sé, São Paulo",
    "raio_km": 10.0,
    "criado_em": "2026-01-10T12:00:00Z",
    "situacao": {
      "severidade": "ALERTA",
      "severidade_rotulo": "Alerta",
      "quantidade_estacoes": 3,
      "estacoes": [
        {
          "codigo": 90000001,
          "nome": "Rio Tietê - São Paulo (exemplo)",
          "tipo": "FLUVIOMETRICA",
          "latitude": -23.52,
          "longitude": -46.63,
          "uf": "SP",
          "municipio": "São Paulo",
          "rio": "Rio Tietê",
          "operando": true,
          "telemetrica": true,
          "provedor_leituras": "ANA",
          "leituras_integradas": true,
          "grandezas": [
            "CHUVA",
            "NIVEL",
            "VAZAO"
          ],
          "severidade": "ALERTA",
          "severidade_rotulo": "Alerta",
          "alerta": {
            "id": "00000000-0000-0000-0000-000000000001",
            "codigo_estacao": 90000001,
            "severidade": "ALERTA",
            "severidade_rotulo": "Alerta",
            "status": "ATIVO",
            "mensagem": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
            "fatores": [
              {
                "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
                "severidade": "ALERTA",
                "severidade_rotulo": "Alerta"
              }
            ],
            "emitido_em": "2026-01-10T12:00:00Z",
            "encerrado_em": null
          },
          "distancia_km": 3.34
        }
      ]
    }
  }
]
```

### `POST /me/locais`

Salva um local. 422 se a conta já tem o máximo de locais (`LOCAIS_POR_USUARIO`).

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

**Corpo (JSON):** [`LocalSalvoIn`](#localsalvoin)

**Resposta 201:** [`LocalSalvoOut`](#localsalvoout)

Exemplo: `POST /me/locais` com o corpo:

```json
{
  "rotulo": "Casa",
  "latitude": -23.55,
  "longitude": -46.63,
  "raio_km": 10,
  "nome_local": "Sé, São Paulo"
}
```

Salva um local e devolve a situação das estações no raio. Resposta completa em `frontend/src/mocks/locais-criar.json`; trecho:

```json
{
  "id": "00000000-0000-0000-0000-00000000000e",
  "rotulo": "Casa",
  "latitude": -23.55,
  "longitude": -46.63,
  "nome_local": "Sé, São Paulo",
  "raio_km": 10.0,
  "criado_em": "2026-01-10T12:00:00Z",
  "situacao": {
    "severidade": "ALERTA",
    "severidade_rotulo": "Alerta",
    "quantidade_estacoes": 3,
    "estacoes": [
      {
        "codigo": 90000001,
        "nome": "Rio Tietê - São Paulo (exemplo)",
        "tipo": "FLUVIOMETRICA",
        "latitude": -23.52,
        "longitude": -46.63,
        "uf": "SP",
        "municipio": "São Paulo",
        "rio": "Rio Tietê",
        "operando": true,
        "telemetrica": true,
        "provedor_leituras": "ANA",
        "leituras_integradas": true,
        "grandezas": [
          "CHUVA",
          "NIVEL",
          "VAZAO"
        ],
        "severidade": "ALERTA",
        "severidade_rotulo": "Alerta",
        "alerta": {
          "id": "00000000-0000-0000-0000-000000000001",
          "codigo_estacao": 90000001,
          "severidade": "ALERTA",
          "severidade_rotulo": "Alerta",
          "status": "ATIVO",
          "mensagem": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
          "fatores": [
            {
              "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
              "severidade": "ALERTA",
              "severidade_rotulo": "Alerta"
            }
          ],
          "emitido_em": "2026-01-10T12:00:00Z",
          "encerrado_em": null
        },
        "distancia_km": 3.34
      }
    ]
  }
}
```

### `GET /me/locais/{local_id}`

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `local_id` | path | sim | `string` (uuid) |  |  | `id` do local salvo. |

**Resposta 200:** [`LocalSalvoOut`](#localsalvoout)

### `PATCH /me/locais/{local_id}`

Renomeia, move ou muda o raio. Só os campos enviados mudam.

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `local_id` | path | sim | `string` (uuid) |  |  | `id` do local salvo. |

**Corpo (JSON):** [`LocalSalvoPatch`](#localsalvopatch)

**Resposta 200:** [`LocalSalvoOut`](#localsalvoout)

Exemplo: `PATCH /me/locais/{local}` com o corpo:

```json
{
  "rotulo": "Casa da família",
  "raio_km": 5
}
```

Renomeia o local e diminui o raio; o resto fica como estava. Resposta completa em `frontend/src/mocks/locais-atualizar.json`; trecho:

```json
{
  "id": "00000000-0000-0000-0000-00000000000e",
  "rotulo": "Casa da família",
  "latitude": -23.55,
  "longitude": -46.63,
  "nome_local": "Sé, São Paulo",
  "raio_km": 5.0,
  "criado_em": "2026-01-10T12:00:00Z",
  "situacao": {
    "severidade": "ALERTA",
    "severidade_rotulo": "Alerta",
    "quantidade_estacoes": 1,
    "estacoes": [
      {
        "codigo": 90000001,
        "nome": "Rio Tietê - São Paulo (exemplo)",
        "tipo": "FLUVIOMETRICA",
        "latitude": -23.52,
        "longitude": -46.63,
        "uf": "SP",
        "municipio": "São Paulo",
        "rio": "Rio Tietê",
        "operando": true,
        "telemetrica": true,
        "provedor_leituras": "ANA",
        "leituras_integradas": true,
        "grandezas": [
          "CHUVA",
          "NIVEL",
          "VAZAO"
        ],
        "severidade": "ALERTA",
        "severidade_rotulo": "Alerta",
        "alerta": {
          "id": "00000000-0000-0000-0000-000000000001",
          "codigo_estacao": 90000001,
          "severidade": "ALERTA",
          "severidade_rotulo": "Alerta",
          "status": "ATIVO",
          "mensagem": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
          "fatores": [
            {
              "descricao": "Rio acima da cota de alerta (440 cm, limite 400 cm)",
              "severidade": "ALERTA",
              "severidade_rotulo": "Alerta"
            }
          ],
          "emitido_em": "2026-01-10T12:00:00Z",
          "encerrado_em": null
        },
        "distancia_km": 3.34
      }
    ]
  }
}
```

### `DELETE /me/locais/{local_id}`

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `local_id` | path | sim | `string` (uuid) |  |  | `id` do local salvo. |

**Resposta 204:** sem corpo

### `GET /me/notificacoes`

Uma preferência por canal. Canais nunca configurados aparecem desligados.

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

**Resposta 200:** lista de [`PreferenciaOut`](#preferenciaout)

Exemplo: `GET /me/notificacoes`. Preferências por canal; uma conta nova começa com os avisos desligados. Resposta completa em `frontend/src/mocks/notificacoes.json`; trecho:

```json
[
  {
    "canal": "EMAIL",
    "ativa": false,
    "severidade_minima": "ALERTA",
    "severidade_minima_rotulo": "Alerta"
  }
]
```

### `PUT /me/notificacoes/{canal}`

Liga ou desliga os avisos do canal e define a severidade mínima (acima de NORMAL).

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

| Parâmetro | Onde | Obrigatório | Tipo | Restrições | Padrão | Descrição |
|---|---|---|---|---|---|---|
| `canal` | path | sim | [`CanalNotificacao`](#canalnotificacao) |  |  |  |

**Corpo (JSON):** [`PreferenciaIn`](#preferenciain)

**Resposta 200:** [`PreferenciaOut`](#preferenciaout)

Exemplo: `PUT /me/notificacoes/EMAIL` com o corpo:

```json
{
  "ativa": true,
  "severidade_minima": "ALERTA"
}
```

Liga os avisos por email a partir de ALERTA. Resposta completa em `frontend/src/mocks/notificacoes-email.json`; trecho:

```json
{
  "canal": "EMAIL",
  "ativa": true,
  "severidade_minima": "ALERTA",
  "severidade_minima_rotulo": "Alerta"
}
```

### `POST /interno/ciclo`

Agenda um ciclo de coleta e avisos e responde na hora, sem esperar o ciclo. `Authorization: Bearer <CICLO_TOKEN>`. 401 com outro token; 404 sem `CICLO_TOKEN`.

**Autenticação:** cabeçalho `Authorization: Bearer <token>`.

**Resposta 202:** [`CicloOut`](#cicloout)

## Erros

Toda resposta de erro tem o formato `{"detail": "<mensagem>"}` (`app/api/erros.py`). Erros de validação trazem também `erros`, a lista detalhada do FastAPI.

| Status | Quando |
|---|---|
| 400 | Erro de regra da aplicação (`ErroAplicacao`). |
| 401 | Sem sessão válida, ou email e senha errados (`NaoAutenticado`); vem com o cabeçalho `WWW-Authenticate: Bearer`. |
| 403 | Conta suspensa (`ContaSuspensa`). |
| 404 | Estação ou município inexistente (`RecursoNaoEncontrado`). |
| 409 | O pedido colide com dados que já existem, como um email já cadastrado (`Conflito`). |
| 422 | Parâmetro inválido ou dado que viola o domínio (`DadoInvalido`). |
| 503 | Fonte externa (ANA) indisponível; vem com o cabeçalho `Retry-After`. |

Exemplo 409: `GET /estacoes/2346728/medicoes?grandeza=CHUVA`. Leituras de uma estação cujo provedor ainda não está integrado. (`frontend/src/mocks/erro-409-leituras.json`):

```json
{
  "detail": "as leituras da estação 2346728 vêm do CEMADEN, que ainda não está integrado"
}
```

Exemplo 404: `GET /estacoes/1`. Recurso inexistente. (`frontend/src/mocks/erro-404.json`):

```json
{
  "detail": "estação 1 não encontrada"
}
```

Exemplo 422: `GET /estacoes/proximas?lat=200&lon=0`. Parâmetro inválido: `detail` legível e `erros` detalhados. (`frontend/src/mocks/erro-422.json`):

```json
{
  "detail": "lat: Input should be less than or equal to 90",
  "erros": [
    {
      "type": "less_than_equal",
      "loc": [
        "query",
        "lat"
      ],
      "msg": "Input should be less than or equal to 90",
      "input": "200",
      "ctx": {
        "le": 90.0
      }
    }
  ]
}
```

Exemplo 401: `GET /auth/me`. Rota que exige conta, chamada sem token; vem com `WWW-Authenticate: Bearer`. (`frontend/src/mocks/erro-401.json`):

```json
{
  "detail": "é preciso entrar na conta"
}
```

Exemplo 409: `POST /auth/cadastro`. Cadastro com um email que já tem conta. (`frontend/src/mocks/erro-409.json`):

```json
{
  "detail": "já existe uma conta com o email ana@exemplo.com"
}
```

## Modelos

<a id="alertaout"></a>

### `AlertaOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `id` | `string` (uuid) | sim |
| `codigo_estacao` | `integer` | sim |
| `severidade` | [`Severidade`](#severidade) | sim |
| `severidade_rotulo` | `string` | sim |
| `status` | [`StatusAlerta`](#statusalerta) | sim |
| `mensagem` | `string` | sim |
| `fatores` | lista de [`FatorAvaliacaoOut`](#fatoravaliacaoout) | sim |
| `emitido_em` | `string` (date-time) | sim |
| `encerrado_em` | `string` (date-time) \| `null` | sim |

<a id="cadastroin"></a>

### `CadastroIn`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `nome` | `string` | sim |
| `email` | `string` | sim |
| `senha` | `string` | sim |

<a id="canalnotificacao"></a>

### `CanalNotificacao`

Valores: `EMAIL`.

<a id="chuvamensalout"></a>

### `ChuvaMensalOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `codigo_estacao` | `integer` | sim |
| `ano` | `integer` | sim |
| `mes` | `integer` | sim |
| `acumulado_mm` | `number` | sim |
| `medicoes` | `integer` | sim |
| `normal_mm` | `number` | sim |
| `percentual` | `number` \| `null` | sim |
| `classificacao` | [`ClassificacaoChuva`](#classificacaochuva) | sim |
| `classificacao_rotulo` | `string` | sim |
| `atualizado` | `boolean` | sim |
| `referencia` | [`NormalReferenciaOut`](#normalreferenciaout) | sim |

<a id="cicloout"></a>

### `CicloOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `ciclo` | `string` | sim |

<a id="classificacaochuva"></a>

### `ClassificacaoChuva`

Valores: `SEM_DADOS`, `ABAIXO`, `NORMAL`, `ACIMA`.

<a id="estacaoout"></a>

### `EstacaoOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `codigo` | `integer` | sim |
| `nome` | `string` | sim |
| `tipo` | [`TipoEstacao`](#tipoestacao) | sim |
| `latitude` | `number` | sim |
| `longitude` | `number` | sim |
| `uf` | `string` | sim |
| `municipio` | `string` | sim |
| `rio` | `string` \| `null` | sim |
| `operando` | `boolean` | sim |
| `telemetrica` | `boolean` | sim |
| `provedor_leituras` | [`ProvedorLeituras`](#provedorleituras) \| `null` | sim |
| `leituras_integradas` | `boolean` | sim |
| `grandezas` | lista de [`Grandeza`](#grandeza) | sim |
| `severidade` | [`Severidade`](#severidade) | sim |
| `severidade_rotulo` | `string` | sim |
| `alerta` | [`AlertaOut`](#alertaout) \| `null` | sim |

<a id="estacaoproximaout"></a>

### `EstacaoProximaOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `codigo` | `integer` | sim |
| `nome` | `string` | sim |
| `tipo` | [`TipoEstacao`](#tipoestacao) | sim |
| `latitude` | `number` | sim |
| `longitude` | `number` | sim |
| `uf` | `string` | sim |
| `municipio` | `string` | sim |
| `rio` | `string` \| `null` | sim |
| `operando` | `boolean` | sim |
| `telemetrica` | `boolean` | sim |
| `provedor_leituras` | [`ProvedorLeituras`](#provedorleituras) \| `null` | sim |
| `leituras_integradas` | `boolean` | sim |
| `grandezas` | lista de [`Grandeza`](#grandeza) | sim |
| `severidade` | [`Severidade`](#severidade) | sim |
| `severidade_rotulo` | `string` | sim |
| `alerta` | [`AlertaOut`](#alertaout) \| `null` | sim |
| `distancia_km` | `number` | sim |

<a id="fatoravaliacaoout"></a>

### `FatorAvaliacaoOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `descricao` | `string` | sim |
| `severidade` | [`Severidade`](#severidade) | sim |
| `severidade_rotulo` | `string` | sim |

<a id="grandeza"></a>

### `Grandeza`

Valores: `CHUVA`, `NIVEL`, `VAZAO`.

<a id="limiteestacaoout"></a>

### `LimiteEstacaoOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `grandeza` | [`Grandeza`](#grandeza) | sim |
| `tipo` | [`TipoRegraAlerta`](#tiporegraalerta) | sim |
| `descricao` | `string` | sim |
| `unidade` | `string` | sim |
| `janela_horas` | `number` \| `null` | sim |
| `atencao` | `number` | sim |
| `alerta` | `number` | sim |
| `emergencia` | `number` \| `null` | sim |

<a id="localsalvoin"></a>

### `LocalSalvoIn`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `rotulo` | `string` | sim |
| `latitude` | `number` | sim |
| `longitude` | `number` | sim |
| `raio_km` | `number` | não |
| `nome_local` | `string` \| `null` | não |

<a id="localsalvoout"></a>

### `LocalSalvoOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `id` | `string` (uuid) | sim |
| `rotulo` | `string` | sim |
| `latitude` | `number` | sim |
| `longitude` | `number` | sim |
| `nome_local` | `string` \| `null` | sim |
| `raio_km` | `number` | sim |
| `criado_em` | `string` (date-time) | sim |
| `situacao` | [`SituacaoLocalOut`](#situacaolocalout) | sim |

<a id="localsalvopatch"></a>

### `LocalSalvoPatch`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `rotulo` | `string` \| `null` | não |
| `latitude` | `number` \| `null` | não |
| `longitude` | `number` \| `null` | não |
| `raio_km` | `number` \| `null` | não |
| `nome_local` | `string` \| `null` | não |

<a id="loginin"></a>

### `LoginIn`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `email` | `string` | sim |
| `senha` | `string` | sim |

<a id="medicaoout"></a>

### `MedicaoOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `data_hora_utc` | `string` (date-time) | sim |
| `valor` | `number` | sim |
| `consistencia` | [`NivelConsistencia`](#nivelconsistencia) | sim |
| `status_fonte` | `string` \| `null` | sim |
| `origem` | [`OrigemDado`](#origemdado) | sim |
| `atualizado_na_fonte_em` | `string` (date-time) \| `null` | sim |

<a id="nivelconsistencia"></a>

### `NivelConsistencia`

Valores: `BRUTO`, `CONSISTIDO`.

<a id="normalreferenciaout"></a>

### `NormalReferenciaOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `codigo` | `integer` | sim |
| `nome` | `string` | sim |
| `uf` | `string` | sim |
| `latitude` | `number` | sim |
| `longitude` | `number` | sim |
| `distancia_km` | `number` | sim |
| `fonte` | `string` | não |

<a id="origemdado"></a>

### `OrigemDado`

Valores: `TELEMETRICA`, `CONVENCIONAL`, `SATELITE`.

<a id="preferenciain"></a>

### `PreferenciaIn`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `ativa` | `boolean` | sim |
| `severidade_minima` | [`Severidade`](#severidade) | não |

<a id="preferenciaout"></a>

### `PreferenciaOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `canal` | [`CanalNotificacao`](#canalnotificacao) | sim |
| `ativa` | `boolean` | sim |
| `severidade_minima` | [`Severidade`](#severidade) | sim |
| `severidade_minima_rotulo` | `string` | sim |

<a id="provedorleituras"></a>

### `ProvedorLeituras`

Valores: `ANA`, `CEMADEN`.

<a id="serieout"></a>

### `SerieOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `codigo_estacao` | `integer` | sim |
| `grandeza` | [`Grandeza`](#grandeza) | sim |
| `grandeza_rotulo` | `string` | sim |
| `unidade` | `string` | sim |
| `inicio` | `string` (date-time) | sim |
| `fim` | `string` (date-time) | sim |
| `medicoes` | lista de [`MedicaoOut`](#medicaoout) | sim |

<a id="sessaoout"></a>

### `SessaoOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `token` | `string` | sim |
| `tipo` | `string` | não |
| `expira_em` | `string` (date-time) | sim |
| `usuario` | [`UsuarioOut`](#usuarioout) | sim |

<a id="severidade"></a>

### `Severidade`

Valores: `NORMAL`, `ATENCAO`, `ALERTA`, `EMERGENCIA`.

<a id="situacaolocalout"></a>

### `SituacaoLocalOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `severidade` | [`Severidade`](#severidade) \| `null` | sim |
| `severidade_rotulo` | `string` \| `null` | sim |
| `quantidade_estacoes` | `integer` | sim |
| `estacoes` | lista de [`EstacaoProximaOut`](#estacaoproximaout) | sim |

<a id="situacaomunicipioout"></a>

### `SituacaoMunicipioOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `uf` | `string` | sim |
| `municipio` | `string` | sim |
| `severidade` | [`Severidade`](#severidade) | sim |
| `severidade_rotulo` | `string` | sim |
| `estacoes` | lista de [`EstacaoOut`](#estacaoout) | sim |

<a id="statusalerta"></a>

### `StatusAlerta`

Valores: `ATIVO`, `ENCERRADO`.

<a id="statususuario"></a>

### `StatusUsuario`

Valores: `ATIVO`, `SUSPENSO`.

<a id="tipoestacao"></a>

### `TipoEstacao`

Valores: `FLUVIOMETRICA`, `PLUVIOMETRICA`.

<a id="tiporegraalerta"></a>

### `TipoRegraAlerta`

Valores: `COTA`, `CHUVA_ACUMULADA`, `CHUVA_PREVISTA`.

<a id="usuarioout"></a>

### `UsuarioOut`

| Campo | Tipo | Obrigatório |
|---|---|---|
| `id` | `string` (uuid) | sim |
| `nome` | `string` | sim |
| `email` | `string` | sim |
| `status` | [`StatusUsuario`](#statususuario) | sim |
| `criado_em` | `string` (date-time) | sim |
