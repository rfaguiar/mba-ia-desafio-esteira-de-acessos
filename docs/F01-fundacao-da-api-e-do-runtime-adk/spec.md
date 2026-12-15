# Spec: Fundação da API e do runtime ADK

**Complexidade:** medium

## 1. Visão técnica (Technical Overview)

**O quê.** Criar o pacote `esteira/` com a infraestrutura que as demais features usam:

- configuração centralizada (`.env` + ambiente do processo);
- persistência SQLite em `var/esteira.db`, guardando:
  - pedidos;
  - a trilha mínima;
  - as sessões do ADK (`DatabaseSessionService`);
- o `App` e o `Runner` do Google ADK 2, executando um `Workflow` com um único nó provisório;
- a API FastAPI em `http://localhost:8000`, com as quatro rotas do contrato e o objeto de resposta de 5 campos;
- o entry point `uv run esteira-api`;
- o `.env.example`;
- um workflow do GitHub Actions que roda os quality gates em todo PR para a `main`.

**Por quê.** Todas as features seguintes precisam de três coisas que existem só aqui:

- um registro de pedido persistente, que responda pelo contrato;
- um runtime ADK cujas sessões sobrevivam a reinício: base da Garantia 2 (pendência sobrevive ao reinício) e da trilha persistida;
- um único ponto de leitura de variáveis de ambiente.

O nó provisório deixa o caminho HTTP → Runner → Workflow → registro testável de ponta a ponta antes de existir o agente (F05) e o grafo real (F06/F07).

**Escopo.**

**Incluído:**
- Dependências via `uv add`:
  - `google-adk[db]==2.16.1` (versão exata, série 2, ≥ 2.2.0);
  - `python-dotenv`;
  - em dev: `ruff` e `pytest-asyncio`.
- Inclusão do pacote `esteira` no build (`module-name = ["nimbus", "esteira"]`) e o script `esteira-api`.
- `esteira/config.py`: único leitor de variáveis de ambiente.
- Persistência SQLite (`pedidos`, `trilha`) e sessões ADK no mesmo arquivo.
- Workflow ADK provisório (`no_provisorio`), `App` com `ResumabilityConfig(is_resumable=True)` e `Runner` com `DatabaseSessionService`.
- O executor de pedidos, que:
  - cria o pedido e a sessão (`session_id = pedido_id`);
  - roda o workflow;
  - detecta pausa (`RequestInput`) ou saída final;
  - converte exceções em `falhou`.
- As rotas `POST /pedidos`, `POST /pedidos/{pedido_id}/respostas`, `GET /pedidos/{pedido_id}` e `GET /pedidos/{pedido_id}/trilha`, com `404`, `409` e `422` em JSON.
- A trilha mínima, com as etapas `pedido_recebido` e `pedido_falhou`.
- `.env.example`, `.github/workflows/quality-gates.yml` e configuração do `ruff`.

**Contratos de entrada (Consumes):** nenhum. É a fundação.

**Contratos de saída (Provides):**
- `RepositorioPedidos` e o objeto de resposta de 5 campos (`RespostaPedido`). Usados pela F04 e pela F05.
- `registrar_etapa` / `listar_trilha`, sobre a tabela `trilha`. A F04 estende com plugin e novas etapas.
- `criar_runner(config, workflow)` e `ServicoPedidos.executar_pedido`. Usados pela F05, que troca o nó provisório pelo grafo real.
- `Config`: `google_api_key`, `modelo_agente`, `nimbus_sistemas_url`, `nimbus_diretorio_url` e `caminho_banco`. Usada pela F03 e pela F05.

**Adiado / fora desta feature:**
- Extração pelo agente.
- Validação no MCP.
- Política e sistemas.
- Retomada de pendência pela rota de respostas: a F01 só responde `404`/`409`, e a F05 implementa a retomada.
- Plugin de auditoria.

## 2. Impacto na arquitetura (Architecture Impact)

Componentes afetados:

- `pyproject.toml`, `uv.lock`: dependências, build, script, ruff, pytest.
- `.env.example`, `.github/workflows/quality-gates.yml`.
- `esteira/config.py`.
- `esteira/persistencia/banco.py`, `esteira/persistencia/pedidos.py`, `esteira/persistencia/trilha.py`.
- `esteira/workflow/grafo.py`, `esteira/workflow/executor.py`.
- `esteira/api/schemas.py`, `esteira/api/rotas.py`, `esteira/api/erros.py`.
- `esteira/app.py`.
- `tests/`.

```mermaid
graph TD
    RH["RH (cliente HTTP)"] --> API["esteira/api/rotas.py (FastAPI :8000)"]
    API --> SRV["esteira/workflow/executor.py (ServicoPedidos)"]
    SRV --> REPO["esteira/persistencia/pedidos.py"]
    SRV --> TRI["esteira/persistencia/trilha.py"]
    SRV --> RUN["ADK Runner"]
    RUN --> WF["esteira/workflow/grafo.py (Workflow + no_provisorio)"]
    RUN --> SES["DatabaseSessionService"]
    REPO --> DB[("var/esteira.db")]
    TRI --> DB
    SES --> DB
    CFG["esteira/config.py"] --> APP["esteira/app.py (main, criar_api, criar_runner)"]
    APP --> API
    APP --> RUN
```

Fluxo de `POST /pedidos`:

1. A rota valida o corpo e chama `ServicoPedidos.executar_pedido(pedido_id, texto)`.
2. O executor grava o pedido e a etapa `pedido_recebido`, cria a sessão ADK `session_id=pedido_id` e roda `runner.run_async(...)` com o texto como `new_message`.
3. Se um evento trouxer a chamada de função `adk_request_input`, o pedido fica `aguardando_resposta` (caminho preparado para a F05 e a F06).
4. Senão, o executor lê o último `output` do workflow (`{"situacao", "motivo", ...}`) e atualiza o registro.
5. Qualquer exceção vira `falhou`, com a etapa `pedido_falhou` na trilha.
6. A rota devolve o objeto de 5 campos com `201`.

## 3. Decisões técnicas (Technical Decisions)

| Decisão | Abordagem escolhida | Alternativa considerada | Trade-off |
|---|---|---|---|
| Versão do ADK | `google-adk[db]==2.16.1` (a mais nova da série 2 no PyPI; extra `db` traz `sqlalchemy[asyncio]`, `aiosqlite` já é dependência base) | 2.14.x, versão em que as skills foram verificadas | Algum símbolo pode ter mudado desde a 2.14; confirmar no código em `.venv/Lib/site-packages/google/adk/` antes de usar |
| Arquivo SQLite | Um arquivo só, `var/esteira.db`: tabelas do ADK (criadas pelo `DatabaseSessionService` via `sqlite+aiosqlite:///<caminho absoluto>`) + `pedidos` e `trilha` | Dois arquivos (sessões ADK e domínio) | Dois mecanismos de acesso no mesmo arquivo; mitigado com `journal_mode=WAL` e `busy_timeout=5000` |
| Acesso às nossas tabelas | `sqlite3` da biblioteca padrão, uma conexão curta por operação | `aiosqlite` ou SQLAlchemy | Chamadas bloqueantes curtas no event loop; aceitável, porque o avaliador processa um pedido por vez |
| Subida da API | `uv run esteira-api` → `esteira.app:main` valida a config, abre o banco e chama `uvicorn.run(..., host="127.0.0.1", port=8000)` | `uv run uvicorn esteira.app:app` | Exige `module-name = ["nimbus", "esteira"]` no build backend |
| Leitura do `.env` | `python-dotenv` com `override=False`; arquivo `.env` da raiz ou `ESTEIRA_ENV_FILE`; vazio = ausente | `pydantic-settings` | Validação manual simples, sem dependência extra |
| Identidade do pedido | `pedido_id = uuid4().hex`, igual ao `session_id` da sessão ADK; `user_id="rh"`; `app_name="esteira"` | Sessão com id próprio e mapeamento separado | Um pedido = uma sessão; retomada direta pelo id |
| Nó provisório | `Workflow(name="esteira", edges=[("START", no_provisorio)])`; o nó devolve `{"situacao": "falhou", "motivo": "processamento ainda não implementado"}` | Rota que devolve `falhou` sem passar pelo Runner | O caminho Runner → sessão persistida já fica exercitado desde a F01 |
| Retomável | `App(name="esteira", root_agent=workflow, resumability_config=ResumabilityConfig(is_resumable=True))` | Replay sem `App` | Checkpoints em `agent_state`; base para a F06 |
| CI | `.github/workflows/quality-gates.yml` em `pull_request` e `push` na `main`, rodando os mesmos gates do contrato | Gates só locais | Testes precisam rodar sem chave real e sem serviços da Nimbus |

**Premissas (assumptions):**
- Convenção de fixtures: `tests/fixtures/`. É greenfield, então esta feature estabelece a convenção. Arquivos de ambiente de teste ficam em `tests/fixtures/env/`.
- Dados de teste: criados por fixtures do `pytest` (`tmp_path` + `monkeypatch`), seguindo o estilo de `testes/test_sistemas.py`. Não há seed.
- Nenhum mock externo: a F01 não chama o Gemini, os sistemas nem o MCP. `GOOGLE_API_KEY` é obrigatória desde já porque a F05 a usará.
- `Runner(app=..., session_service=...)` e o nome exato do evento de pausa (`adk_request_input`) seguem a skill `adk-agent-builder` (`references/human-in-the-loop.md`, `references/import-paths.md`). A assinatura é confirmada na versão instalada antes do uso.
- `pytest` continua com `testpaths = ["testes"]` (pasta protegida); os testes da solução rodam com caminho explícito: `uv run pytest tests`.

## 4. Visão dos componentes (Component Overview)

**Projeto e CI:**

| Arquivo | Novo/Modificado | Propósito | Responsabilidades |
|---|---|---|---|
| `pyproject.toml` | Modificado | Manifesto | Dependências (`google-adk[db]==2.16.1`, `python-dotenv`; dev: `ruff`, `pytest-asyncio`); `[project.scripts] esteira-api = "esteira.app:main"`; `[tool.uv.build-backend] module-name = ["nimbus", "esteira"]`; `[tool.ruff]` (target `py312`, `line-length = 100`, regras `E,F,I,UP,B`); `asyncio_mode = "auto"` no pytest |
| `uv.lock` | Modificado | Lock | Gerado pelo `uv add`; nunca editado à mão |
| `.env.example` | Novo | Modelo de variáveis | Listar `GOOGLE_API_KEY=`, `MODELO_AGENTE=`, `NIMBUS_SISTEMAS_URL=http://localhost:8100`, `NIMBUS_DIRETORIO_URL=http://localhost:8765/mcp`, `ESTEIRA_DB=var/esteira.db` e `# ESTEIRA_ENV_FILE=` comentado, sem segredos |
| `.github/workflows/quality-gates.yml` | Novo | CI | Rodar em `ubuntu-latest`, com `actions/checkout` (`fetch-depth: 0`) e `astral-sh/setup-uv` (cache, Python de `.python-version`), os passos: `uv sync --locked`, `ruff check`, `ruff format --check`, `pytest tests`, isolamento do `nimbus` (`git grep`) e pastas intocadas (`git diff --exit-code origin/${{ github.base_ref }}` no PR; `${{ github.event.before }}` no push) |

**Pacote `esteira/`:**

| Arquivo | Novo/Modificado | Propósito | Responsabilidades |
|---|---|---|---|
| `esteira/__init__.py` | Novo | Pacote | Vazio |
| `esteira/config.py` | Novo | Configuração | `Config` (`dataclass(frozen=True)`: `google_api_key`, `modelo_agente`, `nimbus_sistemas_url`, `nimbus_diretorio_url`, `caminho_banco: Path`); `ConfigInvalida`; `carregar_config()`: carrega `.env` (ou `ESTEIRA_ENV_FILE`) com `override=False`, trata vazio como ausente e lança `ConfigInvalida("Variável obrigatória ausente: <NOME>")`. Único módulo que toca `os.environ` |
| `esteira/persistencia/__init__.py` | Novo | Pacote | Reexporta as funções públicas |
| `esteira/persistencia/banco.py` | Novo | Conexão e schema | `preparar_banco(caminho)`: cria a pasta, ativa WAL e cria as tabelas (idempotente, `PRAGMA user_version = 1`); `conectar(caminho)`: conexão com `busy_timeout` e `row_factory`; `BancoIndisponivel(caminho, erro)` |
| `esteira/persistencia/pedidos.py` | Novo | Registro do pedido | `RegistroPedido` (dataclass com os 5 campos + `texto`); `RepositorioPedidos(caminho)` com `criar`, `obter` (devolve `None` se não existe) e `atualizar` (situação, pendência, pedido, acessos) |
| `esteira/persistencia/trilha.py` | Novo | Trilha mínima | `registrar_etapa(caminho, pedido_id, etapa, detalhe: dict)` com `horario` UTC ISO-8601; `listar_trilha(caminho, pedido_id)` em ordem de inserção |
| `esteira/workflow/__init__.py` | Novo | Pacote | — |
| `esteira/workflow/grafo.py` | Novo | Grafo ADK | `no_provisorio(node_input)`; `criar_workflow()` → `Workflow`; `criar_app_adk(workflow)` → `App` retomável. A F05/F06 trocam o grafo aqui |
| `esteira/workflow/executor.py` | Novo | Execução do pedido | `ServicoPedidos(runner, repositorio, caminho_banco)`, com:<br>• `executar_pedido(pedido_id, texto)`: grava, cria a sessão, roda, mapeia pausa/saída, converte exceção em `falhou`;<br>• `consultar(pedido_id)`;<br>• `responder(pedido_id, pendencia_id, resposta)`: `404`/`409` na F01;<br>• `trilha(pedido_id)`.<br>Exceções `PedidoNaoEncontrado` e `PendenciaInexistente` |
| `esteira/api/__init__.py` | Novo | Pacote | — |
| `esteira/api/schemas.py` | Novo | Contrato HTTP | `NovoPedido {texto: str}`, `NovaResposta {pendencia_id: str, resposta: dict}`, `PedidoEstruturado`, `Pendencia` (`extra="allow"` para gestor e acessos), `ItemAcesso {sistema, recurso}`, `Acessos {criados, revogados}`, `RespostaPedido` (5 campos, nada a mais), `ItemTrilha {horario, etapa, detalhe}` |
| `esteira/api/rotas.py` | Novo | Rotas | `APIRouter` com as 4 rotas; `ServicoPedidos` obtido de `request.app.state` |
| `esteira/api/erros.py` | Novo | Mapeamento de erros | Handlers: `PedidoNaoEncontrado` → `404 {"detail": "pedido não encontrado"}`; `PendenciaInexistente` → `409 {"detail": "não existe pendência com esse id nesse pedido"}`; `Exception` → `500 {"detail": "erro interno"}` (nunca sem corpo) |
| `esteira/app.py` | Novo | Composição | `criar_runner(config, workflow=None)`: `DatabaseSessionService(db_url=...)` + `Runner(app=..., session_service=...)`; `criar_api(config, workflow=None)` → `FastAPI` com `lifespan` (prepara o banco, monta o `ServicoPedidos`); `main()`: carrega a config, prepara o banco e roda o uvicorn em `127.0.0.1:8000`; em `ConfigInvalida`/`BancoIndisponivel`, escreve a mensagem no stderr e sai com código 1 |

**Banco de dados:**

| Arquivo de schema | Tabelas | Operação | Notas |
|---|---|---|---|
| `esteira/persistencia/banco.py` (DDL embutido) | `pedidos`, `trilha` | CREATE IF NOT EXISTS | Executado na subida; tabelas do ADK são criadas pelo próprio `DatabaseSessionService` |

## 5. Contratos da API (API Contracts)

Todas as rotas recebem e devolvem JSON. Sem autenticação. Os campos e status seguem o `DESAFIO.md` à risca.

**Objeto de resposta (`RespostaPedido`):**

| Campo | Tipo | Descrição |
|---|---|---|
| `pedido_id` | `string` | `uuid4().hex` |
| `situacao` | `"aguardando_resposta" \| "concluido" \| "falhou"` | Situação atual |
| `pendencia` | `null \| {id, tipo, mensagem, ...}` | `tipo`: `dado_faltante` ou `aprovacao`; campos extras permitidos (gestor, acessos) |
| `pedido` | `{tipo, pessoa, time, cargo, nivel}` | `null` em cada campo desconhecido |
| `acessos` | `{criados: [{sistema, recurso}], revogados: [{sistema, recurso}]}` | Listas vazias na F01 |

**Endpoint: Abrir pedido**: `POST /pedidos`

| Campo | Tipo | Obrigatório | Validação | Descrição |
|---|---|---|---|---|
| `texto` | `string` | Sim | presente, tipo string | Pedido em texto livre |

```json
{"texto": "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."}
```

Resposta `201` (comportamento da F01, com o nó provisório):

```json
{
  "pedido_id": "4f1c2a9e8b7d4c3fa1e2d3c4b5a69788",
  "situacao": "falhou",
  "pendencia": null,
  "pedido": {"tipo": null, "pessoa": null, "time": null, "cargo": null, "nivel": null},
  "acessos": {"criados": [], "revogados": []}
}
```

**Endpoint: Responder pendência**: `POST /pedidos/{pedido_id}/respostas`

| Campo | Tipo | Obrigatório | Validação | Descrição |
|---|---|---|---|---|
| `pendencia_id` | `string` | Sim | presente | Id da pendência aberta |
| `resposta` | `object` | Sim | objeto JSON | `{"texto": "..."}` ou `{"aprovado": bool}` |

```json
{"pendencia_id": "abc", "resposta": {"texto": "É do time de Dados"}}
```

Na F01, sem pendência aberta, a resposta é sempre `409`.

**Endpoint: Consultar pedido**: `GET /pedidos/{pedido_id}` → `200` com `RespostaPedido`.

**Endpoint: Consultar trilha**: `GET /pedidos/{pedido_id}/trilha` → `200`:

```json
[
  {"horario": "2026-12-15T22:10:01.123456+00:00", "etapa": "pedido_recebido", "detalhe": {"texto": "Admissão da Carla..."}},
  {"horario": "2026-12-15T22:10:01.456789+00:00", "etapa": "pedido_falhou", "detalhe": {"motivo": "processamento ainda não implementado"}}
]
```

**Erros:**

| Código | HTTP | Quando | Corpo |
|---|---|---|---|
| `PEDIDO_NAO_ENCONTRADO` | 404 | `{pedido_id}` inexistente em qualquer rota com id | `{"detail": "pedido não encontrado"}` |
| `PENDENCIA_INEXISTENTE` | 409 | `pendencia_id` não é a pendência aberta do pedido (ou não há pendência) | `{"detail": "não existe pendência com esse id nesse pedido"}` |
| `CORPO_INVALIDO` | 422 | JSON malformado, campo ausente ou tipo errado | `{"detail": [...]}` padrão do FastAPI; nenhum pedido criado |
| `ERRO_INTERNO` | 500 | Exceção fora da execução do pedido | `{"detail": "erro interno"}` |

Exceções durante a execução do pedido **não** viram `500`. O pedido termina em `falhou`, a rota devolve `201`/`200` com o objeto de 5 campos e o motivo vai para a trilha.

## 6. Modelo de dados (Data Model)

**Tabela: `pedidos`**

| Coluna | Tipo | Nulo | Padrão | Descrição |
|---|---|---|---|---|
| `pedido_id` | `TEXT` | Não | — | PK, `uuid4().hex` |
| `texto` | `TEXT` | Não | — | Texto original do RH |
| `situacao` | `TEXT` | Não | — | `aguardando_resposta`, `concluido` ou `falhou` |
| `pendencia` | `TEXT` | Sim | `NULL` | JSON da pendência aberta |
| `pedido` | `TEXT` | Não | `{"tipo":null,...}` | JSON do pedido estruturado |
| `acessos` | `TEXT` | Não | `{"criados":[],"revogados":[]}` | JSON |
| `criado_em` | `TEXT` | Não | — | ISO-8601 UTC |
| `atualizado_em` | `TEXT` | Não | — | ISO-8601 UTC |

**Tabela: `trilha`**

| Coluna | Tipo | Nulo | Padrão | Descrição |
|---|---|---|---|---|
| `id` | `INTEGER` | Não | autoincremento | PK; define a ordem |
| `pedido_id` | `TEXT` | Não | — | FK para `pedidos` |
| `horario` | `TEXT` | Não | — | ISO-8601 UTC com microssegundos |
| `etapa` | `TEXT` | Não | — | Ex.: `pedido_recebido`, `pedido_falhou` |
| `detalhe` | `TEXT` | Não | `{}` | JSON |

**Índices e restrições:**

| Nome | Tipo | Definição | Propósito |
|---|---|---|---|
| `pk_pedidos` | PRIMARY KEY | `pedidos(pedido_id)` | Identidade |
| `ck_pedidos_situacao` | CHECK | `situacao IN ('aguardando_resposta','concluido','falhou')` | Só status do contrato |
| `fk_trilha_pedido` | FOREIGN KEY | `trilha(pedido_id) REFERENCES pedidos(pedido_id)` | Integridade |
| `ix_trilha_pedido` | INDEX | `trilha(pedido_id, id)` | Listagem ordenada por pedido |

```sql
CREATE TABLE IF NOT EXISTS pedidos (
    pedido_id     TEXT PRIMARY KEY,
    texto         TEXT NOT NULL,
    situacao      TEXT NOT NULL CHECK (situacao IN ('aguardando_resposta','concluido','falhou')),
    pendencia     TEXT,
    pedido        TEXT NOT NULL,
    acessos       TEXT NOT NULL,
    criado_em     TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trilha (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id TEXT NOT NULL REFERENCES pedidos(pedido_id),
    horario   TEXT NOT NULL,
    etapa     TEXT NOT NULL,
    detalhe   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_trilha_pedido ON trilha(pedido_id, id);
```

As tabelas do ADK (sessões, eventos, estados) são do `DatabaseSessionService` e não são tocadas diretamente.

## 7. Estratégia de testes (Testing Strategy)

TDD para a lógica determinística: config, persistência, mapeamento do contrato e executor. Todos os testes rodam sem chave real, sem rede e sem os serviços da Nimbus, com `tmp_path` para o banco e `monkeypatch` para o ambiente. Comando: `uv run pytest tests`.

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/conftest.py` | Fixtures | `config_teste` (chave falsa, banco em `tmp_path`), `cliente` (`TestClient(criar_api(config_teste))`), `ambiente_limpo` (remove as variáveis do processo) |
| `tests/test_config.py` | Unit | `esteira/config.py` |
| `tests/test_persistencia.py` | Unit | `esteira/persistencia/*` |
| `tests/test_workflow.py` | Unit/integração ADK | `esteira/workflow/*` |
| `tests/test_api_contrato.py` | Integração | Rotas e mapeamento de erros |
| `tests/test_reinicio.py` | Integração | Persistência entre duas instâncias da API |
| `tests/test_main.py` | Unit | `esteira.app.main` |
| `tests/test_isolamento.py` | Estático | Nenhum import de `nimbus` em `esteira/` |

**`tests/test_config.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_carrega_obrigatorias_e_padroes` | Env com chave e modelo | `Config` com URLs e caminho padrão |
| `test_falta_google_api_key` | Sem `GOOGLE_API_KEY` | `ConfigInvalida` com `Variável obrigatória ausente: GOOGLE_API_KEY` |
| `test_falta_modelo_agente` | Sem `MODELO_AGENTE` | Mensagem cita `MODELO_AGENTE` |
| `test_vazio_conta_como_ausente` | `GOOGLE_API_KEY=""` | `ConfigInvalida` |
| `test_processo_vence_arquivo` | Var no processo e no arquivo | Vale a do processo |
| `test_env_file_alternativo` | `ESTEIRA_ENV_FILE` aponta outro arquivo | Valores lidos dele |

**`tests/test_persistencia.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_preparar_banco_cria_pasta_e_tabelas` | Caminho em subpasta inexistente | Arquivo criado; tabelas `pedidos` e `trilha` existem |
| `test_preparar_banco_idempotente` | Chamado duas vezes | Sem erro, sem perda de dados |
| `test_caminho_invalido_lanca_banco_indisponivel` | Pasta pai é um arquivo | `BancoIndisponivel` com caminho e erro |
| `test_pedido_ida_e_volta` | `criar` → `obter` → `atualizar` | Campos JSON preservados |
| `test_obter_inexistente_devolve_none` | Id desconhecido | `None` |
| `test_trilha_em_ordem` | 3 etapas | Ordem de inserção, `horario` crescente |
| `test_situacao_fora_do_contrato_rejeitada` | `situacao="xyz"` | Erro de integridade |

**`tests/test_workflow.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_no_provisorio_devolve_falhou` | Chamada direta | `{"situacao": "falhou", "motivo": ...}` |
| `test_executor_marca_falhou_com_no_provisorio` | Runner real + `DatabaseSessionService` em `tmp_path` | Registro `falhou`; trilha `pedido_recebido`, `pedido_falhou` |
| `test_executor_cria_sessao_com_id_do_pedido` | Após executar | `session_service.get_session(app_name="esteira", user_id="rh", session_id=pedido_id)` existe |
| `test_executor_detecta_request_input` | Workflow de teste cujo nó devolve `RequestInput` | Situação `aguardando_resposta` |
| `test_executor_converte_excecao_em_falhou` | Workflow de teste cujo nó lança exceção | Situação `falhou`; motivo na trilha; sem exceção propagada |

**`tests/test_api_contrato.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_post_pedidos_201_cinco_campos` | Corpo válido | `201`; chaves exatamente as 5; `acessos` tem `criados` e `revogados` |
| `test_post_sem_texto_422_nao_cria` | `{}` | `422` JSON; nenhuma linha nova em `pedidos` |
| `test_post_json_malformado_422` | Corpo `"{"` | `422` JSON |
| `test_rotas_com_id_inexistente_404` | Parametrizado: GET pedido, GET trilha, POST respostas | `404` com `detail` |
| `test_get_pedido_devolve_mesmo_objeto` | Após POST | `200`; igual ao corpo do POST |
| `test_trilha_lista_etapas` | Após POST | `200`; itens com `horario`, `etapa`, `detalhe` |
| `test_responder_sem_pendencia_409` | Pedido `falhou` | `409`; registro inalterado |
| `test_erro_na_execucao_vira_falhou_201` | Workflow que lança exceção | `201`, `situacao="falhou"` |

**`tests/test_reinicio.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_pedido_sobrevive_a_nova_instancia` | Dois `TestClient` sobre o mesmo banco | `GET` na segunda instância devolve o mesmo objeto e a mesma trilha |

**`tests/test_main.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_main_sem_chave_sai_com_1` | `ESTEIRA_ENV_FILE` sem chave | `SystemExit(1)`; stderr cita `GOOGLE_API_KEY`; uvicorn não chamado |
| `test_main_banco_invalido_sai_com_1` | `ESTEIRA_DB` em caminho impossível | `SystemExit(1)`; stderr cita o caminho |
| `test_main_sobe_uvicorn_na_8000` | `uvicorn.run` substituído | Chamado com `host="127.0.0.1"`, `port=8000` |

**`tests/test_isolamento.py`**

| Função | Descrição | Asserções |
|---|---|---|
| `test_esteira_nao_importa_nimbus` | AST de todo `esteira/**/*.py` | Nenhum `import nimbus`/`from nimbus` |

**Cenário ponta a ponta (manual, com serviços no ar):**
1. `uv sync`.
2. `uv run nimbus-sistemas`, `uv run nimbus-diretorio` e `uv run esteira-api`.
3. `POST /admin/reset`.
4. `POST /pedidos` → `201`.
5. Ctrl+C na API, subir de novo.
6. `GET /pedidos/{id}` → mesmo objeto.

## Error Handling

| Situação | Comportamento |
|---|---|
| `GOOGLE_API_KEY` ou `MODELO_AGENTE` ausente/vazia | `esteira-api` não sobe; stderr `Variável obrigatória ausente: <nome>`; código 1 |
| Banco não pode ser criado em `ESTEIRA_DB` | `esteira-api` não sobe; stderr `Não foi possível criar o banco em <caminho>: <erro>`; código 1 |
| JSON malformado ou sem `texto` | `422` com descrição do campo; nenhum pedido criado |
| Pedido inexistente | `404 {"detail": "pedido não encontrado"}` |
| Resposta a pendência inexistente | `409 {"detail": "não existe pendência com esse id nesse pedido"}`; nada muda |
| Exceção durante a execução do pedido | Pedido `falhou`; etapa `pedido_falhou` com `motivo`; resposta com o objeto de 5 campos |
| Exceção fora da execução | `500 {"detail": "erro interno"}`, nunca sem corpo |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD | Destino nesta spec |
|---|---|
| Provides | Seção 1 (contratos de saída), seção 4 |
| Capabilities | Seções 3, 4, 5 e 6 |
| Experience | Seção 2 (fluxo), seção 7 (cenário ponta a ponta) |
| Error Handling | Seção Error Handling, seção 5 (erros) |
| Entrevista | Seção 3 (decisões): gates + CI, versão do ADK e arquivo único, `esteira-api`, `.env`, desenho de execução |
