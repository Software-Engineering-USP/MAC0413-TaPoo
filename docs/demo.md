# Roteiro de demonstração

Este roteiro mostra o fluxo principal do TaPoo — **cidade com chuva intensa → situação
crítica → explicação → dados do rio** — com resultado garantido, usando a fonte
simulada (issue #136). Ele não depende das credenciais nem da disponibilidade da ANA.

## Preparação

Na raiz do repositório, com `FONTE=simulada` no `.env` (as demais variáveis podem ficar
como em `.env.example`):

```bash
[ -f .env ] || cp .env.example .env
sed -i 's/^FONTE=.*/FONTE=simulada/' .env   # ou edite o arquivo à mão
docker compose up --build
```

Sem Docker, rode o backend com `FONTE=simulada uv run uvicorn app.main:app` em
`backend/` e o frontend com `npm run dev` em `frontend/` (ver README).

Confira que a fonte certa está ativa:

```bash
curl http://localhost:8000/metadados
# {"origem_dados":"simulado"}
```

Com a fonte simulada, a página de cada estação indica "Dados simulados" e a janela
"Sobre" explica que estações e alertas são fictícios. (O selo `DEMO` no mapa aparece só no
modo `VITE_USAR_MOCKS=true`, em que o frontend nem consulta a API.) Diga isso na apresentação: as estações `9000000x` são **fictícias**, posicionadas
em cidades reais só para o mapa fazer sentido.

## O que a fonte simulada garante

O cenário padrão (`backend/app/infra/fontes/dados/cenario-demo.json`) contém 20 estações
fictícias (`90000001` a `90000020`) cobrindo todas as severidades. As séries são
determinísticas e terminam no instante em que o backend inicia, então os cinco destaques
abaixo se repetem a cada execução:

| Código | Estação | Cenário | Severidade esperada | Motivo exibido |
|---|---|---|---|---|
| 90000004 | Petrópolis (RJ), pluviométrica | 4 mm/h nas últimas 24 h = 96 mm | **EMERGENCIA** | "Chuva acumulada de 96.0 mm em 24 h (limite de emergência: 80.0 mm)" |
| 90000001 | Rio Tietê – São Paulo (SP), fluviométrica | rio sobe 4 cm/h até 440 cm | **ALERTA** | "Rio acima da cota de alerta (440 cm, limite 400 cm)" |
| 90000002 | Campinas (SP) | chuva fraca | NORMAL | — |
| 90000003 | Rio das Velhas – Belo Horizonte (MG) | rio estável perto de 150 cm | NORMAL | — |
| 90000005 | Ouro Preto (MG), convencional | não telemétrica | NORMAL | — |

Petrópolis também tem uma regra de **chuva prevista**, que consulta a previsão real do
Open-Meteo para a coordenada. Esse segundo fator aparece na explicação com o valor do
dia (por exemplo, "Chuva prevista de 58.0 mm em 24 h") e pode variar, mas a
`EMERGENCIA` não depende dele: a chuva acumulada simulada já passa do limite.

## Roteiro (cerca de 5 minutos)

1. **Problema (30 s).** Abra o README na seção de contexto e cite um número (por
   exemplo, 8,3 milhões de pessoas em áreas de risco, IBGE/Cemaden).
2. **Mapa (1 min).** Abra `http://localhost:3000` (ou a instância pública em
   <https://mac0413-tapoo.vercel.app/>). Mostre os marcadores coloridos por severidade,
   as áreas sob alerta (5 km) e a legenda. Aponte o aviso de que o site não substitui a
   Defesa Civil.
3. **Cidade com chuva intensa (1 min).** Busque "Petrópolis" no campo de busca. O
   marcador está em `EMERGENCIA`. No painel de alertas ativos, ele aparece primeiro
   (alertas são ordenados do mais grave para o menos grave).
4. **Explicação (1 min).** Abra a estação (`/estacoes/90000004`). Mostre a mensagem do
   alerta com os fatores (chuva acumulada e prevista), o gráfico de chuva e as linhas de
   limite (30 / 50 / 80 mm em 24 h).
5. **Dados do rio (1 min).** Busque "Tietê" e abra `/estacoes/90000001`. Mostre o gráfico
   de nível subindo até 440 cm, cruzando as cotas de atenção (300 cm) e alerta (400 cm),
   e o card de chuva do mês comparada à normal do INMET de São Paulo (Mirante de
   Santana).
6. **Emergência (30 s).** Abra o painel de informações e mostre os telefones 190, 192,
   193, 199 e 112 com links `tel:` e as orientações de saúde.
7. **Por baixo (opcional).** Abra `http://localhost:8000/docs` e chame
   `GET /municipios/RJ/petropolis/situacao`: a resposta é `EMERGENCIA`, mesmo com o nome
   sem acento.

## Conferência rápida pela API

```bash
curl -s http://localhost:8000/alertas | head -c 600; echo
curl -s http://localhost:8000/municipios/RJ/petropolis/situacao | head -c 200; echo
curl -s http://localhost:8000/estacoes/90000004/limites; echo
```

## Se algo der errado

| Sintoma | Causa provável | Solução |
|---|---|---|
| `/metadados` responde `real` | `FONTE` vazio com credenciais ANA no `.env`, ou `FONTE=ana` | Defina `FONTE=simulada` e reinicie o backend |
| Estações fictícias somem ao trocar para a ANA | Comportamento esperado: com fonte real, as `9000000x` são apagadas do banco | Volte para `FONTE=simulada` |
| Alertas antigos de outra execução aparecem | Postgres do compose guarda o histórico | `docker compose down -v` apaga o volume |
| Frontend mostra erro de rede | Backend ainda iniciando ou `VITE_API_URL` errado | Espere o healthcheck (`/health`) e confira `VITE_API_URL` |
