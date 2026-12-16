# Progresso da implementação: F04, Trilha de auditoria

Branch: `feature/F04-trilha-de-auditoria`. Nenhuma dependência nova. Assinaturas do ADK conferidas em `.venv/Lib/site-packages/google/adk/` (`google-adk` 2.16.1): `BasePlugin.__init__(name)`, `on_event_callback(*, invocation_context, event)`, `after_tool_callback(*, tool, tool_args, tool_context, result)`, `on_run_error_callback(*, invocation_context, error)`, `App.plugins`, `Event.output`, `Event.node_info.path` e `ToolContext = Context`, com `.session`.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Vocabulário e horário com fuso | `8bad783` feat(F04): cria o vocabulário de etapas e grava horário local na trilha | feito |
| 2 | Gravador tolerante a falhas | `5465bec` feat(F04): grava a trilha sem interromper o pedido em caso de falha | feito |
| 3 | Executor usando o gravador | `f036f7a` feat(F04): faz o serviço de pedidos gravar a trilha pelo gravador | feito |
| 4 | Plugin da trilha | `ef29caa` feat(F04): cria o plugin ADK que grava nós, ferramentas e erros na trilha | feito |
| 5 | Plugin no App | `e5b8eeb` feat(F04): registra o plugin da trilha no App do ADK | feito |
| 6 | Atualização do progresso | este arquivo e `docs/prd_progress.json` | feito |

## Interface entregue (para F05, F06 e F07)

- `esteira.auditoria.Etapa` (`StrEnum`): as 12 etapas de negócio do PRD e `no_executado`, `ferramenta_chamada`, `erro_execucao`.
- `esteira.auditoria.GravadorTrilha(caminho_banco)`: `registrar(pedido_id, etapa, detalhe=None)`, que nunca lança e registra falhas no log `esteira.auditoria` (nível `ERROR`, com pedido e etapa), e `listar(pedido_id)`.
- `esteira.auditoria.PluginTrilha(gravador)`, com nome `trilha`, e `esteira.auditoria.plugin.resumir(valor, limite=2000)`.
- `ServicoPedidos(runner, repositorio, gravador)`, que expõe `servico.gravador` para os nós das próximas features.
- `criar_app_adk(workflow=None, plugins=())` e `criar_runner(config, workflow=None, plugins=())`. A API registra `PluginTrilha` no `App`.

## Desvios em relação à spec e ao plano

- O teste do vocabulário ficou em `tests/auditoria/test_etapas.py`, e não em `test_gravador.py`. O teste do horário com fuso também ganhou uma versão em `tests/test_persistencia.py`.
- `resumir` serializa os valores que não são texto em JSON (`ensure_ascii=False`, `default=str`), em vez da `repr` do exemplo da seção 5 da spec. O exemplo passa a ser `"{\"situacao\": \"falhou\", ...}"`.
- O nome do nó vem de `event.node_info.path`, que no ADK 2.16.1 inclui o índice de execução, por exemplo `esteira@1/no_provisorio@1`. O contrato só exige que `detalhe.no` contenha `no_provisorio`.
- Os três callbacks do plugin compartilham o auxiliar `_gravar`, que captura qualquer exceção (inclusive na montagem do detalhe), registra no log e devolve `None`.
- Testes extras: espião confirmando que o executor grava pelo gravador; banco inacessível sem interromper o pedido; nome do nó caindo para `event.author`; saída pequena intacta; exceção dentro do callback sem propagar; plugin registrado em `App.plugins`.
- O fixture `montar_servico` de `tests/test_workflow.py` continua sem plugin, então a trilha desses testes não tem `no_executado`. O caminho com plugin é coberto por `tests/auditoria/test_plugin.py` e `tests/test_api_contrato.py`.

## Verificação

- `uv run pytest tests`: 108 testes passaram. `uv run pytest` (os `testes/` do repositório base) continua passando.
- `uv run ruff check esteira tests` e `uv run ruff format --check esteira tests`: sem apontamentos. `uv lock --check`: ok.
- `git grep` de `import nimbus`/`from nimbus` e de `diretorio.json` em `esteira`: vazio. `git diff --exit-code origin/main -- dados nimbus testes`: vazio.
- Smoke com `uv run esteira-api` real: os dois pedidos do contrato (Carla e Marcos) devolveram trilhas `pedido_recebido` → `no_executado` (`esteira@1/no_provisorio@1`) → `pedido_falhou`, com horário no formato `2026-12-16T07:56:43.111-03:00`, ordem não decrescente, leitura repetida igual, trilhas sem mistura entre pedidos e `404` com `detail` para `/pedidos/inexistente/trilha`. Depois de encerrar o processo da API e subir de novo, a trilha guardada voltou igual.

## Pendências para o avaliador

- Nenhuma. O item E2E-REINICIO-01 pede Ctrl+C; no smoke, o processo foi encerrado com `Stop-Process`, um encerramento mais brusco que o Ctrl+C.

## Situação final

- Avaliação: clean (10/10 itens, 5/5 ACs, também depois da merge da main), em `eval-report-2026-12-16T11-03-32Z.md`.
- PR: [#6](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/6), com merge na `main` do fork (commit `75a8b16`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature marcados na seção 9 do `docs/PRD.md`.
