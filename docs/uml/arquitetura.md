# Visão de camadas - arquitetura do HyBRo

O HyBRo tem duas partes: um frontend React, que roda no navegador, e um backend FastAPI,
que expõe uma API REST em JSON. O backend é organizado em quatro camadas (domínio,
aplicação, infraestrutura e API) no estilo **portas e adaptadores**: a camada de
aplicação declara as interfaces de que precisa (as *portas*, classes abstratas em
`aplicacao/portas.py`) e a infraestrutura fornece as implementações (os *adaptadores*).
A API é o ponto de montagem (*composition root*): `api/dependencias.py` escolhe os
adaptadores conforme as variáveis de ambiente e entrega os casos de uso prontos às rotas.

## Diagrama de camadas

As camadas externas (API e infraestrutura) ficam em cima, a aplicação no meio e o
domínio embaixo. As setas cheias são chamadas e importações; a tracejada indica que os
adaptadores da infraestrutura implementam as portas da aplicação. Todas apontam para
dentro: o domínio não conhece nenhuma outra camada, e a aplicação não conhece a
infraestrutura nem a API. A única exceção é `api/dependencias.py`, o composition root,
que importa a infraestrutura para escolher os adaptadores.

```mermaid
flowchart TB
    U(["Cidadão / operador (navegador)"])

    subgraph FE["Frontend - frontend/src (React + Vite)"]
        direction TB
        ROT["routes/ e components/<br/>telas, mapa Leaflet, gráficos"]
        HK["hooks/<br/>sessão, locais salvos,<br/>notificações"]
        CLI["api/cliente.js<br/>único módulo que chama a API"]
    end

    subgraph EXTERNAS[" "]
        direction LR
        subgraph API["API - backend/app/api (FastAPI)"]
            direction TB
            RT["routers/<br/>estacoes, alertas, municipios,<br/>auth, me, notificacoes, interno"]
            SC["schemas.py<br/>esquemas Pydantic"]
            DEP["dependencias.py<br/>Container (composition root)"]
        end
        subgraph INFRA["Infraestrutura - backend/app/infra (adaptadores)"]
            direction TB
            FON["fontes/<br/>FonteAna, FonteCemaden,<br/>FonteSimulada, FonteOpenMeteo"]
            NOR["normais/ NormaisInmet"]
            PER["persistencia/ (SQL) e memoria/<br/>repositórios"]
            NOT["notificacao/<br/>CanalEmail, CanalDeLog"]
            SEG["seguranca/<br/>HasherArgon2, TokensDeDescadastroHmac"]
            AGE["agendador.py<br/>AgendadorColeta"]
        end
    end

    subgraph APP["Aplicação - backend/app/aplicacao"]
        direction TB
        UC["Casos de uso<br/>ConsultarDados · SincronizarEstacoes<br/>ColetarMedicoes · MonitorarEstacoes<br/>CompararChuvaComNormal · Autenticacao<br/>GerenciarLocaisSalvos · GerenciarPreferencias<br/>AvisarLocaisAfetados (Observer)"]
        COMP["Composições<br/>FonteRoteada (Composite)<br/>RegrasComPadraoDeChuva (Decorator)"]
        PORT[["Portas - portas.py<br/>FonteDadosHidrologicos · FonteDePrevisao<br/>NormaisClimatologicas · *Repositorio<br/>HasherDeSenha · TokensDeDescadastro<br/>CanalDeNotificacao · ObservadorDeAlertas"]]
    end

    subgraph DOM["Domínio - backend/app/dominio"]
        direction TB
        ENT["Entidades<br/>Estacao, Alerta, Usuario,<br/>LocalSalvo, Sessao, Notificacao"]
        VO["Objetos de valor<br/>Medicao, SerieTemporal, Periodo,<br/>Coordenada, Municipio"]
        REG["Regras de alerta (Strategy)<br/>RegraAlerta, RegraChuvaPeloClima"]
    end

    subgraph EXT["Sistemas externos"]
        direction TB
        ANA[("ANA<br/>Hidro Webservice")]
        CEM[("Cemaden<br/>API do PED")]
        OM[("Open-Meteo")]
        INMET[("Normais INMET<br/>(JSON local)")]
        DB[("PostgreSQL / SQLite")]
        SMTP[("Servidor SMTP")]
        OSM[("OpenStreetMap")]
    end

    U --> FE
    FE -- "HTTP / JSON" --> API
    API -- "chama os casos de uso" --> APP
    INFRA -. "implementa as portas" .-> APP
    APP -- "usa" --> DOM
    INFRA -- "acessa" --> EXT

    style EXTERNAS fill:none,stroke:none
```

## O papel de cada camada

| Camada | Pasta | Responsabilidade | Pode importar |
|---|---|---|---|
| Frontend | `frontend/src` | Telas, mapa, gráficos e estado da sessão no navegador; fala com o backend só por HTTP, pelo `api/cliente.js` | - (outro processo) |
| API | `backend/app/api` | Rotas FastAPI, validação e serialização com Pydantic, tradução de erros de aplicação em códigos HTTP, montagem das dependências (`Container`) | aplicação, domínio, infraestrutura (só em `dependencias.py`) |
| Aplicação | `backend/app/aplicacao` | Casos de uso e portas; coordena domínio e adaptadores sem saber quais são | domínio |
| Domínio | `backend/app/dominio` | Entidades, objetos de valor imutáveis e regras de alerta; nenhuma dependência de framework | nada do projeto |
| Infraestrutura | `backend/app/infra` | Adaptadores das portas: fontes de dados externas, banco, email, criptografia e o agendador da coleta periódica | aplicação (portas), domínio |

## Um pedido atravessando as camadas

1. A pessoa abre a página de uma estação; `StationDetailRoute.jsx` chama `api/cliente.js`,
   que faz `GET /estacoes/{codigo}/medicoes`.
2. A rota em `api/routers/estacoes.py` recebe `ConsultarDados` por `Depends` e chama o
   caso de uso.
3. `ConsultarDados` pede a estação e as medições às portas `EstacaoRepositorio` e
   `MedicaoRepositorio`, sem saber se a implementação é SQL ou em memória.
4. O repositório SQL (`infra/persistencia`) lê do banco e devolve objetos do domínio
   (`Estacao`, `Medicao`).
5. A rota converte o resultado em `SerieOut` (Pydantic), que vira o JSON desenhado no
   gráfico.

A coleta segue o caminho inverso: o `AgendadorColeta` (infraestrutura) dispara, a cada
intervalo, o ciclo montado em `api/dependencias.py`. Esse ciclo chama `ColetarMedicoes`
(aplicação), que busca as leituras na `FonteRoteada` (ANA ou Cemaden, conforme o provedor
da estação), grava pelos repositórios e chama `MonitorarEstacoes`. Este avalia as regras
de alerta do domínio e publica cada mudança de alerta aos observadores, entre eles
`AvisarLocaisAfetados`, que envia os avisos pelo `CanalEmail`.

## Por que não é MVC

No MVC clássico o servidor gera a página (View) e o Controller fala direto com o Model.
Aqui a interface inteira está no frontend, o backend devolve só JSON, e entre as rotas e
o domínio há uma camada de aplicação que depende de interfaces, não de implementações.
É essa inversão de dependência (as portas) que permite trocar a ANA pela fonte simulada,
o PostgreSQL pelos repositórios em memória nos testes e o SMTP pelo `CanalDeLog`, sem
mudar nenhum caso de uso.
