# Progresso da implementação: F05, Agente extrator e conferência no diretório

Branch: `feature/F05-agente-extrator-e-conferencia-no-diretorio`. Nenhuma dependência nova (`mcp` 1.30 e `google-adk[db]==2.16.1` já estavam no `pyproject.toml`). APIs do ADK conferidas no código instalado (`.venv/Lib/site-packages/google/adk/`, 2.16.1): `Context.run_node(node, node_input, *, run_id=...)`, `FunctionNode(func, name, rerun_on_resume)`, `RequestInput(interrupt_id, message, payload)`, `LlmAgent(mode="single_turn", include_contents="none", output_schema=..., generate_content_config=...)`, `instruction` como função de `ReadonlyContext`, e `workflow/_llm_agent_wrapper.py` (texto vazio → saída `None`; JSON inválido → exceção de `validate_schema`). Do `mcp`: `streamable_http_client(url)` e `ClientSession(read, write, read_timeout_seconds=...)`.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Guarda de rede nos testes | `91333cb` test(F05): bloqueia acesso à rede real na suíte de testes | feito |
| 2 | Normalização | `188ee8d` feat(F05): normaliza time, cargo, nível, tipo e pessoa para os ids do diretório | feito |
| 3 | Cliente MCP | `e9cc037` feat(F05): cria o cliente MCP do diretório com falha tratada como indisponível | feito; conferido à mão contra o `nimbus-diretorio` (4 ferramentas, log cresceu) |
| 4 | Conferência | `276e14a` feat(F05): confere o pedido no diretório e monta uma única pergunta ao RH | feito |
| 5 | Agente e credenciais | `4d01a74` feat(F05): cria o agente extrator sem ferramentas e as credenciais do Gemini | feito |
| 6 | Extração com repetição | `1cccb44` feat(F05): extrai o pedido com até 3 tentativas e grava pedido_extraido | feito |
| 7 | Grafo de entendimento | `781ef8d` feat(F05): monta o grafo de entendimento e guarda o pedido parcial na pausa | feito (inclui a composição do `app.py` e o ajuste dos testes da F01/F04) |
| 8 | Retomada pela API | `b809aa4` feat(F05): retoma a pendência pela resposta do RH com 409 e 422 sem efeito | feito |
| 9 | Composição e verificação manual | `bc6f5f8` fix(F05): cita o erro real do modelo no motivo da falha de extração | feito, com o modelo substituto (ver abaixo) |
| 10 | Medição de modelos | `d09674e` feat(F05): mede latência e acerto dos modelos candidatos do extrator | script feito; os 2 modelos do plano estão indisponíveis (404) |
| 11 | Atualização do progresso | este arquivo e `docs/prd_progress.json` | feito |

## Interface entregue (para F06 e F07)

- Saída do nó `conferir` na rota `completo` (`ROTA_COMPLETO`): `{"pedido": {5 campos com ids}, "gestor": {"nome", "email"} | None, "email": str | None}`. Na admissão vem o gestor do time; no desligamento, o e-mail do colaborador.
- `esteira.workflow.grafo.criar_workflow(dependencias)`: a F06/F07 troca o destino da rota `completo` (hoje `encerrar`, que termina em `falhou` com `MOTIVO_PROVISORIO_F05`) pelo subgrafo de provisionamento.
- `esteira.workflow.entendimento`: `DependenciasEntendimento(gravador, abrir_diretorio, extrator)`, `criar_nos`, `MAX_TENTATIVAS`, `MOTIVO_DIRETORIO`, `id_pendencia`.
- `esteira.diretorio`: `abrir_diretorio(url, ao_consultar)` (gerenciador de contexto `async`), `ClienteDiretorio`, `Diretorio`, `DiretorioIndisponivel`, `conferir_pedido`, `Conferencia`, `Falta`.
- `ServicoPedidos.responder(pedido_id, pendencia_id, resposta)`: retoma com `FunctionResponse` de `adk_request_input`. Para pendência que não é `dado_faltante` (aprovação, F06) a resposta é repassada sem conferência.
- `esteira.app.criar_workflow_real(config, gravador)`; `criar_api(config, workflow=None)` usa o grafo real quando não recebe um.
- Testes: `tests/conftest.py` traz `LlmFalso`, `DiretorioFalso`/`SessaoMcpFalsa` (dados escritos no teste), `montar_workflow(config, *respostas)` e a guarda de rede `autouse`.

## Desvios em relação à spec e ao plano

- **Modelos indisponíveis.** `gemini-2.5-flash-lite` (o `MODELO_AGENTE` do `.env`) e `gemini-2.5-flash` respondem `404 NOT_FOUND ... no longer available to new users` para esta chave. A medição da etapa 10 rodou uma vez com os dois modelos do plano e registrou o 404 em `medicao-modelos.md`. A verificação manual da etapa 9 usou `MODELO_AGENTE=gemini-3.5-flash-lite` no ambiente do processo, sem alterar o `.env`. A medição de um par substituto não foi feita (trocar os modelos da entrevista é decisão do usuário).
- Etapas 7 e 9: a composição do `app.py` e o ajuste dos testes da F01/F04 entraram no commit da etapa 7, porque sem eles a suíte não ficava verde com o `no_provisorio` removido. O commit da etapa 9 é a correção encontrada na verificação manual (o motivo da falha citava `DynamicNodeFailError` em vez do erro real do modelo).
- `criar_app_adk(workflow, plugins)` e `criar_runner(config, workflow, plugins)` passaram a exigir o workflow (antes tinham o nó provisório como padrão).
- `conferir_pedido` ganhou o parâmetro opcional `catalogo`, para montar a mensagem com os times sem uma nova chamada `listar_times`. `montar_mensagem` ganhou `cargos_disponiveis` e `niveis_disponiveis` (nomeados), para citar as opções válidas de cargo e nível.
- `preparar_extracao` lê o catálogo do diretório só na primeira rodada e o reaproveita do estado da sessão nas seguintes.
- A mensagem ao RH usa "de Rodrigo Salles" (sem artigo de gênero) em vez de "do Rodrigo Salles" do exemplo da spec.
- No desligamento, `pedido.time`, `cargo` e `nivel` ficam `null`; `pessoa` recebe o nome do diretório.
- Valor citado inexistente numa rodada nova vira falta mesmo se a rodada anterior tinha um valor válido para o campo (só `null` mantém o valor anterior, como diz a spec).
- O id da pendência é `"{pedido_id}-dado-{rodada}"`, e a resposta montada usa `types.FunctionResponse` diretamente (a função `create_request_input_response` do ADK fica num módulo privado).
- A guarda de rede também cobre `sock_connect` dos laços `asyncio` (seletor e proactor), porque o proactor do Windows conecta sem passar por `socket.connect`.

## Limitações do ADK encontradas (para o README)

- Quando o agente filho chamado por `ctx.run_node` falha (JSON fora do `output_schema` ou erro da API), o nó chamador recebe `DynamicNodeFailError`, com o erro original em `.error`. O nó `extrair` captura essa exceção e trata como tentativa; o ADK também emite um evento com `error_code` para a tentativa falha.
- Com `output_schema`, texto vazio do modelo vira saída `None`, sem exceção. O `extrair` conta isso como tentativa.

## Verificação

- `uv run pytest tests`: 287 testes passaram. `uv run pytest tests/test_guarda_de_rede.py`: 13 passaram. `uv run pytest` (os `testes/` do repositório base): 10 passaram.
- `ruff check` e `ruff format --check` em `esteira tests` (e `scripts`): sem apontamentos. `uv lock --check`: ok.
- `git grep` de `import nimbus`/`from nimbus` em `esteira tests scripts` e de `diretorio.json` em `esteira scripts`: vazios. `git diff --exit-code origin/main -- dados nimbus testes`: vazio.
- Smoke com `uv run nimbus-sistemas`, o `nimbus-diretorio` já no ar e `uv run esteira-api` (com `MODELO_AGENTE=gemini-3.5-flash-lite`), após `POST /admin/reset`:
  - Carla: `201`, `falhou`, pedido exato do contrato; 4 linhas novas no `var/diretorio-consultas.log` e 4 `consulta_diretorio` na trilha, com `consultar_time`; nenhuma escrita no registro.
  - Beatriz: pedido com `plataforma` e `senior`. Marcos: `desligamento`, sem pendência, estado inalterado. Fulano: `aguardando_resposta` com `dado_faltante` sobre a pessoa.
  - Rodrigo: `201` com `time=null`, `cargo=analista-de-produto`, `nivel=pleno` e estado vazio; `{"aprovado": true}` → `422`; "É do time Jurídico" → `200` com nova pendência `-dado-2`; `D1` de novo → `409` e `GET` mostra `D2`; "É do time de Dados" → `200`, pendência `null`, `time=dados`; trilha com `pergunta_rh`/`resposta_rh` em ordem; nenhuma escrita no registro. `POST /pedidos/inexistente/respostas` → `404`.
  - Diretório fora do ar: simulado com `NIMBUS_DIRETORIO_URL` numa porta fechada (o `nimbus-diretorio` do orquestrador não foi parado): `201`, `falhou`, último item `pedido_falhou` com `diretório indisponível`, sem `pedido_extraido`.

## Pendências para o avaliador

- O `.env` precisa de um `MODELO_AGENTE` disponível para a chave (sugestão: `gemini-3.5-flash-lite`). Com `gemini-2.5-flash-lite`, todo pedido termina em `falhou` com o 404 no motivo, e os itens de extração do contrato não passam.
- `E2E-DIRETORIO-02` pede parar o `nimbus-diretorio`; nesta implementação o caso foi exercitado com uma porta fechada.

## Situação final

- As pendências acima foram resolvidas antes da avaliação:
  - a série 2.5 do Gemini foi descontinuada para chaves novas, e o `.env` passou a usar `MODELO_AGENTE=gemini-3.5-flash-lite` para desenvolvimento, com `gemini-3.8-flash` indicado para a validação final. A medição dos dois está em `medicao-modelos.md`: 4/4 acertos nos dois, com latência média de 4,9 s e de 132 s;
  - o `E2E-DIRETORIO-02` foi exercitado na avaliação parando o `nimbus-diretorio` de verdade.
- Avaliação: clean (15/15 itens, 9/9 ACs e 8 quality gates), em `eval-report-2026-12-16T12-38-04Z.md`, sem ciclos de correção.
- PR: [#8](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/8), com merge na `main` do fork (commit `6b3ff19`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature marcados na seção 9 do `docs/PRD.md`.
