# Spec: Agente extrator e conferência no diretório

**Complexidade:** medium

## 1. Visão técnica (Technical Overview)

**O quê.** Trocar o nó provisório da F01 por um grafo que transforma o texto livre do RH em um pedido estruturado e conferido no diretório:

- `esteira/agente/`: um `LlmAgent` de turno único, **sem ferramentas**, com `output_schema` `PedidoExtraido {tipo, pessoa, time, cargo, nivel}` (todos opcionais, `null` quando o texto não informa). A instrução traz o catálogo de times, cargos e níveis do diretório (lido pelo MCP antes da extração) e pede os ids. Quando o texto cita algo fora do catálogo, o agente devolve o valor citado. O agente só extrai e nunca escolhe acesso;
- `esteira/diretorio/`: um cliente MCP próprio (`mcp.ClientSession` sobre streamable HTTP em `NIMBUS_DIRETORIO_URL`) para `listar_times`, `consultar_time`, `listar_cargos` e `consultar_colaborador`. Cada chamada é gravada na trilha como `consulta_diretorio`. Inclui ainda a normalização determinística (acentos, "time de", flexão feminina, `sênior`→`senior`) e a conferência, que decide o que é válido, o que falta e a mensagem ao RH;
- `esteira/workflow/`: o grafo `preparar_extracao → extrair → conferir → (perguntar_rh → preparar_extracao | encerrar)`. A pergunta ao RH é um `RequestInput` com `interrupt_id` novo a cada rodada, e a pendência `dado_faltante` vem com o pedido parcial;
- `ServicoPedidos.responder`: retoma a sessão ADK com um `FunctionResponse` de `adk_request_input`, grava `resposta_rh` e devolve o mesmo objeto do contrato;
- `scripts/medir_modelos.py`: mede a latência e o acerto de `gemini-2.5-flash-lite` e `gemini-2.5-flash` nos 4 pedidos de admissão do avaliador e grava o resultado em `docs/F05-agente-extrator-e-conferencia-no-diretorio/medicao-modelos.md`.

**Por quê.** É o requisito 1 do `DESAFIO.md` e a base dos passos 2, 3, 4, 11 e 12 do avaliador. O modelo lê o pedido, e o código confere tudo no diretório pelo MCP: nada inexistente passa adiante e nada é criado enquanto houver dúvida. A F06 e a F07 recebem um pedido já validado: ids do diretório, o gestor do time na admissão e o e-mail da pessoa no desligamento.

**Escopo.**

**Incluído:**
- Extração por `LlmAgent` com `output_schema`, modelo vindo de `MODELO_AGENTE` (`Config.modelo_agente`).
- Conferência por código via MCP: time (`consultar_time`), cargo e nível (`listar_cargos`) e pessoa no desligamento (`consultar_colaborador`). O catálogo para a instrução vem de `listar_times` e `listar_cargos`.
- Normalização de nomes do diretório para ids ("Risco", "time de Risco", "engenheira de software plena" → `risco`, `engenheiro-de-software`, `pleno`). O que não casa é tratado como inexistente.
- Pendência `dado_faltante` única, citando todos os dados em falta ou inexistentes. A resposta do RH é reinterpretada pelo agente junto com o texto original e conferida de novo. Se ainda for inválida, uma nova pendência com novo `id` substitui a anterior.
- Até 3 tentativas de extração quando o modelo devolve vazio, JSON inválido ou erro. Depois disso, o pedido termina em `falhou`.
- Diretório fora do ar: o pedido termina em `falhou`, com `diretório indisponível` na trilha.
- Retomada de pendência por `POST /pedidos/{id}/respostas`: `409` para id que não é a pendência aberta e `422` para resposta de `dado_faltante` sem `texto` não vazio.
- Trilha: `pedido_extraido` (a cada extração), `consulta_diretorio` (a cada chamada MCP), `pergunta_rh` e `resposta_rh`.
- Nó terminal provisório: com o pedido validado, o pedido termina em `falhou` com o motivo `provisionamento ainda não implementado (F06/F07)` e com `pedido` preenchido. Nada é criado nos sistemas.
- Medição de 2 modelos candidatos (script e relatório).
- Guarda de rede nos testes: nenhum teste em `tests/` alcança o Gemini, o MCP ou os sistemas.

**Entrada (Consumes):**
- F01: `RepositorioPedidos`, `App` retomável, `Runner`, `DatabaseSessionService`, `Config` (`google_api_key`, `modelo_agente`, `nimbus_diretorio_url`) e o mapeamento `adk_request_input` → pendência do `ServicoPedidos`.
- F04: `GravadorTrilha.registrar` e `Etapa` (`PEDIDO_EXTRAIDO`, `CONSULTA_DIRETORIO`, `PERGUNTA_RH`, `RESPOSTA_RH`).

**Saída (Provides), usada por F06 e F07:** a saída do nó `conferir` na rota `completo`:

```json
{
  "pedido": {"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software", "nivel": "pleno"},
  "gestor": {"nome": "Otávio Lins", "email": "otavio.lins@nimbus.dev"},
  "email": null
}
```

No desligamento, `gestor` é `null` e `email` é o e-mail do colaborador obtido por `consultar_colaborador`. A F06 e a F07 substituem o nó `encerrar` provisório pelos seus subgrafos, sem mudar o que vem antes.

**Excluído:**
- Calcular acessos, provisionar, revogar e pedir aprovação (F06 e F07).
- Validar a resposta de pendência `aprovacao` (F06). Nesta feature, ela é repassada sem conferência.
- Recusar admissão de quem já está ativo e desligamento de quem já foi desligado (fora de escopo no `DESAFIO.md`).
- Deixar o modelo consultar o diretório por ferramenta.

## 2. Impacto na arquitetura (Architecture Impact)

**Componentes afetados:**
- `esteira/agente/__init__.py`, `esteira/agente/extrator.py` (novos)
- `esteira/diretorio/__init__.py`, `cliente.py`, `normalizacao.py`, `conferencia.py` (novos)
- `esteira/workflow/entendimento.py` (novo: os nós do grafo)
- `esteira/workflow/grafo.py` (alterado: `criar_workflow` monta o grafo real a partir das dependências)
- `esteira/workflow/executor.py` (alterado: `responder`, pedido parcial na pausa, `RespostaInvalida`)
- `esteira/api/erros.py` (alterado: `422`)
- `esteira/config.py` (alterado: `aplicar_credenciais_gemini`)
- `esteira/app.py` (alterado: composição do workflow real)
- `scripts/medir_modelos.py` (novo)
- `tests/conftest.py` (alterado: guarda de rede e fixtures `diretorio_falso` e `llm_falso`), `tests/diretorio/`, `tests/agente/`, `tests/workflow/` (novos) e os testes da F01/F04 que dependiam do nó provisório (ajustados)

```mermaid
graph TD
    API["POST /pedidos · POST /pedidos/{id}/respostas"] --> SVC["ServicoPedidos (executor.py)"]
    SVC -->|"run_async (texto | FunctionResponse adk_request_input)"| RUN["Runner + App retomável"]
    RUN --> PREP["preparar_extracao"]
    PREP -->|"listar_times, listar_cargos"| CLI["ClienteDiretorio (MCP)"]
    PREP --> EXT["extrair (até 3 tentativas)"]
    EXT -->|"ctx.run_node"| AG["LlmAgent extrator (output_schema)"]
    EXT --> CONF["conferir"]
    CONF -->|"consultar_time, listar_cargos, consultar_colaborador"| CLI
    CONF -->|"rota perguntar"| PERG["perguntar_rh (RequestInput)"]
    PERG -->|"resposta do RH"| PREP
    CONF -->|"rota encerrar"| FIM["encerrar (provisório: F06/F07 substituem)"]
    CLI -->|"streamable HTTP"| MCP["nimbus-diretorio :8765/mcp"]
    CLI -->|"consulta_diretorio"| GRV["GravadorTrilha"]
    EXT -->|"pedido_extraido"| GRV
    PERG -->|"pergunta_rh"| GRV
    SVC -->|"resposta_rh"| GRV
```

## 3. Decisões técnicas (Technical Decisions)

| Decisão | Abordagem escolhida | Alternativa considerada | Trade-off |
|---|---|---|---|
| Acesso ao diretório | Cliente `mcp` em código (`ClientSession` + `streamablehttp_client`, `mcp` 1.30), lendo `structuredContent` | `McpToolset` como ferramenta do agente | O modelo não decide o que conferir e não sofre a resposta vazia após tool call. Menos chamadas ao modelo |
| Normalização | Catálogo (ids e nomes) injetado na instrução. O agente devolve o id ou o valor citado, e o código confere com casamento normalizado | Só código normaliza o texto literal | Robusto a variações de redação. O código continua sendo quem decide o que existe |
| Casamento por código | `normalizar` = NFKD + `casefold` + sem diacríticos + hífens e espaços colapsados. Time: remove prefixos `time de/do/da`, `equipe`, depois `consultar_time`. Cargo: id ou nome normalizado, com a flexão `engenheira`→`engenheiro`. Nível: tabela `junior/jr`, `pleno/plena/pl`, `senior/sr` | Similaridade aproximada (fuzzy) | Determinístico e testável. O que não casa vira `dado_faltante`, sem chute |
| Extração com repetição | Nó de função `extrair` (`rerun_on_resume=True`) chama `ctx.run_node(extrator, node_input=prompt, run_id=f"extracao-{rodada}-{tentativa}")` até 3 vezes. Saída `None` (texto vazio) ou exceção (JSON inválido, erro da API) contam como tentativa | Agente direto no grafo | O `output_schema` do ADK 2.16.1 lança exceção em JSON inválido e devolve `None` em texto vazio (`workflow/_llm_agent_wrapper.py`). Só um nó de função consegue repetir sem derrubar o workflow |
| Modo do agente | `LlmAgent(mode="single_turn", include_contents="none", tools=[], output_schema=PedidoExtraido, temperature=0)` | `task` com histórico | Cada rodada vê só o prompt montado pelo código (texto original + perguntas e respostas) |
| Entrada da re-extração | Prompt = texto original + lista de pares pergunta e resposta do RH | Só a resposta | O agente reinterpreta com contexto completo, como pede o PRD |
| Fusão entre rodadas | Campo já validado numa rodada anterior é mantido quando a nova extração o devolve `null`. Se vier outro valor válido, o novo vale | Usar só a última extração | Protege contra regressão do modelo entre rodadas |
| Pergunta ao RH | Nó `perguntar_rh` (`FunctionNode`, `rerun_on_resume=False`) devolve `RequestInput(interrupt_id=f"{pedido_id}-dado-{rodada}", message=..., payload={"tipo": "dado_faltante", "campos": [...], "pedido": {...}})`. A resposta vira a saída do nó e volta a `preparar_extracao` | `rerun_on_resume=True` | Padrão do `human-in-the-loop.md`. O id é único por rodada, como recomenda o `best-practices.md` |
| Id da pendência | O `interrupt_id` vira o `id` da chamada `adk_request_input` (`workflow/utils/_workflow_hitl_utils.py`), já mapeado pela F01 | uuid | Determinístico e único por pedido e rodada |
| Pedido parcial na pausa | O executor separa `payload["pedido"]` e o grava em `pedidos.pedido`. O restante do payload (`tipo`, `campos`) vai para a pendência | Guardar no estado da sessão | A resposta `201` já mostra `cargo` e `nivel` extraídos, como pede o passo 3 do avaliador |
| Retomada | `runner.run_async(new_message=Content(role="user", parts=[create_request_input_response(pendencia_id, {"texto": ...})]))` | Reabrir o pedido | API oficial do ADK. A F06 reusa o mesmo caminho para a aprovação |
| Um só terminal | Nó `encerrar` recebe `{"situacao", "motivo", "pedido"}`, tanto no caso válido (provisório) quanto nas falhas | Terminais separados | Evita `WorkflowConfigurationError` (`advanced-patterns.md`) e simplifica a troca pela F06/F07 |
| Fim provisório | Pedido válido termina em `falhou`, motivo `provisionamento ainda não implementado (F06/F07)`, com `pedido` preenchido | `concluido` sem acessos | Escolha da entrevista: honesto, porque nada foi criado |
| Resposta inválida | `dado_faltante` exige `resposta.texto` como string não vazia; senão `RespostaInvalida` → `422`, sem retomar e sem gravar trilha | Reperguntar | Escolha da entrevista: sem gastar o modelo e sem invalidar a pendência |
| Credenciais do Gemini | `config.aplicar_credenciais_gemini(config)` define `GOOGLE_API_KEY` e `GOOGLE_GENAI_USE_VERTEXAI=FALSE` no `os.environ` do processo, se ainda não estiverem definidos. É chamada em `criar_api` | Passar a chave a um `Gemini` customizado | O SDK `google-genai` lê o ambiente. `config.py` segue sendo o único módulo que mexe com variáveis de ambiente |
| Injeção de dependências | `criar_workflow(dependencias)` recebe `DependenciasEntendimento(gravador, abrir_diretorio, extrator)`. Os nós são fechamentos (closures) sobre elas | Globais | Os testes injetam `DiretorioFalso` e um `LlmAgent` com `FakeLlm` |
| Sessão MCP | Uma sessão MCP por nó que consulta (`async with abrir_diretorio() as diretorio`) | Sessão por chamada | Poucas conexões por rodada, e nenhuma sessão fica aberta durante a pausa |
| Guarda de rede | Fixture `autouse` em `tests/conftest.py` que troca `socket.socket.connect` por uma versão que recusa hosts fora do loopback e as portas 8000, 8100 e 8765 | Sem guarda | Gate "testes sem rede" (entrevista). Permite o `socketpair` do loop asyncio no Windows, que conecta em `127.0.0.1` numa porta efêmera |
| Medição de modelos | `scripts/medir_modelos.py` roda só `preparar_extracao`, `extrair` e `conferir` (sem sistemas), 1 rodada por pedido e modelo, e grava uma tabela Markdown | Medir pela API | Gasta só a cota de extração (~8 chamadas). Escolha da entrevista: `gemini-2.5-flash-lite` (desenvolvimento) e `gemini-2.5-flash` (candidato à validação) |

**Premissas (assumptions):**
- Decididas na entrevista: os 7 gates da F04 mais o gate de testes sem rede; o fim provisório em `falhou` com pedido preenchido; cliente `mcp` em código; catálogo no prompt com conferência por código; medição de `gemini-2.5-flash-lite` e `gemini-2.5-flash`; `422` para resposta de formato inválido.
- Do PRD: uma pendência pergunta todos os dados em falta; até 3 tentativas com o modelo; no máximo 3 chamadas ao modelo por interação do RH.
- Decisões do spec-writer: a fusão entre rodadas; o `interrupt_id` `"{pedido_id}-dado-{rodada}"`; os prefixos de time e a tabela de níveis; a sessão MCP por nó; a guarda de rede por porta; `pedido_extraido` gravado com a saída bruta do agente a cada rodada (com `rodada` no detalhe).
- `tipo` é aceito só como `admissao` ou `desligamento` (com normalização de "admissão" e "demissão"/"desligamento"). Ausente ou outro valor vira `dado_faltante` do campo `tipo`.
- `pessoa` precisa ter pelo menos dois nomes, porque a regra do e-mail usa o primeiro e o último. Senão, vira `dado_faltante` do campo `pessoa`.
- O colaborador com `situacao: desligado` ainda é "encontrado". Recusar esse caso está fora do escopo.
- O `pedido` exposto na API guarda só os 5 campos do contrato (`PedidoEstruturado` com `extra="forbid"`). O gestor e o e-mail seguem só na saída do nó `conferir`.
- Referências ADK consultadas: skill `adk-agent-builder` (`llm-agent-nodes.md`, `human-in-the-loop.md`, `dynamic-nodes.md`, `routing-and-conditions.md`, `best-practices.md`, `testing.md` para o `FakeLlm`); skill `adk-architecture` (`architecture-checkpoint-resume.md`, `architecture-workflow-resumability.md`); código instalado `google-adk` 2.16.1: `events/request_input.py`, `workflow/utils/_workflow_hitl_utils.py` (`create_request_input_response`), `workflow/_llm_agent_wrapper.py` (validação do `output_schema`), `agents/context.py` (`Context.run_node`).
- Formato do MCP confirmado chamando o servidor por MCP: `listar_times` → `{"times": [{"id", "nome", "gestor": {"id", "nome", "email"}}]}`; `listar_cargos` → `{"cargos": [{"id", "nome"}], "niveis": ["junior", "pleno", "senior"]}`; `consultar_time` e `consultar_colaborador` → `{"encontrado": bool, ...}`.

## 4. Visão dos componentes (Component Overview)

**Backend:**

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `esteira/agente/__init__.py` | Novo | API pública | Reexporta `PedidoExtraido`, `criar_extrator`, `montar_prompt` |
| `esteira/agente/extrator.py` | Novo | Agente extrator | `PedidoExtraido(BaseModel)` com 5 campos `str \| None`; `instrucao(catalogo)` em português, com regras: só extrair, ids do catálogo ou valor citado, `null` quando ausente, nunca acessos; `montar_prompt(texto_original, conversa)`; `criar_extrator(modelo: str \| BaseLlm) -> LlmAgent` |
| `esteira/diretorio/__init__.py` | Novo | API pública | Reexporta cliente, `Diretorio` (Protocol), `DiretorioIndisponivel`, `conferir_pedido`, `Conferencia` |
| `esteira/diretorio/cliente.py` | Novo | Cliente MCP | `Diretorio` (Protocol com os 4 métodos `async`); `ClienteDiretorio(url, ao_consultar)`, que abre e fecha a sessão MCP (`abrir_diretorio(url, ao_consultar)` como gerenciador de contexto `async`); cada chamada lê `structuredContent`, chama `ao_consultar(ferramenta, argumentos, resultado)` e converte falha de conexão ou `isError` em `DiretorioIndisponivel` |
| `esteira/diretorio/normalizacao.py` | Novo | Funções puras | `normalizar(texto)`, `limpar_time(texto)`, `resolver_cargo(valor, cargos) -> str \| None`, `resolver_nivel(valor, niveis) -> str \| None`, `resolver_tipo(valor) -> str \| None`, `pessoa_valida(nome) -> bool` |
| `esteira/diretorio/conferencia.py` | Novo | Validação | `Conferencia` (dataclass: `completo`, `pedido`, `gestor`, `email`, `faltantes: list[Falta]`, `mensagem`); `async conferir_pedido(extraido, anterior, diretorio) -> Conferencia`; `montar_mensagem(faltantes, pessoa, times_disponiveis)` |
| `esteira/workflow/entendimento.py` | Novo | Nós do grafo | `DependenciasEntendimento`; fábricas dos nós `preparar_extracao`, `extrair`, `conferir`, `perguntar_rh`, `encerrar`; constantes `MOTIVO_PROVISORIO_F05`, `MAX_TENTATIVAS = 3`, `MOTIVO_DIRETORIO = "diretório indisponível"` |
| `esteira/workflow/grafo.py` | Alterado | Grafo | `criar_workflow(dependencias)` com as arestas da seção 2. `criar_app_adk` não muda. Sai o `no_provisorio` |
| `esteira/workflow/executor.py` | Alterado | Retomada | `RespostaInvalida`; `_pendencia_da_pausa` devolve `(pendencia, pedido_parcial)`; `responder` valida, grava `resposta_rh`, monta o `FunctionResponse` e reusa `_processar(pedido_id, mensagem)` (compartilhado com `executar_pedido`) |
| `esteira/api/erros.py` | Alterado | Erros | `RespostaInvalida` → `422 {"detail": ...}` |
| `esteira/config.py` | Alterado | Credenciais | `aplicar_credenciais_gemini(config)` |
| `esteira/app.py` | Alterado | Composição | `criar_api(config, workflow=None)`: sem workflow injetado, monta `DependenciasEntendimento` com o `GravadorTrilha`, `abrir_diretorio(config.nimbus_diretorio_url, ...)` e `criar_extrator(config.modelo_agente)`, e chama `aplicar_credenciais_gemini` |
| `scripts/medir_modelos.py` | Novo | Medição | `uv run python scripts/medir_modelos.py gemini-2.5-flash-lite gemini-2.5-flash`. Para os 4 textos de admissão do `DESAFIO.md` (Carla, Rodrigo, Beatriz, Renata), roda preparar, extrair e conferir com um banco temporário, mede a latência e compara com o esperado. Grava `docs/F05-agente-extrator-e-conferencia-no-diretorio/medicao-modelos.md` |

**Testes:**

| Arquivo | Novo/Alterado | Propósito |
|---|---|---|
| `tests/conftest.py` | Alterado | Guarda de rede `autouse`; fixtures `diretorio_falso` (dados de exemplo **escritos no teste**, nunca lidos de `dados/diretorio.json`) e `llm_falso` (`FakeLlm` com respostas roteirizadas) |
| `tests/test_guarda_de_rede.py` | Novo | Prova que a guarda recusa `8765`, `8100`, `8000` e hosts externos, e aceita `socketpair` |
| `tests/diretorio/test_normalizacao.py` | Novo | Normalização pura |
| `tests/diretorio/test_cliente.py` | Novo | Parse do `structuredContent`, `ao_consultar`, `DiretorioIndisponivel` (sessão MCP falsa) |
| `tests/diretorio/test_conferencia.py` | Novo | Regras de válido, faltante e inexistente, com mensagem |
| `tests/agente/test_extrator.py` | Novo | Schema, instrução com catálogo, prompt da re-extração, agente sem ferramentas |
| `tests/workflow/test_entendimento.py` | Novo | Grafo com Runner real, `FakeLlm` e `DiretorioFalso`: pausa, retomada, repetição, falhas |
| `tests/test_api_contrato.py`, `tests/test_workflow.py`, `tests/auditoria/test_plugin.py` | Alterados | Trocar o nó provisório da F01 pelo workflow da F05 com fakes, ou injetar o workflow de teste já existente |

## 5. Contratos da API (API Contracts)

Rotas do `DESAFIO.md` (sem renomear campos, caminhos nem status). Esta feature muda o comportamento de duas.

**Endpoint: abrir pedido.** `POST /pedidos` `{"texto": "..."}` → `201`.

Pedido sem time (passo 3):

```json
{
  "pedido_id": "4f0c…",
  "situacao": "aguardando_resposta",
  "pendencia": {
    "id": "4f0c…-dado-1",
    "tipo": "dado_faltante",
    "mensagem": "Qual é o time do Rodrigo Salles? Times disponíveis: Pagamentos, Risco, Plataforma, Dados.",
    "campos": ["time"]
  },
  "pedido": {"tipo": "admissao", "pessoa": "Rodrigo Salles", "time": null, "cargo": "analista-de-produto", "nivel": "pleno"},
  "acessos": {"criados": [], "revogados": []}
}
```

Pedido completo, com o fim provisório desta feature:

```json
{
  "pedido_id": "9a1e…",
  "situacao": "falhou",
  "pendencia": null,
  "pedido": {"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco", "cargo": "engenheiro-de-software", "nivel": "pleno"},
  "acessos": {"criados": [], "revogados": []}
}
```

**Endpoint: responder pendência.** `POST /pedidos/{pedido_id}/respostas`

```json
{"pendencia_id": "4f0c…-dado-1", "resposta": {"texto": "É do time Jurídico"}}
```

`200` com nova pendência (id diferente):

```json
{
  "pedido_id": "4f0c…",
  "situacao": "aguardando_resposta",
  "pendencia": {
    "id": "4f0c…-dado-2",
    "tipo": "dado_faltante",
    "mensagem": "O time \"Jurídico\" não existe no diretório. Times disponíveis: Pagamentos, Risco, Plataforma, Dados. Qual é o time do Rodrigo Salles?",
    "campos": ["time"]
  },
  "pedido": {"tipo": "admissao", "pessoa": "Rodrigo Salles", "time": null, "cargo": "analista-de-produto", "nivel": "pleno"},
  "acessos": {"criados": [], "revogados": []}
}
```

**Erros:**

| Situação | HTTP | Corpo |
|---|---|---|
| Pedido inexistente | 404 | `{"detail": "pedido não encontrado"}` |
| `pendencia_id` não é a pendência aberta (inclusive id já substituído) | 409 | `{"detail": "não existe pendência com esse id nesse pedido"}` |
| Pendência `dado_faltante` respondida sem `texto` string não vazia | 422 | `{"detail": "resposta inválida: informe {\"texto\": \"...\"}"}` |

**Trilha (etapas gravadas por esta feature):**

| Etapa | Detalhe | Quando |
|---|---|---|
| `consulta_diretorio` | `{ferramenta, argumentos, resultado}` (resultado cortado em 2.000 caracteres) | A cada chamada MCP |
| `pedido_extraido` | `{rodada, tipo, pessoa, time, cargo, nivel}` (saída do agente) | A cada extração bem-sucedida |
| `pergunta_rh` | `{pendencia_id, mensagem, campos}` | Ao abrir pendência `dado_faltante` |
| `resposta_rh` | `{pendencia_id, texto}` | Ao aceitar a resposta, antes de retomar |
| `pedido_falhou` | `{motivo}` | Pelo executor (F04): `diretório indisponível`, `modelo não devolveu um pedido válido após 3 tentativas: …` ou o motivo provisório |

## 6. Modelo de dados (Data Model)

Sem mudança de schema. `pedidos.pedido` passa a receber o pedido parcial durante a pausa e o pedido validado no fim. `pedidos.pendencia` recebe `{id, tipo, mensagem, campos}`. As sessões e os eventos do ADK (estado `texto_original`, `rodada`, `conversa`, `validado`, `catalogo`) ficam no mesmo SQLite, pelo `DatabaseSessionService`.

**Estado da sessão (chaves gravadas por `Event(state=...)`):**

| Chave | Tipo | Escrita por |
|---|---|---|
| `texto_original` | `str` | `preparar_extracao` (primeira rodada) |
| `rodada` | `int` | `preparar_extracao` (incrementa) |
| `conversa` | `list[{pergunta, resposta}]` | `preparar_extracao`, ao receber a resposta do RH |
| `catalogo` | `{times: [{id, nome}], cargos: [{id, nome}], niveis: [...]}` | `preparar_extracao` |
| `validado` | `dict` com os campos já conferidos | `conferir` |

## 7. Estratégia de testes (Testing Strategy)

TDD em toda a lógica determinística: normalização, conferência, mensagem, prompt, repetição e retomada. Nenhum teste chama o Gemini ou o MCP, e a guarda de rede garante isso. O modelo é um `FakeLlm(BaseLlm)` com respostas roteirizadas (`testing.md`), e o diretório é um `DiretorioFalso` com dados escritos no próprio teste.

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/diretorio/test_normalizacao.py` | Unitário | `normalizacao.py` |
| `tests/diretorio/test_cliente.py` | Unitário | `cliente.py` com sessão falsa |
| `tests/diretorio/test_conferencia.py` | Unitário (async) | `conferencia.py` |
| `tests/agente/test_extrator.py` | Unitário | `extrator.py` |
| `tests/workflow/test_entendimento.py` | Integração (Runner real, SQLite em `tmp_path`) | grafo, `executor.py` |
| `tests/test_api_contrato.py` | Integração (TestClient) | `respostas`: `409`, `422`, pendência com pedido parcial |
| `tests/test_guarda_de_rede.py` | Unitário | guarda de rede |

**`test_normalizacao.py`:**

| Função | Asserções |
|---|---|
| `test_normalizar_remove_acentos_e_caixa` | `"Jurídico "` → `"juridico"` |
| `test_limpar_time_remove_prefixos` | `"time de Risco"`, `"equipe de Dados"` → `"Risco"`, `"Dados"` |
| `test_resolver_cargo_por_nome_e_flexao` | `"engenheira de software"` → `engenheiro-de-software`; `"Analista de Produto"` → `analista-de-produto`; id literal aceito |
| `test_resolver_cargo_inexistente` | `"advogado"` → `None` |
| `test_resolver_nivel_variantes` | `plena`→`pleno`, `Sênior`→`senior`, `jr`→`junior`, `engenheiro-de-software`→`None` |
| `test_resolver_tipo` | `admissão`→`admissao`; `demissão`, `desligamento`→`desligamento`; `outro`→`None` |
| `test_pessoa_valida_exige_nome_e_sobrenome` | `"Carla Mendes"` válido; `"Carla"` e `""` inválidos |

**`test_cliente.py`:**

| Função | Asserções |
|---|---|
| `test_consultar_time_le_structured_content` | Retorna o dict do MCP; `ao_consultar` chamado com ferramenta, argumentos e resultado |
| `test_falha_de_conexao_vira_diretorio_indisponivel` | Sessão que lança `OSError`/`ExceptionGroup` → `DiretorioIndisponivel` |
| `test_is_error_vira_diretorio_indisponivel` | `isError=True` → `DiretorioIndisponivel` |
| `test_nao_le_arquivo_do_diretorio` | O código-fonte de `esteira/` não contém `diretorio.json` |

**`test_conferencia.py`:**

| Função | Asserções |
|---|---|
| `test_admissao_completa_valida` | Carla → `completo=True`, ids, gestor do time |
| `test_admissao_sem_time_pede_time` | `faltantes=[time]`; mensagem cita a pessoa e os times disponíveis |
| `test_time_inexistente_vira_falta_com_valor_citado` | `"Jurídico"` → falta `time` com `citado="Jurídico"`; mensagem diz que não existe |
| `test_cargo_e_nivel_trocados_nao_passam` | `nivel="engenheiro-de-software"` → falta `nivel` |
| `test_varios_faltantes_numa_pergunta` | Sem time e sem nível → uma mensagem com os dois |
| `test_desligamento_encontra_email` | Marcos → `email` do colaborador, `gestor=None`, sem time/cargo/nível obrigatórios |
| `test_desligamento_pessoa_inexistente` | Falta `pessoa`, mensagem "não encontrei" |
| `test_tipo_ausente_pede_tipo` | Falta `tipo` |
| `test_fusao_mantem_campo_validado` | Rodada 2 com `cargo=None` mantém o cargo da rodada 1 |
| `test_diretorio_indisponivel_propaga` | `DiretorioIndisponivel` sobe para o nó |

**`test_extrator.py`:**

| Função | Asserções |
|---|---|
| `test_schema_tem_os_cinco_campos_opcionais` | Campos e `None` por padrão |
| `test_instrucao_lista_catalogo_e_proibe_acessos` | Ids e nomes dos times e cargos; os níveis; texto proibindo escolher acessos |
| `test_prompt_inclui_texto_original_e_respostas` | Prompt com o texto original e os pares pergunta e resposta |
| `test_agente_sem_ferramentas_e_turno_unico` | `tools == []`, `mode == "single_turn"`, `include_contents == "none"`, `output_schema is PedidoExtraido` |

**`test_entendimento.py`** (Runner real, `FakeLlm`, `DiretorioFalso`):

| Função | Asserções |
|---|---|
| `test_pedido_completo_termina_com_pedido_preenchido` | `falhou` com motivo provisório; `pedido` com os ids; trilha com `consulta_diretorio` e `pedido_extraido` |
| `test_sem_time_pausa_com_pedido_parcial` | `aguardando_resposta`; pendência `dado_faltante` com `campos=["time"]`; `pedido.cargo`/`nivel` preenchidos e `time=None`; trilha com `pergunta_rh` |
| `test_resposta_invalida_gera_nova_pendencia` | Responder "Jurídico" → nova pendência com id diferente; o id antigo dá `PendenciaInexistente` |
| `test_resposta_valida_completa_o_pedido` | Responder "Dados" → `time="dados"`, sem pendência; `resposta_rh` na trilha; o prompt da 2ª rodada contém o texto original e a resposta |
| `test_resposta_sem_texto_e_invalida` | `{"aprovado": True}` e `{"texto": ""}` → `RespostaInvalida`; pendência igual; nada na trilha |
| `test_modelo_vazio_repete_ate_tres` | `FakeLlm` vazio, vazio, válido → conclui; 3 chamadas ao modelo |
| `test_modelo_invalido_tres_vezes_falha` | 3 respostas não JSON → `falhou` com motivo citando 3 tentativas; nenhuma consulta de conferência |
| `test_diretorio_indisponivel_falha_sem_chamar_modelo` | `DiretorioFalso` que lança → `falhou`, motivo `diretório indisponível`; 0 chamadas ao modelo |
| `test_uma_chamada_ao_modelo_por_rodada` | Fluxo Rodrigo (3 rodadas) → exatamente 3 chamadas ao `FakeLlm` (nenhuma repetida na retomada) |
| `test_retomada_apos_novo_runner` | Pausa, fecha o Runner, cria outro sobre o mesmo banco, responde → retoma |

## Error Handling

| Situação | Comportamento |
|---|---|
| MCP fora do ar ou erro de protocolo (`preparar_extracao` ou `conferir`) | `DiretorioIndisponivel` → nó entrega `{"situacao": "falhou", "motivo": "diretório indisponível"}` a `encerrar`; nada criado; `pedido_falhou` na trilha |
| Modelo devolve vazio, JSON fora do schema ou erro da API (inclusive cota `429`) | Nova tentativa, até 3; persistindo, `falhou` com `modelo não devolveu um pedido válido após 3 tentativas: <último erro>` |
| Modelo troca cargo e nível ou inventa um id | A conferência por código rejeita → `dado_faltante`, sem chute |
| Valor citado inexistente (time, cargo, nível, pessoa) | `dado_faltante` citando o valor e as opções válidas (times, cargos e níveis) |
| `pendencia_id` diferente da pendência aberta (inclusive id antigo, pedido sem pendência) | `409`, sem efeito |
| Resposta de `dado_faltante` sem `texto` não vazio | `422`, sem efeito; pendência continua |
| Pedido inexistente em `respostas` | `404` |
| Exceção inesperada durante a retomada | `falhou` com o motivo na trilha (mesmo tratamento de `executar_pedido`) |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD (F05) | Onde está nesta spec |
|---|---|
| Consumes | Seção 1 (Entrada) |
| Provides | Seção 1 (Saída) e seção 4 (`conferencia.py`, `entendimento.py`) |
| Capabilities | Seções 1, 3 e 4 |
| Experience | Seção 5 (exemplos do Rodrigo e do Jurídico) |
| Error Handling | Seção Error Handling |
