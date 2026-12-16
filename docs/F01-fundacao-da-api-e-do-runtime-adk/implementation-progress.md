# Progresso da implementação: F01, Fundação da API e do runtime ADK

Branch: `feature/F01-fundacao-da-api-e-do-runtime-adk`. ADK instalado: `google-adk[db]==2.16.1`.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Dependências e build | `64d71e4` build(F01): adiciona google-adk 2.16.1 e inclui esteira no build | feito |
| 2 | Ruff, pytest assíncrono e `.env.example` | `f6ecc72` chore(F01): configura ruff, pytest assíncrono e .env.example | feito |
| 3 | Workflow de quality gates | `031ee05` ci(F01): roda os quality gates em PR e push na main | feito |
| 4 | Configuração centralizada | `81c63ec` feat(F01): centraliza a configuração em esteira/config.py | feito |
| 5 | Banco e schema | `d68aa42` feat(F01): persiste pedidos e trilha em SQLite | feito (junto com a 6) |
| 6 | Registro do pedido e trilha mínima | `d68aa42` (mesmo commit da etapa 5) | feito |
| 7 | Grafo provisório e App | `26d2208` feat(F01): cria o workflow ADK provisório e o App retomável | feito |
| 8 | Runner e executor de pedidos | `b69e6bb` feat(F01): executa pedidos no Runner ADK com sessões persistidas | feito |
| 9 | Schemas e mapeamento de erros | `dd54ed1` feat(F01): define schemas do contrato e mapeamento de erros | feito |
| 10 | Rotas do contrato | `caf5b92` feat(F01): expõe as quatro rotas do contrato | feito (inclui `criar_api`) |
| 11 | Composição e entry point | `8969003` feat(F01): adiciona o entry point esteira-api | feito |
| 12 | Atualização do progresso | este arquivo e `docs/prd_progress.json` | feito |

## API do ADK confirmada na versão instalada (2.16.1)

- `Runner(app=..., session_service=...)`: só argumentos nomeados; exatamente um de `app`, `agent` ou `node`.
- `DatabaseSessionService(db_url="sqlite+aiosqlite:///<caminho absoluto>")`: cria as próprias tabelas no mesmo arquivo de `pedidos` e `trilha`.
- `google.adk.apps.App` e `google.adk.apps.ResumabilityConfig(is_resumable=True)`.
- `google.adk.Workflow(name=..., edges=[("START", fn)])`.
- O valor devolvido por um nó de função aparece em `event.output`. Os demais eventos do workflow trazem `output=None`.
- Um nó que devolve `google.adk.events.RequestInput` gera um evento com a chamada de função `adk_request_input`. Os argumentos dela são `interruptId`, `payload`, `message` e `response_schema`, e o id dela vai para `event.long_running_tool_ids`. A constante interna é `REQUEST_INPUT_FUNCTION_CALL_NAME` em `google/adk/utils/_function_call_names.py`.
- Uma exceção dentro de um nó propaga para fora de `runner.run_async`. O executor captura e converte em `falhou`.

## Desvios em relação à spec e ao plano

- As etapas 5 e 6 saíram num único commit, porque o teste de idempotência do schema usa o repositório de pedidos.
- `criar_api` entrou na etapa 10, e não na 11, para que as rotas fossem testadas pela API completa. A etapa 11 ficou com `main`.
- `ServicoPedidos.responder`, quando o id bate com uma pendência aberta, lança `NotImplementedError`, que vira `500`. Na F01 a API nunca abre pendência, e a retomada chega na F05.
- O executor grava a etapa `pedido_concluido` quando a saída final do workflow é `concluido`. Esse caminho só é usado a partir da F05.
- No `main`, o stderr é reconfigurado para UTF-8 antes de escrever o erro. No Windows, o stderr redirecionado usa cp1252 e a mensagem "Variável obrigatória ausente" sairia com acentos quebrados para quem lê em UTF-8.
- Testes extras, além dos listados na spec: atualização parcial do registro, pendência com campos extras, handlers isolados, `test_post_texto_com_tipo_errado_422` e `test_responder_sem_pendencia_id_422`, que cobrem API-ABRIR-04 e API-RESPONDER-03.

## Verificação

- `uv run pytest tests`: 47 testes passaram. `uv run pytest` (os `testes/` do repositório base) continua com 10 passando.
- `uv run ruff check esteira tests` e `uv run ruff format --check esteira tests`: sem apontamentos.
- `uv lock --check`: ok.
- `git grep -nE "^\s*(import nimbus|from nimbus)" -- esteira tests`: vazio.
- `git diff --exit-code origin/main -- dados nimbus testes`: vazio.
- Execução manual de `uv run esteira-api` com `ESTEIRA_ENV_FILE` apontando para um arquivo temporário com valores falsos:
  - o log mostra `Uvicorn running on http://127.0.0.1:8000`;
  - `POST /pedidos` devolve `201` com os 5 campos e `situacao: "falhou"`;
  - `GET /pedidos/inexistente` devolve `404` em JSON;
  - um JSON malformado devolve `422`;
  - a API foi parada e subida de novo, e o mesmo pedido e a mesma trilha voltaram iguais.
- Com `sem-chave.env` e com `sem-modelo.env`, o processo sai com código 1 e cita a variável ausente no stderr (UTF-8).

## Pendências para o avaliador

- O Ctrl+C sem traceback (CLI-SUBIR-01) não foi exercitado: o processo foi encerrado à força pelo PID, porque não dá para mandar SIGINT a um processo em segundo plano neste ambiente.
- O `.env` real da raiz, com `GOOGLE_API_KEY` e `MODELO_AGENTE`, precisa ser criado por quem roda. Ele não é versionado, e o `.env.example` lista as variáveis.
- E2E-SUBIR-01 e E2E-SUBIR-02 dependem de `nimbus-sistemas` e `nimbus-diretorio` no ar. O processamento provisório não chama os sistemas.

## Situação final

- Avaliação: clean (22/22 itens, 9/9 ACs), em `eval-report-2026-12-15T22-32-17Z.md`.
- As pendências acima foram resolvidas na avaliação:
  - o Ctrl+C sem traceback (CLI-SUBIR-01) foi exercitado com interrupção real de console (`CTRL_BREAK_EVENT`), e a API encerrou sem traceback;
  - os itens E2E rodaram com `nimbus-sistemas` e `nimbus-diretorio` no ar.
- PR: [#3](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/3), com merge na `main` do fork (commit `3d86f98`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature marcados na seção 9 do `docs/PRD.md`.
