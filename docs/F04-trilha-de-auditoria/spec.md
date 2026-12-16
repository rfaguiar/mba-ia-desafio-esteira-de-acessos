# Spec: Trilha de auditoria

**Complexidade:** simple

## 1. Visão técnica (Technical Overview)

**O quê.** Completar a trilha mínima da F01 (tabela `trilha`, `registrar_etapa`, `listar_trilha` e `GET /pedidos/{id}/trilha`) com o pacote `esteira/auditoria/`:

- `etapas.py`: o vocabulário fechado de etapas (`Etapa`, `StrEnum`), com as etapas de negócio do PRD e as do plugin;
- `gravador.py`: `GravadorTrilha`, o ponto único de gravação. Grava horário, etapa e detalhe JSON. **Nunca lança**: se gravar falhar, o erro vai para o log da aplicação e o pedido segue;
- `plugin.py`: `PluginTrilha(BasePlugin)`, registrado no `App` do ADK. Grava a saída de cada nó do workflow, cada chamada de ferramenta e os erros de execução;
- o horário passa a ser ISO 8601 no fuso local, com milissegundos (`2026-12-15T21:00:00.120-03:00`).

**Por quê.** A trilha é exigência do desafio (seção 7 e passo 11): cada pedido precisa explicar o pedido extraído, as perguntas e respostas, a decisão do gestor e cada chamada aos sistemas, e continuar disponível depois de reiniciar a API. A F05, a F06 e a F07 gravam as etapas de negócio explicitamente pelo `GravadorTrilha`, porque a saída do agente não chega ao plugin como saída de nó. O plugin cobre o caminho percorrido no grafo sem que cada nó precise lembrar de gravar.

**Escopo.**

**Incluído:**
- Saída para F05, F06 e F07 (Provides): `GravadorTrilha.registrar(pedido_id, etapa, detalhe)` e o vocabulário `Etapa`.
- `PluginTrilha` registrado em `criar_app_adk`.
- Troca das gravações do `ServicoPedidos` (F01) para o gravador tolerante a falhas.
- Horário com fuso local na persistência da trilha.
- `GET /pedidos/{id}/trilha`: `200` com a lista em ordem de gravação; `404` para pedido inexistente (comportamento da F01, agora coberto por contrato).

**Entrada (Consumes):** F01: registro persistente do pedido (`pedido_id`, chave estrangeira da tabela `trilha`), o arquivo SQLite em `var/` e o `App`/`Runner` do ADK.

**Excluído:**
- Gravar as etapas de negócio em si (`pedido_extraido`, `pergunta_rh`, `aprovacao_solicitada`, `chamada_sistema` etc.): quem grava é a F05/F06/F07, chamando o gravador.
- Converter as tentativas da F03 em `chamada_sistema`: adaptação feita na F06/F07.

## 2. Impacto na arquitetura (Architecture Impact)

**Componentes afetados:**
- `esteira/auditoria/__init__.py`, `etapas.py`, `gravador.py`, `plugin.py` (novos)
- `esteira/persistencia/trilha.py`, `esteira/persistencia/banco.py` (alterados: horário com fuso local)
- `esteira/workflow/executor.py` (alterado: usa o gravador)
- `esteira/workflow/grafo.py`, `esteira/app.py` (alterados: plugin no `App`)
- `tests/auditoria/` (novos), testes existentes ajustados ao novo formato de horário

```mermaid
graph TD
    API["GET /pedidos/{id}/trilha"] --> SVC["ServicoPedidos.trilha"]
    SVC --> LST["persistencia.trilha.listar_trilha"]
    EXE["ServicoPedidos (pedido_recebido, pedido_concluido, pedido_falhou)"] --> GRV["GravadorTrilha.registrar"]
    NOS["Nós da F05/F06/F07 (etapas de negócio)"] --> GRV
    RUN["Runner / App do ADK"] --> PLG["PluginTrilha"]
    PLG -->|"no_executado, ferramenta_chamada, erro_execucao"| GRV
    GRV --> REG["persistencia.trilha.registrar_etapa"]
    REG --> DB["var/esteira.db (tabela trilha)"]
    LST --> DB
    GRV -.->|"falha: logging, nunca lança"| LOG["log da aplicação"]
```

## 3. Decisões técnicas (Technical Decisions)

| Decisão | Abordagem escolhida | Alternativa considerada | Trade-off |
|---|---|---|---|
| Escopo do plugin | `on_event_callback`: evento com `output` não nulo → `no_executado {no, saida}`; `after_tool_callback` → `ferramenta_chamada {ferramenta, argumentos, resultado}`; `on_run_error_callback` → `erro_execucao {erro}` | Só erros; tudo pelo plugin | Caminho no grafo visível; as etapas de negócio continuam explícitas, sem depender do formato interno dos nós |
| Identificação do pedido no plugin | `invocation_context.session.id` (= `pedido_id`, convenção da F01) | Estado da sessão | Sem estado extra; vale para qualquer nó |
| Nome do nó | `event.node_info.path` quando preenchido, senão `event.author` | Só `author` | Distingue nós dentro de sub-grafos e ramos |
| Tamanho do detalhe no plugin | `saida`, `argumentos` e `resultado` serializados e cortados em 2.000 caracteres (com `…` no fim) | Gravar inteiro | Trilha legível; as etapas explícitas guardam o que importa inteiro |
| Plugin não interfere | Todos os callbacks devolvem `None` | — | O plugin observa; nunca altera eventos, chamadas ou erros |
| Falha ao gravar | `GravadorTrilha.registrar` captura `Exception`, faz `logging.getLogger("esteira.auditoria").exception(...)` com pedido e etapa, e retorna | Propagar | Requisito do PRD: a gravação nunca interrompe o pedido |
| Vocabulário | `Etapa(StrEnum)` com as 12 etapas do PRD + `no_executado`, `ferramenta_chamada`, `erro_execucao`; `registrar` recebe `Etapa` | `str` livre | Nomes estáveis para F05–F07 e para o README |
| Horário | `datetime.now().astimezone().isoformat(timespec="milliseconds")`, gravado por `registrar_etapa` | Manter UTC | Igual ao exemplo do PRD e às tentativas da F03 |
| Ordem | `ORDER BY id` (ordem de gravação), como na F01 | `ORDER BY horario` | Estável mesmo com horários iguais em ramos paralelos |
| Gravação síncrona | `sqlite3` curto em WAL, chamado direto dos nós assíncronos | `asyncio.to_thread` | Escrita de < 1 ms; um pedido por vez no avaliador |
| Serialização | `json.dumps(detalhe, ensure_ascii=False, default=str)` (já na F01) | Pydantic | Aceita `datetime`, `Path`, dataclasses com `as_dict` chamado por quem grava |

**Premissas (assumptions):**
- Decididas na entrevista: plugin com nós, ferramentas e erros; horário no fuso local com milissegundos; gates iguais aos da F02/F03.
- Decisões do spec-writer: pacote `esteira/auditoria/` (estrutura do `AGENTS.md`); `Etapa` como vocabulário fechado; corte em 2.000 caracteres; gravação síncrona.
- A assinatura dos callbacks foi conferida em `.venv/Lib/site-packages/google/adk/plugins/base_plugin.py` (`google-adk` 2.16.1): todos `async` e só com argumentos nomeados; `on_event_callback(*, invocation_context, event)`; `after_tool_callback(*, tool, tool_args, tool_context, result)`; `on_run_error_callback`, que deve ser conferido no código instalado antes do uso.
- Referências: skill `adk-agent-builder`, `references/callbacks-and-plugins.md` (plugins no `App`, contrato "devolver `None`"); skill `adk-architecture`, `references/architecture-runner-roles.md` (eventos do Runner).
- Linhas antigas da trilha, gravadas em UTC pela F01, continuam válidas: também são ISO 8601 com fuso.

## 4. Visão dos componentes (Component Overview)

**Backend:**

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `esteira/auditoria/__init__.py` | Novo | API pública | Reexporta `Etapa`, `GravadorTrilha`, `PluginTrilha` |
| `esteira/auditoria/etapas.py` | Novo | Vocabulário | `Etapa(StrEnum)` com as 15 etapas |
| `esteira/auditoria/gravador.py` | Novo | Gravação tolerante | `GravadorTrilha(caminho_banco)`: `registrar(pedido_id, etapa, detalhe=None)`, `listar(pedido_id)` |
| `esteira/auditoria/plugin.py` | Novo | Plugin ADK | `PluginTrilha(gravador)`; `resumir(valor, limite=2000)`; os três callbacks |
| `esteira/persistencia/banco.py` | Alterado | Horário | `agora_local()` substitui `agora_utc()` na trilha |
| `esteira/persistencia/trilha.py` | Alterado | Horário | `registrar_etapa` grava `agora_local()` |
| `esteira/workflow/executor.py` | Alterado | Uso do gravador | `ServicoPedidos` recebe `GravadorTrilha`; `pedido_recebido`, `pedido_concluido` e `pedido_falhou` passam por ele |
| `esteira/workflow/grafo.py` | Alterado | Plugin | `criar_app_adk(workflow=None, plugins=())` repassa ao `App` |
| `esteira/app.py` | Alterado | Composição | Cria um `GravadorTrilha`, o passa ao `ServicoPedidos` e registra `PluginTrilha` no `App` |

**Testes:**

| Arquivo | Novo/Alterado | Propósito |
|---|---|---|
| `tests/auditoria/__init__.py` | Novo | Pacote |
| `tests/auditoria/test_gravador.py` | Novo | Gravação, ordem, horário, tolerância a falha |
| `tests/auditoria/test_plugin.py` | Novo | Callbacks com eventos e contexto falsos; workflow real com o nó provisório |
| `tests/test_api_contrato.py`, `tests/test_persistencia.py` | Alterados | Formato de horário com fuso local; etapa `no_executado` na trilha do pedido provisório |

## 5. Contratos da API (API Contracts)

**Endpoint: consultar a trilha** (já existente desde a F01; contrato do `DESAFIO.md`)

- **Método:** GET
- **Caminho:** `/pedidos/{pedido_id}/trilha`
- **Autenticação:** nenhuma

**Resposta (200):** lista JSON em ordem de gravação.

| Campo | Tipo | Descrição |
|---|---|---|
| `[].horario` | `string` | ISO 8601 com fuso e milissegundos |
| `[].etapa` | `string` | Um valor de `Etapa` |
| `[].detalhe` | `object` | Detalhe estruturado da etapa |

**Exemplo** (pedido com o nó provisório da F01):

```json
[
  {"horario": "2026-12-15T21:00:00.120-03:00", "etapa": "pedido_recebido", "detalhe": {"texto": "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."}},
  {"horario": "2026-12-15T21:00:00.180-03:00", "etapa": "no_executado", "detalhe": {"no": "no_provisorio", "saida": "{'situacao': 'falhou', 'motivo': 'processamento ainda não implementado'}"}},
  {"horario": "2026-12-15T21:00:00.190-03:00", "etapa": "pedido_falhou", "detalhe": {"motivo": "processamento ainda não implementado"}}
]
```

**Erros:**

| Situação | HTTP | Corpo |
|---|---|---|
| Pedido inexistente | 404 | `{"detail": "..."}` |

**Vocabulário `Etapa` e detalhe esperado** (quem grava entre parênteses):

| Etapa | Detalhe | Gravada por |
|---|---|---|
| `pedido_recebido` | `{texto}` | F01/F04 (executor) |
| `pedido_extraido` | `{tipo, pessoa, time, cargo, nivel}` | F05 |
| `consulta_diretorio` | `{ferramenta, argumentos, resultado}` | F05 |
| `pergunta_rh` | `{pendencia_id, mensagem}` | F05 |
| `resposta_rh` | `{pendencia_id, texto}` | F05 |
| `acessos_calculados` | `{nao_sensiveis, sensiveis}` | F06 |
| `aprovacao_solicitada` | `{pendencia_id, gestor, acessos}` | F06 |
| `decisao_gestor` | `{pendencia_id, aprovado}` | F06 |
| `chamada_sistema` | `{sistema, operacao, recurso, numero, status, erro, decisao, inicio, fim}` | F06/F07 |
| `acesso_concluido` | `{sistema, recurso, resultado}` | F06/F07 |
| `pedido_concluido` | `{}` | F01/F04 (executor) |
| `pedido_falhou` | `{motivo}` | F01/F04 (executor) |
| `no_executado` | `{no, saida}` | plugin |
| `ferramenta_chamada` | `{ferramenta, argumentos, resultado}` | plugin |
| `erro_execucao` | `{erro}` | plugin |

## 6. Modelo de dados (Data Model)

Sem mudança de schema: a tabela `trilha` da F01 (`id` autoincremento, `pedido_id` com FK para `pedidos`, `horario`, `etapa`, `detalhe` JSON, índice `ix_trilha_pedido(pedido_id, id)`) já atende. Muda só o formato do valor gravado em `horario`.

## 7. Estratégia de testes (Testing Strategy)

TDD no gravador e no plugin.

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/auditoria/test_gravador.py` | Unitário | `gravador.py`, `persistencia/trilha.py` |
| `tests/auditoria/test_plugin.py` | Unitário + integração com o Runner | `plugin.py`, `grafo.py` |
| `tests/test_api_contrato.py` | Integração (TestClient) | rota da trilha |

**`test_gravador.py`:**

| Função | Descrição | Asserções |
|---|---|---|
| `test_registrar_e_listar_em_ordem` | 3 etapas | `listar` devolve as 3 na ordem de gravação |
| `test_horario_com_fuso_local` | 1 etapa | `horario` casa com ISO 8601 com offset e milissegundos; offset igual ao local |
| `test_detalhe_padrao_e_objeto_vazio` | `detalhe=None` | `detalhe == {}` |
| `test_detalhe_nao_serializavel_vira_texto` | `datetime` no detalhe | Grava sem erro |
| `test_falha_ao_gravar_nao_lanca` | Banco num caminho inválido | Não lança; `caplog` tem registro `ERROR` com o pedido e a etapa |
| `test_pedido_inexistente_nao_lanca` | FK violada | Não lança; log de erro |
| `test_gravacoes_concorrentes_preservam_todas` | 50 gravações via `asyncio.gather` + `to_thread` | 50 itens, todos do pedido |
| `test_etapas_do_prd_existem` | Vocabulário | Os 15 valores esperados |

**`test_plugin.py`:**

| Função | Descrição | Asserções |
|---|---|---|
| `test_evento_com_saida_grava_no_executado` | Evento falso com `output` e `node_info.path` | Etapa `no_executado` com `no` e `saida` |
| `test_evento_sem_saida_nao_grava` | Evento sem `output` | Nada gravado |
| `test_saida_grande_e_cortada` | `output` com 10.000 caracteres | `saida` com até 2.001 caracteres e terminando em `…` |
| `test_ferramenta_grava_ferramenta_chamada` | `after_tool_callback` | Etapa com nome, argumentos e resultado |
| `test_erro_de_execucao_grava` | `on_run_error_callback` | Etapa `erro_execucao` |
| `test_callbacks_devolvem_none` | Todos | Retorno `None` |
| `test_plugin_com_runner_real_registra_no_provisorio` | `ServicoPedidos` com o workflow provisório | Trilha: `pedido_recebido`, `no_executado` (`no` contém `no_provisorio`), `pedido_falhou` |

## Error Handling

| Situação | Comportamento |
|---|---|
| Banco indisponível, disco cheio ou FK violada ao gravar | `GravadorTrilha.registrar` loga a exceção (`esteira.auditoria`, nível `ERROR`, com `pedido_id` e `etapa`) e retorna; o pedido segue |
| Detalhe com objeto não serializável | `default=str` converte para texto |
| Exceção dentro de um callback do plugin | Capturada no próprio callback, logada; o callback devolve `None` |
| Trilha de pedido inexistente | `404` com `{"detail": ...}` (F01) |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD (F04) | Onde está nesta spec |
|---|---|
| Consumes | Seção 1 (Entrada) e seção 6 |
| Provides | Seção 4 (`GravadorTrilha`, `Etapa`) e seção 5 (vocabulário) |
| Capabilities | Seções 3 e 5 |
| Experience | Seção 5 (exemplo de resposta) |
