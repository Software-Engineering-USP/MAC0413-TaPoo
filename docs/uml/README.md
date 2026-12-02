# Diagramas UML

Os diagramas desta pasta descrevem o código **como ele está** em `backend/app/` e
`frontend/src/`. Foram escritos em Mermaid a partir das classes implementadas (nomes,
heranças, atributos e métodos públicos conferidos no código), por isso o GitHub os
renderiza direto no navegador. Métodos privados (`_nome`) e detalhes de framework
foram omitidos para manter a leitura possível.

Convenções: `T?` é um valor que pode ser `None`; um método terminado em `*` é abstrato e
em `$` é de classe/estático; `<<ValueObject>>` marca objetos de valor imutáveis
(`@dataclass(frozen=True)`) e `<<Entity>>` entidades com identidade.

| Diagrama | Arquivo | Conteúdo |
|---|---|---|
| Visão de camadas | [arquitetura.md](arquitetura.md) | Frontend, as quatro camadas do backend, as portas e os adaptadores que as implementam, os sistemas externos e o caminho de um pedido pelas camadas |
| Casos de uso | [casos-de-uso.md](casos-de-uso.md) (fonte PlantUML: [casos-de-uso.puml](casos-de-uso.puml)) | Atores (cidadão, operador, agendador e os sistemas externos ANA, Cemaden, Open-Meteo e SMTP), os casos de uso e o arquivo local de normais do INMET |
| Classes — domínio | [classes-dominio.md](classes-dominio.md) | Entidades, objetos de valor, enums (inclusive `ProvedorLeituras`), regras de alerta (Strategy, com `RegraChuvaPeloClima`) e exceções |
| Classes — aplicação | [classes-aplicacao.md](classes-aplicacao.md) | Portas (classes abstratas), composições sobre as portas (`FonteRoteada`, Composite; `RegrasComPadraoDeChuva`, Decorator), casos de uso e erros de aplicação |
| Classes — infraestrutura | [classes-infra.md](classes-infra.md) | Fontes (ANA, Cemaden com `LimiteDeRequisicoes`, simulada, Open-Meteo, INMET), repositórios em memória e SQL, modelos ORM e migrações, notificações e segurança, agendador |
| Classes — API | [classes-api.md](classes-api.md) | Composition root (`Container`, roteamento das leituras e regras genéricas), rotas e esquemas de resposta |

Os documentos [`../diagramas-de-classe-ana.md`](../diagramas-de-classe-ana.md) e
[`../class-diagrams.md`](../class-diagrams.md) são as **propostas** feitas antes da
implementação e ficam como registro histórico; quando divergirem destes, vale o que
está aqui (e, acima de tudo, o código).

## Regerar a partir do código

Para conferir os diagramas depois de mudar classes, o `pyreverse` (do pylint) gera a
versão automática em PlantUML, sem precisar instalar nada no projeto:

```bash
cd backend
uv run --with pylint pyreverse -o puml -p tapoo app
# gera classes_tapoo.puml e packages_tapoo.puml no diretório atual
```

A saída automática inclui todos os métodos privados e todas as dependências, o que a
torna difícil de ler; os diagramas desta pasta são a versão revisada.

Para exportar PNG/SVG do diagrama de casos de uso, use qualquer renderizador PlantUML
(extensão do VS Code/IntelliJ, `plantuml casos-de-uso.puml` ou
<https://www.plantuml.com/plantuml>). Os diagramas Mermaid podem ser exportados pelo
<https://mermaid.live>.
