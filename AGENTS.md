# AGENTS.md — Esteira de acessos da Nimbus

Regras carregadas em toda conversa. Leia tudo antes de mexer em qualquer arquivo.
Responda e documente **em português**.

## 1. O que estamos construindo

Uma API em Python com Google ADK 2 que recebe pedidos de **admissão** e
**desligamento** em texto livre e os transforma em exatamente os acessos da
política, criados uma única vez nos quatro sistemas da Nimbus (e-mail, GitHub,
chat, nuvem), com aprovação do gestor para o que é sensível.

> Filosofia: **o modelo lê o pedido, a política decide o acesso e o código
> garante que ele aconteça uma vez só.**

## 2. Fontes de verdade e precedência

1. Pedido explícito do usuário na conversa.
2. `DESAFIO.md` — enunciado oficial, contrato da API, fluxo do avaliador
   (passos 1–12) e critérios de aceite. **É a régua da correção.**
   (`README.md` hoje é uma cópia do enunciado e será substituído na entrega.)
3. `docs/PRD.md` → `docs/F<ID>-<nome>/contract.md` → `spec.md` → `plan.md`.
4. Este arquivo.

`docs/prd_progress.json` guarda o ciclo de vida das features;
`docs/F<ID>-<nome>/implementation-progress.md` é o diário auditável.
Se algo aqui conflitar com o `DESAFIO.md`, vale o `DESAFIO.md` — reporte o conflito.

## 3. Stack obrigatória

| Item | Escolha |
|---|---|
| Linguagem | Python ≥ 3.12 (`.python-version`) |
| Projeto / deps | `uv` — dependências **só** via `uv add`; versionar `pyproject.toml` e `uv.lock` |
| Agentes / workflow | `google-adk` série 2, **versão exata fixada** (`google-adk==2.x.y`, ≥ 2.2.0) |
| Modelo | Gemini via chave do Google AI Studio (`GOOGLE_API_KEY`); nome do modelo vem de variável de ambiente |
| API HTTP | FastAPI + uvicorn em `http://localhost:8000` |
| Diretório | Servidor MCP em `http://localhost:8765/mcp` (streamable HTTP), via `McpToolset`/cliente MCP |
| Sistemas | `httpx` assíncrono contra `http://localhost:8100` |
| Persistência | SQLite em `var/` (já ignorado no Git): sessões ADK (`DatabaseSessionService`), pedidos e trilha |
| Testes | `pytest` (+ `pytest-asyncio` se preciso) em `tests/` |

Antes de escrever código ADK, confirme a API na versão instalada (skills
`adk-agent-builder` e `adk-architecture`, docs oficiais ou o código em `.venv`).
Não invente nomes de classes: o ADK 2 mudou bastante em relação ao 1.x.

**Não use o `agents-cli`** (`google-agents-cli-workflow` e
`google-agents-cli-adk-code`): nada de `.agents-cli-spec.md`, scaffold, eval,
deploy ou publish. Essas skills servem só como referência de API e receitas;
o fluxo do projeto é o da seção 12 e a estrutura é a da seção 5.

## 4. Proibições (quebram a correção)

- **Não alterar** nada em `dados/`, `nimbus/` e `testes/`.
- **Não importar** nada de `nimbus/` no código da solução — é o mundo externo.
- **Não ler** `dados/diretorio.json`; o diretório é consultado **só pelo MCP**.
  (`dados/politica.json` deve ser lido direto, em código.)
- **Não deixar o modelo escolher, acrescentar ou remover acesso.**
- **Não versionar segredos**: `.env` fora do Git; `.env.example` só com nomes.
- Não "criar o duplicado e limpar depois": nenhuma chamada no `/admin/registro`
  pode ter efeito `duplicado`, nem durante o processo.
- Não mudar portas (8000 API, 8100 sistemas, 8765 diretório).
- Não declarar algo pronto sem rodar a verificação (`nimbus-verificar`,
  `/admin/registro`, `/admin/estado`) e ver o resultado.

## 5. Estrutura recomendada

O `plan.md` pode ajustar, mas mantenha a separação de responsabilidades:

```
esteira/                    # pacote da solução (nunca importa nimbus/)
  config.py                 # único lugar que lê variáveis de ambiente
  api/                      # FastAPI: rotas, schemas do contrato, mapeamento de erros
  agente/                   # LlmAgent extrator (output_schema) + instruções
  diretorio/                # cliente MCP: validar time/cargo/nível/colaborador
  politica.py               # cálculo determinístico dos acessos (puro, testável)
  email.py                  # regra do endereço (puro, testável)
  sistemas/                 # um cliente por sistema + política de retentativa
  workflow/                 # grafo ADK: nós, ramos paralelos, junção, RequestInput
  auditoria/                # plugin + gravação explícita da trilha
  persistencia/             # SQLite: pedidos, pendências, trilha
  app.py                    # composição: App, Runner, session service
tests/                      # testes da solução (NÃO usar testes/)
docs/                       # PRD, features, progresso
```

Se criar entry point em `[project.scripts]`, inclua o pacote no build
(`tool.uv.build-backend`) — hoje o build só conhece `nimbus`.

## 6. Regras de domínio (implementar em código, não em prompt)

- **Acessos da admissão** = `todos` + `por_time[time]` + `por_nivel[nivel]`,
  somando listas sem repetir. Sensível = item presente em `sensiveis` da
  mesma categoria (`times_github: infraestrutura`, `papeis_nuvem: deploy-producao`).
- **E-mail** = primeiro nome + `.` + último sobrenome, minúsculas, sem acentos
  (NFKD), `@nimbus.dev`. Ex.: "Carla Mendes" → `carla.mendes@nimbus.dev`.
- **Desligamento**: revoga tudo da pessoa nos quatro sistemas, inclusive
  sensíveis. Times do GitHub e canais = **união de todos** os que aparecem na
  política; papéis de nuvem = listar por e-mail e remover cada id. Nunca tocar
  em outra pessoa. A pessoa precisa existir no diretório (MCP).
- **Dado faltante ou inexistente** (time, cargo, nível, pessoa): pendência
  `dado_faltante` ao RH, **antes de criar qualquer coisa**; resposta inválida
  gera nova pergunta (nunca chute). O modelo extrai; **o código valida** no MCP.

## 7. As cinco garantias — como cumprir

1. **Política decide** — o agente devolve só `{tipo, pessoa, time, cargo, nivel}`
   via `output_schema`; um nó de código calcula a lista a partir de
   `dados/politica.json`.
2. **Nada sensível sem o gestor** — ramo de sensíveis pausa com `RequestInput`;
   ramos não sensíveis seguem (um nó pausado só pausa o próprio ramo). A
   pendência traz o gestor do time (via MCP) e os acessos sensíveis. Aprovou →
   cria; recusou → conclui sem eles e sem erro. Sobrevive a reinício da API
   (sessões persistidas). Responder pendência inexistente/já respondida → `409`
   sem efeito.
3. **Uma vez só** — estratégia por sistema:
   - **E-mail**: `POST`; `201` ou `409` = sucesso.
   - **GitHub**: `PUT` é idempotente; repetir à vontade. `DELETE` sempre `204`.
   - **Chat**: sempre enviar `Idempotency-Key` **determinística**
     (ex.: `pedido_id:canal:email`), a mesma em toda tentativa.
   - **Nuvem**: sem chave. Antes de cada `POST` (e obrigatoriamente após
     `504`/timeout), consultar `GET /nuvem/papeis?email=` e só criar se o papel
     não existir. Remoção: listar e `DELETE` por id; `404` = já removido.
   - `503` = nada foi feito → repetir. `504` ou timeout = **resultado
     desconhecido** → reconciliar (consultar) antes de repetir. Consultas não
     sofrem falhas. Backoff com limite generoso: o fluxo **insiste até concluir**.
   - Modo `lento`: timeout do `httpx` não pode ser curto; timeout = resultado
     desconhecido.
4. **Paralelo** — os quatro sistemas em ramos paralelos do grafo, com nó de
   junção; pedido só conclui quando todos terminam. Conferir em
   `/admin/registro` que intervalos de sistemas diferentes se sobrepõem
   (cada escrita leva ~800 ms).
5. **Desligamento sem sobra** — mesmo grafo paralelo, revogações idempotentes
   (`404` = ok), retentativa até concluir; verificar com `--desligado`.

## 8. Trilha de auditoria

Persistida e consultável em `GET /pedidos/{id}/trilha` (lista ordenada com
`horario`, `etapa`, `detalhe`), sobrevivendo a reinício. Deve conter: pedido
estruturado extraído, perguntas ao RH e respostas, decisão do gestor, cada
chamada aos sistemas com status/resultado (inclusive tentativas falhas).
A saída do agente **não chega ao plugin como saída de nó**: grave o pedido
extraído explicitamente, não dependa só do plugin.

## 9. Contrato da API (resumo — detalhes no `DESAFIO.md`)

| Rota | Sucesso | Erros |
|---|---|---|
| `POST /pedidos` `{"texto"}` | `201` | — |
| `POST /pedidos/{id}/respostas` `{"pendencia_id","resposta"}` | `200` | `404` pedido, `409` pendência |
| `GET /pedidos/{id}` | `200` | `404` |
| `GET /pedidos/{id}/trilha` | `200` | `404` |

As três primeiras devolvem sempre o mesmo objeto com cinco campos:
`pedido_id`, `situacao` (`aguardando_resposta|concluido|falhou`), `pendencia`
(`null` ou `{id, tipo: dado_faltante|aprovacao, mensagem, ...}` — aprovação
inclui gestor e acessos sensíveis), `pedido`, `acessos {criados, revogados}`.
Resposta de aprovação: `{"aprovado": true|false}`; de dado: `{"texto": "..."}`.
A chamada só devolve quando o pedido conclui ou pausa esperando humano.
**Não renomear campos, caminhos nem status.**

## 10. Modelo e cota

- Só o agente extrator chama o LLM; todo o resto é código. Nada de LLM em laço
  de retentativa.
- Modelo configurável por env (ex.: `MODELO_AGENTE`). Use um modelo para
  desenvolver e outro para validar o fluxo do avaliador (cota diária por modelo).
- Modelos menores trocam cargo/nível e às vezes devolvem vazio após tool call:
  valide a saída em código e trate resposta vazia.

## 11. Como rodar (desenvolvimento)

Três terminais, sempre a partir da raiz do projeto:

```
uv sync
uv run nimbus-sistemas     # http://localhost:8100
uv run nimbus-diretorio    # http://localhost:8765/mcp
<comando da API>           # http://localhost:8000 — documentar no README
```

Verificação: `curl -X POST localhost:8100/admin/reset`,
`uv run nimbus-verificar --pessoa <email> --time <t> --cargo <c> --nivel <n>`
(`--sem-sensiveis`, `--desligado`), `GET /admin/registro`, `GET /admin/estado?email=`.
Testes da solução: `uv run pytest tests`. Ambiente de dev é Windows: prefira
comandos portáveis e caminhos com `pathlib`.

## 12. Fluxo de trabalho: PRD → SPEC → IMPLEMENT

| Fase | Skill | Saída |
|---|---|---|
| PRD | `prd-writer` (apoio: `spec-driven-development`) | `docs/PRD.md` com features, dependências e ACs do `DESAFIO.md` |
| Spec | `spec-writer` | `docs/F<ID>-<nome>/{spec,plan,contract}.md` |
| Implementação | `implement-feature` + `tdd` | código + testes, um commit por step do plan |
| Verificação | `evaluator` (contexto separado) → `fix-runner` | `eval-report-<ts>.md`; ou tudo via `implement-and-evaluate` |
| Qualidade | `code-simplifier`, `code-review`, `systematic-debugging`, `verification-before-completion` | — |
| Git | `git-workflow-and-versioning` | branch, commits, PR |

Skills de tecnologia, acionadas conforme o assunto:

| Assunto | Skill |
|---|---|
| Agentes, workflow em grafo, ramos paralelos, RequestInput, plugins | `adk-agent-builder` |
| Runtime ADK: checkpoint e retomada, eventos, Runner | `adk-architecture` |
| Agente se comportando mal: sessões, eventos, chamadas de tool | `adk-debug` |
| Referência de API e receitas ADK (sem `agents-cli`, ver seção 3) | `google-agents-cli-adk-code`, `google-agents-cli-workflow` |
| API HTTP | `fastapi` |
| Dependências e comandos | `uv`, `ruff` |
| Retentativa, backoff, chaves de idempotência | `api-idempotency-retry` |
| asyncio, concorrência, testes Python | `async-python-patterns`, `python-testing-patterns` |

A origem de cada skill instalada está em `.claude/skills/SOURCES.md`.

Regras:

- Não implemente feature sem `spec.md`, `plan.md` e `contract.md`.
- TDD para lógica determinística (política, e-mail, idempotência por sistema,
  retentativa, mapeamento do contrato). O fluxo ponta a ponta é validado pelo
  roteiro do avaliador com os serviços no ar.
- Foundation e features dependentes são seriadas; paralelize só o independente.
- O `evaluator` roda em contexto diferente do implementador.
- Atualize `docs/prd_progress.json` e o `implementation-progress.md` a cada slice.

## 13. Git

- Conventional Commits: `<type>(F<ID>): <ação curta>`; commits pequenos e verdes.
- Trabalhe em `feature/*` ou `fix/*` e integre na `main` por PR; a entrega final
  fica toda na `main` do fork.
- `origin` é o fork (`rfaguiar/mba-ia-desafio-esteira-de-acessos`), cujo pai é
  `devfullcycle/mba-ia-desafio-esteira-de-acessos`. **Nunca** dê push, abra PR
  ou issue no repositório original `devfullcycle/...`.
- **Regra de PR:** todo PR vai para a branch `main` **do fork**. Num fork, o
  `gh` usa o repositório pai como padrão, então **sempre** passe o repositório
  e a base de forma explícita:

  ```
  gh pr create --repo rfaguiar/mba-ia-desafio-esteira-de-acessos --base main --head <branch> ...
  ```

  Vale também para `gh pr view|merge|list` e `gh issue`. Antes de criar, confira
  com `gh repo view --json nameWithOwner,isFork,parent` (o alvo é o
  `nameWithOwner` do `origin`, nunca o `parent`). Depois de criar, confira que a
  URL devolvida começa com `https://github.com/rfaguiar/`.
- Sem `--no-verify`, sem amend para esconder correção, sem `.env` no commit.

## 14. Entrega (checklist)

- `README.md` substitui o enunciado, com as seções **Arquitetura**,
  **Garantias** (arquivo + trecho real para cada uma das cinco e por que não
  depende do modelo) e **Como rodar** (pré-requisitos, variáveis do `.env`,
  comandos dos serviços e da API).
- Limitações do ADK encontradas: documentar no README o problema e o contorno,
  sem abandonar a garantia.
- Antes de entregar: `git diff <base> -- dados nimbus testes` vazio, `google-adk`
  com versão exata, nenhum segredo versionado e os passos 1–12 do avaliador
  executados num clone limpo.
