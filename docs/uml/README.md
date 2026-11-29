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
| Casos de uso | [casos-de-uso.md](casos-de-uso.md) (fonte PlantUML: [casos-de-uso.puml](casos-de-uso.puml)) | Atores (cidadão, operador, sistemas externos) e o que cada um faz no sistema |
| Classes — domínio | [classes-dominio.md](classes-dominio.md) | Entidades, objetos de valor, enums, regras de alerta (Strategy) e exceções |
| Classes — aplicação | [classes-aplicacao.md](classes-aplicacao.md) | Portas (classes abstratas), casos de uso e erros de aplicação |
| Classes — infraestrutura | [classes-infra.md](classes-infra.md) | Fontes (ANA, simulada, Open-Meteo, INMET), repositórios em memória e SQL, agendador |
| Classes — API | [classes-api.md](classes-api.md) | Composition root (`Container`), rotas e esquemas de resposta |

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
