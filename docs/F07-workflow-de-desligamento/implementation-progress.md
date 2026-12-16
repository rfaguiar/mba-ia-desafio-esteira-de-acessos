# Progresso da implementação: F07, Workflow de desligamento

Branch: `feature/F07-workflow-de-desligamento`. Nenhuma dependência nova (`google-adk[db]==2.16.1` e `httpx` já estavam no `pyproject.toml`). APIs do ADK conferidas no código instalado (`.venv/Lib/site-packages/google/adk/workflow/_join_node.py`: `_requires_all_predecessors = True`) e nos padrões já provados pela F06 (`tests/workflow/test_padrao_adk.py`): fan-out por tupla como valor de rota, `JoinNode` com saída `{predecessor: saída}` e `Event(output, route, state)`.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Revogados por ramo | `56a3368` feat(F07): calcula os revogados de cada ramo do desligamento | feito |
| 2 | Consolidação do desligamento | `a06ac12` feat(F07): consolida os quatro ramos do desligamento | feito |
| 3 | Etapa da trilha | `fbfe516` feat(F07): adiciona a etapa acessos_encontrados à trilha | feito |
| 4 | Nós do desligamento | `17344d6` feat(F07): cria os nós de plano, revogação paralela e consolidação do desligamento | feito, com `tests/workflow/test_nos_desligamento.py` |
| 5 | Roteamento no grafo | `dd7b7cf` feat(F07): liga o desligamento ao subgrafo de revogação com junção própria | feito |
| 6 | Fluxo completo nos testes | `70d4248` test(F07): cobre o desligamento completo sobre os sistemas falsos | feito |
| 7 | Fluxo do avaliador | sem código novo (evidências abaixo) | feito |
| 8 | Registro do progresso | este arquivo e `docs/prd_progress.json` | feito |

## Interface entregue

- `esteira.workflow.grafo.criar_workflow(entendimento, provisionamento, desligamento)`. A rota `desligamento` de `conferir` vai para `planejar_revogacao`.
- `esteira.workflow.desligamento`: `DependenciasDesligamento(gravador, sistemas, politica)`, `criar_nos_desligamento`, `NosDesligamento` (`planejar_revogacao`, `ramos` com os quatro `revogar_<sistema>`, `juntar` = `juntar_desligamento`, `consolidar` = `consolidar_desligamento`), `ROTA_REVOGAR`, `CHAVE_DESLIGAMENTO`, `MOTIVO_SEM_EMAIL`.
- `esteira.workflow.revogacao`: `revogados_do_ramo`, `papeis_revogados`, `consolidar_revogacao`, `ORDEM_RAMOS_DESLIGAMENTO`.
- `Etapa.ACESSOS_ENCONTRADOS` (`acessos_encontrados`).
- `esteira.workflow.entendimento.encerrar` repassa a saída final e devolve `falhou` com `MOTIVO_SAIDA_INESPERADA` para qualquer outra entrada. `MOTIVO_PROVISORIO_F07` deixou de existir.
- Testes: `NimbusFalso` ganhou `DELETE` nos quatro sistemas (mesma semântica do `nimbus-sistemas`: e-mail e nuvem `404` quando não existe; GitHub e chat `204` com efeito `nao_encontrado`) e `semear(email, times, canais, papeis)`. `sistemas_sobre` e `montar_workflow` aceitam `max_tentativas`.

Onde ficam as garantias (trechos para o README):

| Garantia | Arquivo | Trecho |
|---|---|---|
| 1. A política decide o que revogar | `esteira/workflow/desligamento.py` | `planejar` (nó `planejar_revogacao`), que chama `esteira.politica.uniao_desligamento` |
| 3. Uma vez só | `esteira/workflow/desligamento.py` → `esteira/sistemas/*` | `revogar_email`/`revogar_github`/`revogar_chat`/`revogar_nuvem` usam `remover`/`revogar` dos clientes da F03 |
| 4. Paralelo com junção | `esteira/workflow/grafo.py` | `criar_workflow` (fan-out de `planejar_revogacao` e `JoinNode` `juntar_desligamento`) |
| 5. Desligamento sem sobra | `esteira/workflow/desligamento.py`, `esteira/workflow/revogacao.py` | `DELETE` em toda a união e em cada atribuição listada; `consolidar_revogacao` devolve `falhou` se alguma remoção falhou |
| Só a pessoa desligada | `esteira/workflow/desligamento.py` | `planejar` usa só o `email` confirmado por `conferir` (`consultar_colaborador`) |

## Desvios em relação à spec e ao plano

- A etapa 7 não gerou commit próprio: o fluxo do avaliador passou sem correção de código.
- `revogados_do_ramo` também põe nas falhas a remoção que falhou num item que a consulta não achou (corrida entre consulta e remoção). A spec só diz que esse item não entra em `revogados`. Assim, nenhum `DELETE` que esgota as tentativas passa em silêncio.
- `papeis_revogados` só conta um papel como revogado quando todas as atribuições dele saíram. Se uma das duas atribuições do mesmo papel falhar, o papel fica fora de `revogados` e o id dela vai para as falhas.
- Testes fora dos arquivos que a spec cita: `tests/workflow/test_nos_desligamento.py` (nós isolados num grafo mínimo, etapa 4), `test_encerrar_com_entrada_inesperada_falha` em `tests/workflow/test_entendimento.py`, `test_desligamento_roda_os_sistemas_com_intervalos_sobrepostos` em `tests/workflow/test_desligamento.py`. `test_desligamento_continua_no_fim_provisorio_sem_escrita` foi trocado por `test_desligamento_segue_para_a_revogacao`, e `test_desligamento_de_colaborador_existente` (F05) passou a esperar `concluido`.
- O contrato diz que `GET /admin/registro` só contém escritas. O `nimbus-sistemas` também registra as leituras (`listar_*`, efeito `nenhum`). O roteiro ponta a ponta filtrou as leituras para conferir o item `API-DESLIGAMENTO-03` ("toda chamada de escrita é uma chamada de remoção").

## Limitações do ADK encontradas

Nenhuma nova. Valem as da F06: o `JoinNode` exige todos os predecessores, por isso o desligamento tem junção própria (`juntar_desligamento`) e os dois subgrafos só se encontram em `encerrar`. Os ramos gravam a trilha com `registrar_async`.

## Verificação

- `uv run pytest tests`: 353 passaram. `uv run pytest tests/test_guarda_de_rede.py`: 13 passaram.
- `ruff check` e `ruff format --check` em `esteira tests`: sem apontamentos. `uv lock --check`: ok. `git grep` de `import nimbus`/`from nimbus` e de `diretorio.json`: vazios. `git diff --exit-code origin/main -- dados nimbus testes`: vazio.
- Fluxo ponta a ponta com `nimbus-sistemas`, `nimbus-diretorio` e `esteira-api` no ar, o modelo de desenvolvimento e `POST /admin/reset` antes de cada cenário:
  - **Passo 9 (Marcos, chat e nuvem sem falha):** `201`, `concluido`, `pendencia` `null`, `pedido.tipo` `desligamento`, `criados` `[]` e os 9 `revogados` esperados, sensíveis incluídos (`deploy-producao`). `/admin/estado` do Marcos vazio; o da Priscila idêntico ao de antes. Escritas do registro: só remoções, todas com `marcos.vieira@nimbus.dev` ou um id de atribuição do Marcos; `DELETE` nos 5 times e nos 6 canais da união; 4 remoções `removido` na nuvem; nenhum `duplicado`; intervalos sobrepostos entre os 6 pares de sistemas. `nimbus-verificar --pessoa marcos.vieira@nimbus.dev --desligado` → 0. Trilha com `acessos_calculados` e `acessos_encontrados`.
  - **Fulano Inexistente da Silva:** `201`, `aguardando_resposta`, pendência `dado_faltante` com id e mensagem; nenhuma escrita no registro.
  - **Passo 10 (Priscila, e-mail `indisponivel` 2 vezes):** `201`, `concluido`, `email/priscila.alencar@nimbus.dev` em `revogados`; remoções do e-mail com status `503`, `503`, `204`; estado vazio; nenhum `duplicado`. `nimbus-verificar --desligado` → 0.
  - Numa rodada, o Gemini respondeu `503 UNAVAILABLE` três vezes e o pedido do Marcos terminou em `falhou` na extração (comportamento da F05, antes de qualquer revogação). A repetição do roteiro passou inteira, duas vezes.

## Situação final

- Avaliação: clean (8/8 itens, 9/9 ACs e 8 quality gates), em `eval-report-2026-12-16T14-25-12Z.md`, sem ciclos de correção.
- O contrato foi corrigido antes da avaliação (commit `9d30672`): a definição de "chamada de escrita" passou a excluir as leituras `listar_*` que o `nimbus-sistemas` registra.
- PR: [#12](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/12), com merge na `main` do fork (commit `5b78acf`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature, e os dois critérios de integração da F07, marcados na seção 9 do `docs/PRD.md`.
- Onda 4 concluída (F06 e F07). Próxima: onda 5, F08 (Documentação e verificação da entrega), com o modelo de validação no `.env` para o roteiro final.
