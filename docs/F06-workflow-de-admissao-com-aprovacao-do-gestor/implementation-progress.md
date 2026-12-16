# Progresso da implementação: F06, Workflow de admissão com aprovação do gestor

Branch: `feature/F06-workflow-de-admissao-com-aprovacao-do-gestor`. Nenhuma dependência nova (`google-adk[db]==2.16.1` e `httpx` já estavam no `pyproject.toml`). APIs do ADK conferidas no código instalado (`.venv/Lib/site-packages/google/adk/workflow/`): fan-out por tupla, inclusive como valor de rota (`_graph.py`, `RoutingMap`); `JoinNode` com `_requires_all_predecessors = True` e saída `{predecessor: saída}`; `RequestInput(interrupt_id, message, payload)` com `FunctionNode(rerun_on_resume=False)`; `Event(output, route, state)`.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Sistemas falsos com estado | `0005d88` test(F06): cria o NimbusFalso com estado, latência e falhas programáveis | feito |
| 2 | Consolidação pura | `465fa91` feat(F06): consolida os ramos e monta a pendência de aprovação em funções puras | feito |
| 3 | Prova do padrão no ADK | `86c1840` test(F06): prova ramo pausado com RequestInput e JoinNode no ADK 2.16.1 | feito; os três casos passaram, inclusive com Runner novo |
| 4–5 | Nós de cálculo, sistema, aprovação e consolidação | `8b6db4d` feat(F06): cria os nós de cálculo, ramos de sistema, aprovação e consolidação | feito (as duas etapas num commit) |
| 6 | Grafo e roteamento por tipo | `4d20d84` feat(F06): liga a admissão ao provisionamento paralelo com junção | feito, com `tests/workflow/test_provisionamento.py` |
| 7 | Executor na aprovação | `b6e7314` feat(F06): grava os criados parciais na pausa e valida a resposta de aprovação | feito |
| 8 | Composição real | `1618cbc` feat(F06): abre os sistemas e a política no ciclo de vida da API | feito |
| 9 | Fluxo do avaliador | `65a5b61` fix(F06): grava a trilha dos ramos paralelos sem bloquear o loop do asyncio | feito; a correção veio da verificação ponta a ponta |
| 10 | Registro do progresso | este arquivo e `docs/prd_progress.json` | feito |

## Interface entregue (para F07 e o README)

- `esteira.workflow.grafo.criar_workflow(entendimento, provisionamento)`. A rota `desligamento` de `conferir` ainda vai para `encerrar`, que devolve `falhou` com `MOTIVO_PROVISORIO_F07`. A F07 troca o destino dessa rota.
- `esteira.workflow.provisionamento`: `DependenciasProvisionamento(gravador, sistemas, politica)`, `criar_nos_provisionamento`, `NosProvisionamento` (`calcular_acessos`, `ramos` com os quatro `ramo_<sistema>`, `pedir_aprovacao`, `aplicar_decisao`, `juntar`, `consolidar`), `ORDEM_RAMOS`.
- `esteira.workflow.consolidacao`: `id_pendencia_aprovacao`, `montar_aprovacao`, `do_sistema`, `consolidar_resultados`, `criados_parciais`, `SISTEMAS`. O formato de saída de ramo `{sistema, garantidos, falhas}` serve também para os ramos de revogação da F07. Para isso, `consolidar_resultados` precisa ganhar a escolha entre `criados` e `revogados`.
- `GravadorTrilha.registrar_async`: use esse método em todo nó que roda em paralelo (ver Limitações).
- Testes: `tests/conftest.py` traz `NimbusFalso` (os quatro sistemas com estado, `registro`, `escritas()`, `estado(email)`, `latencia` e `programar_falha`), `sistemas_sobre(nimbus)` e `montar_workflow(config, *respostas, llm=, diretorio=, nimbus=)`.

Onde ficam as garantias (trechos para o README):

| Garantia | Arquivo | Trecho |
|---|---|---|
| 1. A política decide | `esteira/workflow/provisionamento.py` | `calcular` (nó `calcular_acessos`), que chama `esteira.politica.calcular_acessos` |
| 2. Nada sensível sem o gestor | `esteira/workflow/provisionamento.py` | `pedir_aprovacao` (`RequestInput`) e `aplicar_decisao` (`if aprovado is True`) |
| 2. Retomada e `409`/`422` | `esteira/workflow/executor.py` | `ServicoPedidos.responder` |
| 3. Uma vez só | `esteira/workflow/provisionamento.py` → `esteira/sistemas/*` | `operacao` (clientes da F03) |
| 4. Paralelo com junção | `esteira/workflow/grafo.py` | `criar_workflow` (fan-out de `calcular_acessos` e `JoinNode` `juntar`) |

## Desvios em relação à spec e ao plano

- As etapas 4 e 5 saíram num commit só. Os nós só são exercitados pelo grafo, e os testes deles chegam na etapa 6.
- A spec dizia que `esteira/persistencia/` e `esteira/auditoria/` não mudariam. A verificação ponta a ponta mostrou que mudar era necessário (ver Limitações). Por isso `GravadorTrilha` ganhou `registrar_async`, e `registrar_etapa` passou a abrir `BEGIN IMMEDIATE` e a tomar o `horario` já com o bloqueio de escrita.
- `NosProvisionamento` expõe os quatro ramos de sistema numa tupla `ramos`, no lugar de quatro campos.
- `calcular_acessos` também trata `NomeInvalido` (pessoa sem sobrenome) como `falhou` sem escrita, como faz com `ForaDaPolitica`.
- `pendencia.gestor.time` recebe o id do time (`plataforma`), como manda a spec. O `gestor` que vem de `conferencia.gestor` só tem `nome` e `email`.
- O contorno "resultados no `state`" ficou só como reserva: cada ramo grava a saída em `state["ramo_<nome>"]` e `consolidar` lê o `state` apenas se faltar um ramo na entrada da junção. A etapa 3 provou que o ADK 2.16.1 reconstrói a junção no replay, então o caminho principal é a entrada do `JoinNode`.
- Testes fora dos arquivos que a spec cita: `tests/test_nimbus_falso.py`, que testa o próprio falso; `tests/workflow/test_padrao_adk.py`, a prova da etapa 3; `test_pendencia_de_aprovacao_sobrevive_a_nova_instancia_da_api` e `test_api_real_abre_e_fecha_os_sistemas`, em `tests/test_reinicio.py` e não em `test_api_contrato.py`; `test_pausa_de_aprovacao_grava_os_criados_parciais`, em `tests/test_workflow.py`. Os testes de `GravadorTrilha.registrar_async` e do horário tomado depois do bloqueio ficam em `tests/auditoria/test_gravador.py`. O caminho `NomeInvalido` de `calcular_acessos` não tem teste próprio: a conferência da F05 já recusa a pessoa sem sobrenome antes desse nó.
- Testes da F01, F04 e F05 que esperavam o fim provisório (`MOTIVO_PROVISORIO_F05`) passaram a esperar a admissão concluída. Isso vale para Carla e Rodrigo em `test_entendimento.py`, `test_workflow.py`, `test_api_contrato.py` e `test_plugin.py`. Com isso, os itens `API-EXTRACAO-01` e `API-PERGUNTA-05` do contrato da F05 ficam superados, como previsto na spec.

## Limitações do ADK encontradas (para o README)

- **`JoinNode` exige todos os predecessores concluídos.** Um ramo que nunca roda trava a junção. Contorno: o ramo de aprovação sempre existe. Sem sensíveis, `pedir_aprovacao` devolve `{"aprovado": None}` sem pausar, e `aplicar_decisao` devolve um resultado vazio.
- **Trilha síncrona no SQLite × `DatabaseSessionService` (aiosqlite) no mesmo arquivo.** Na primeira rodada ponta a ponta, 13 etapas `chamada_sistema` se perderam com `sqlite3.OperationalError: database is locked`, e cada pedido levou cerca de 5 s a mais. A causa: os ramos gravavam a trilha com `sqlite3` síncrono no loop do asyncio, enquanto o serviço de sessões segurava o bloqueio de escrita entre dois `await`. Com o loop bloqueado, a sessão não concluía a transação, e a escrita da trilha esperava até o `busy_timeout` e falhava. Contorno: os nós do provisionamento gravam com `GravadorTrilha.registrar_async` (`asyncio.to_thread`). A trilha passou a ter as 17 `chamada_sistema` do Tiago, uma para cada chamada do `/admin/registro`. Os nós da F05 continuam síncronos porque não rodam em paralelo. A F07 deve usar `registrar_async` nos ramos de revogação.

## Verificação

- `uv run pytest tests`: 326 passaram. `uv run pytest tests/test_guarda_de_rede.py`: 13 passaram. `uv run pytest testes`: 10 passaram.
- `ruff check` e `ruff format --check` em `esteira tests`: sem apontamentos. `uv lock --check`: ok. `git grep` de `import nimbus`/`from nimbus` e de `diretorio.json`: vazios. `git diff --exit-code origin/main -- dados nimbus testes`: vazio.
- Fluxo ponta a ponta com `nimbus-sistemas`, `nimbus-diretorio` e `esteira-api` no ar, `MODELO_AGENTE=gemini-3.5-flash-lite` (modelo de desenvolvimento) e `POST /admin/reset` antes de cada cenário. Resultado depois da correção:
  - **Passo 2 (Carla):** `201`, `concluido`, pedido exato e 8 `criados` na ordem da política. Registro com 14 chamadas e 8 escritas, nenhum `duplicado`, intervalos sobrepostos entre todos os 6 pares de sistemas e todas as escritas com `carla.mendes@nimbus.dev`. `nimbus-verificar` → 0.
  - **Passo 4 (Rodrigo):** `dado-1`, depois "É do time Jurídico" → `dado-2`, depois "É do time de Dados" → `concluido` com 8 `criados` (`github/dados`, `chat/dados`). Nenhum `duplicado`. `nimbus-verificar` → 0.
  - **Passos 5 e 6 (Beatriz, recusa):** `201`, `aguardando_resposta`, pendência `aprovacao` com gestora Sofia Arantes (`sofia.arantes@nimbus.dev`, `plataforma`) e exatamente `github/infraestrutura` e `nuvem/deploy-producao`. 8 `criados`; `/admin/estado` sem `infraestrutura` e sem `deploy-producao`. `{"aprovado": "sim"}` → `422` sem efeito; `pendencia_id` errado → `409`; pedido inexistente → `404`. Recusa → `200`, `concluido`, 8 `criados`, nenhuma escrita sensível. `nimbus-verificar --sem-sensiveis` → 0. Resposta repetida → `409`, com o registro em 14 itens antes e depois.
  - **Aprovação (Beatriz):** `200`, `concluido`, 10 `criados`, 1 atribuição de `deploy-producao`, nenhum `duplicado`. `nimbus-verificar` → 0.
  - **Passo 7 (Tiago, reinício):** pedido aberto com pendência `aprovacao`; o processo da API foi encerrado e subido de novo com `uv run esteira-api`. O `GET` mostrou a mesma pendência (gestora Sofia Arantes). A aprovação deu `200`, `concluido` e 10 `criados`. `nimbus-verificar` → 0, sem `duplicado`. A aprovação repetida deu `409`, com o registro em 17 itens antes e depois e `/admin/estado` igual.
  - **Passo 8 (Renata, falhas):** com o chat `indisponivel` ×3 e a nuvem `grava_e_falha` ×1: `201`, `concluido`, 7 `criados`. O registro tem `503` no chat e `504` na nuvem, cada canal e cada papel com contagem 1 e nenhum `duplicado`. `nimbus-verificar` → 0.
  - **Passo 11 (trilha do Tiago):** a lista está em ordem de `horario`. Tem `pedido_extraido` com os 5 campos, `decisao_gestor` com `aprovado: true`, `chamada_sistema` dos 4 sistemas (todas com `sistema`, `recurso`, `status` e `decisao`) e 10 `acesso_concluido` com `resultado`.
  - Nenhum `database is locked` nem traceback nos logs da API depois da correção.

## Pendências para o avaliador

- O passo 7 foi exercitado encerrando o processo da API (`taskkill`), e não com Ctrl+C. O contrato aceita as duas formas.

## Situação final

- Avaliação: clean (19/19 itens, 16/16 ACs e 8 quality gates), em `eval-report-2026-12-16T13-36-14Z.md`, sem ciclos de correção.
- PR: [#10](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/10), com merge na `main` do fork (commit `a79f9ba`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature marcados na seção 9 do `docs/PRD.md`.
- Próxima feature da onda 4: F07 (Workflow de desligamento), que troca o fim provisório do desligamento (`MOTIVO_PROVISORIO_F07`) pelos ramos de revogação e deve gravar a trilha com `registrar_async`.
