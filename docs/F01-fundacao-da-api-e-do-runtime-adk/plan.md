# Plano de implementação: Fundação da API e do runtime ADK

**Pré-requisitos:**
- Python 3.12 (`.python-version`) e uv ≥ 0.13; Git; `gh` autenticado no fork.
- Dependências novas, só via `uv add`:
  - `google-adk[db]==2.16.1`, com versão exata;
  - `python-dotenv`;
  - em dev: `ruff` e `pytest-asyncio`.
- Variáveis: `GOOGLE_API_KEY` e `MODELO_AGENTE` (modelo de desenvolvimento) no `.env`. Opcionais, com padrão: `NIMBUS_SISTEMAS_URL`, `NIMBUS_DIRETORIO_URL`, `ESTEIRA_DB`, `ESTEIRA_ENV_FILE`.
- Para o cenário ponta a ponta: `uv run nimbus-sistemas` e `uv run nimbus-diretorio` no ar, e `POST /admin/reset` antes de cada cenário.

**Referências ADK consultadas:**
- skill `adk-agent-builder` (verificada contra `google-adk` 2.14.0):
  - `references/import-paths.md`: `Workflow`, `App`, `ResumabilityConfig`, `Runner`, `DatabaseSessionService` e `RequestInput`;
  - `references/getting-started.md`: `Workflow(edges=[("START", fn)])`;
  - `references/human-in-the-loop.md`: evento `adk_request_input` e `App` retomável;
  - `references/session-and-state.md`: o extra `db` do `DatabaseSessionService` e a exigência de estado serializável.
- skill `adk-architecture`:
  - `references/interface-runner.md`: `run_async(user_id, session_id, new_message, invocation_id)`.

Antes de usar cada símbolo, confirme a assinatura no código instalado em `.venv/Lib/site-packages/google/adk/`, porque a versão 2.16.1 é mais nova que a verificada.

**Onde ficam as garantias tocadas por esta feature:**

| Garantia / requisito | Arquivo | Função |
|---|---|---|
| G2: a pendência sobrevive ao reinício, porque as sessões persistem | `esteira/app.py` | `criar_runner` (`DatabaseSessionService` em `var/esteira.db` + `App` retomável em `esteira/workflow/grafo.py::criar_app_adk`) |
| Trilha persistida e consultável | `esteira/persistencia/trilha.py` | `registrar_etapa`, `listar_trilha` |
| O contrato da API, sem renomear campos | `esteira/api/schemas.py` | `RespostaPedido` |
| Erros do contrato (`404`/`409`/`422`, nunca `500` vazio) | `esteira/api/erros.py` | `registrar_handlers` |
| Variáveis só em um lugar | `esteira/config.py` | `carregar_config` |
| O pedido nunca quebra a API: exceção vira `falhou` | `esteira/workflow/executor.py` | `ServicoPedidos.executar_pedido` |

As garantias 1, 3, 4 e 5 não são implementadas aqui (F02, F03, F06 e F07).

---

### Etapa 1: Projeto e ferramentas

**1. Dependências e build** - Adicionar o ADK com versão exata e o extra de banco, o `python-dotenv` e as ferramentas de desenvolvimento com `uv add`. Incluir o pacote `esteira` no build e registrar o script `esteira-api`, criando o pacote vazio para que o `uv sync` funcione (ver spec, seção 3 e seção 4, "Projeto e CI").

**2. Configuração de lint, testes e variáveis** - Configurar o `ruff` e o modo assíncrono do `pytest` no manifesto. Versionar o `.env.example` com os nomes das variáveis e sem segredos.

**3. Workflow de quality gates** - Criar o workflow do GitHub Actions que, em todo PR para a `main` e em todo push nela, instala com o lock travado e roda lint, formatação, testes da solução, isolamento do `nimbus` e a checagem das pastas protegidas.

### Etapa 2: Configuração e persistência

**4. Configuração centralizada** - Implementar o carregamento da configuração a partir do `.env` (ou do arquivo indicado), com o ambiente do processo prevalecendo, os padrões dos endereços e do banco e o erro que nomeia a variável obrigatória ausente.

**5. Banco e schema** - Implementar a preparação do arquivo SQLite em `var/`: pasta, modo WAL e tabelas de pedidos e trilha, de forma idempotente, com erro claro quando o arquivo não pode ser criado.

**6. Registro do pedido e trilha mínima** - Implementar o repositório de pedidos (criar, obter e atualizar os cinco campos) e o registro e a listagem ordenada das etapas da trilha.

### Etapa 3: Runtime ADK

**7. Grafo provisório e App** - Criar o workflow com o nó provisório, que encerra o pedido em `falhou`, e o `App` retomável que o envolve, deixando o ponto de troca pronto para a F05 e a F06.

**8. Runner e executor de pedidos** - Montar o `Runner` com sessões persistidas no mesmo arquivo SQLite e implementar o serviço que grava o pedido, cria a sessão com o id do pedido, executa o workflow, reconhece a pausa ou a saída final e transforma qualquer exceção em `falhou`, com o motivo na trilha.

### Etapa 4: API HTTP

**9. Schemas e mapeamento de erros** - Definir os modelos de entrada e o objeto de resposta de cinco campos exatamente como no contrato, e os handlers que produzem `404`, `409`, `422` e o `500` com corpo.

**10. Rotas do contrato** - Expor as quatro rotas sobre o serviço de pedidos, devolvendo `201` na abertura e `200` nas demais, com a rota de respostas recusando com `409` enquanto não houver pendência aberta.

**11. Composição e entry point** - Montar a aplicação FastAPI com o ciclo de vida que prepara o banco e o serviço, e o `main` do `esteira-api`, que valida a configuração e o banco antes de subir o uvicorn em `127.0.0.1:8000`, saindo com código 1 e mensagem clara em caso de erro.

**12. Atualização do progresso** - Registrar o andamento em `docs/F01-fundacao-da-api-e-do-runtime-adk/implementation-progress.md` e o estado da F01 em `docs/prd_progress.json`.
