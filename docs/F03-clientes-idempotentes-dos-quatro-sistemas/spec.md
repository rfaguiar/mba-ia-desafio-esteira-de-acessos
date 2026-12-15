# Spec: Clientes idempotentes dos quatro sistemas

**Complexidade:** medium

## 1. Visão técnica (Technical Overview)

**O quê.** Criar o pacote `esteira/sistemas/`, com:

- um cliente `httpx` assíncrono por sistema da Nimbus (e-mail, GitHub, chat, nuvem), cada um com a estratégia própria de idempotência;
- uma política de retentativa comum:
  - `503` = nenhum efeito → repetir;
  - `504`, timeout ou erro de leitura = resultado desconhecido → reconciliar (consultar) antes de qualquer nova escrita;
  - backoff exponencial de 0,2 s a 2 s, no máximo 30 tentativas;
- os tipos `Tentativa` e `Desfecho`, com o registro de cada chamada (status ou timeout, horários e decisão);
- a fachada `Sistemas`, montada a partir do `Config` da F01 (`nimbus_sistemas_url`).

**Por quê.** É a Garantia 3 ("uma vez só") em código: nenhuma estratégia cria o repetido para limpar depois, e o efeito `duplicado` nunca aparece no `/admin/registro`. A F06 (admissão) e a F07 (desligamento) chamam estes clientes dentro dos ramos paralelos do workflow e gravam as tentativas na trilha. Nenhuma decisão aqui passa pelo modelo.

**Escopo.**

**Incluído:**
- Operações de criar, revogar e listar por sistema, com o `Desfecho` de cada uma (Provides para F06 e F07).
- Registro de cada tentativa: devolvido no `Desfecho` e avisado em tempo real ao callback opcional `ao_tentar` (Provides para F06 e F07).
- Política de retentativa com `sleep` injetável e parâmetros (`max_tentativas`, base, teto, timeout) ajustáveis na construção.
- Fachada `Sistemas.de_config(config)` com fechamento do `httpx.AsyncClient`.
- Testes unitários com `httpx.MockTransport`, sem serviços no ar.

**Entrada (Consumes):** F01, `Config.nimbus_sistemas_url`, lido só pelo `esteira/config.py`.

**Excluído:**
- Decidir quais acessos criar ou revogar (F02, chamada pela F06/F07).
- Paralelismo entre sistemas e junção (F06/F07): aqui as operações de um mesmo cliente são independentes e podem ser chamadas em paralelo por quem orquestra.
- Gravar a trilha (F04): a F03 só avisa o callback.
- Decidir a situação do pedido quando uma operação falha (F06/F07).

## 2. Impacto na arquitetura (Architecture Impact)

**Componentes afetados:**
- `esteira/sistemas/__init__.py`, `modelos.py`, `retentativa.py`, `email.py`, `github.py`, `chat.py`, `nuvem.py`, `fachada.py` (novos)
- `tests/sistemas/` (novos)

```mermaid
graph TD
    CFG["esteira/config.py (Config)"] --> FAC["Sistemas.de_config"]
    FAC --> HTTP["httpx.AsyncClient (timeout 30 s)"]
    FAC --> EM["ClienteEmail"]
    FAC --> GH["ClienteGithub"]
    FAC --> CH["ClienteChat"]
    FAC --> NV["ClienteNuvem"]
    EM --> RT["executar_com_retentativa"]
    GH --> RT
    CH --> RT
    NV --> RT
    RT --> HTTP
    RT -->|"Tentativa"| CB["ao_tentar (opcional)"]
    RT -->|"Desfecho"| F06["F06 / F07"]
    HTTP --> NIMBUS["nimbus-sistemas :8100"]
```

## 3. Decisões técnicas (Technical Decisions)

| Decisão | Abordagem escolhida | Alternativa considerada | Trade-off |
|---|---|---|---|
| Sinal de falha | Toda operação devolve `Desfecho`; `resultado="falhou"` com `motivo` quando esgota as tentativas ou recebe status inesperado. Nunca lança por falha de sistema | Lançar `FalhaNoSistema` | `asyncio.gather` simples nos ramos; as tentativas sempre chegam à trilha |
| Tentativas em tempo real | Callback opcional `ao_tentar(Tentativa) -> Awaitable[None]`; exceção no callback é logada (`logging`) e ignorada | Só no `Desfecho` final | A trilha vê um ramo que ainda insiste; a F03 não conhece a F04 |
| Chat | `GET /chat/canais/{canal}/membros` antes de cada POST; e-mail presente → `ja_existia` sem escrever. POST sempre com `Idempotency-Key: <pedido_id>:<canal>:<email>`, igual em todas as tentativas | Só a chave | Uma consulta extra (instantânea, sem falha simulada); fecha o `duplicado` de quem já estava no canal |
| Nuvem | `GET /nuvem/papeis?email=` antes de cada POST; papel presente → encerra sem POST | — | Regra do `AGENTS.md`, seção 7 |
| E-mail e GitHub | E-mail: `409` = `ja_existia`. GitHub: `PUT` idempotente, `ja_era_membro` define `criado` ou `ja_existia`; `DELETE` sempre `204` | Consultar antes de escrever | Os próprios sistemas são idempotentes na escrita |
| Reconciliação | Após `504`, timeout ou erro de leitura, a próxima iteração começa por uma consulta. Se o efeito já existe, encerra como `criado`/`removido` sem nova escrita; senão, escreve de novo | Repetir a escrita direto | Para a nuvem é obrigatório; nos outros evita chamadas de escrita desnecessárias no registro |
| Erros de transporte | `httpx.TimeoutException` e `httpx.ReadError`/`RemoteProtocolError` = desconhecido → reconciliar. `httpx.ConnectError` = nada enviado → repetir | Tratar todo erro como desconhecido | `ConnectError` não chega ao servidor |
| Status inesperado | Qualquer status fora da tabela da seção 5 (ex.: `422`) → `falhou` na hora, com status e corpo no motivo, sem repetir | Repetir | Erro do cliente não se resolve repetindo |
| Retentativa | `PoliticaRetentativa(max_tentativas=30, base_s=0.2, teto_s=2.0, timeout_s=30.0, dormir=asyncio.sleep)`; espera `min(base·2^(n−1), teto)`, sem jitter. Cada iteração (consulta ou escrita) que não conclui conta 1 para o limite | Jitter; valores por env | Previsível nos testes; o avaliador abre um pedido por vez; nada de env novo |
| Timeout | 30 s por chamada no `httpx.AsyncClient` (≥ 10 s do PRD), ajustável pela `PoliticaRetentativa` | 15 s | Folga para o modo `lento` |
| Tentativas e consultas | Consultas também viram `Tentativa`, com `decisao="consulta"` | Registrar só escritas | A trilha mostra a reconciliação que evitou o duplicado |
| Horários | ISO 8601 com fuso (`datetime.now().astimezone().isoformat(timespec="milliseconds")`) | UTC sem fuso | Mesmo formato da trilha da F01 |
| Testes | `httpx.MockTransport` com handlers de sequência em `tests/sistemas/`; `dormir` falso que só registra as esperas | `respx`; serviço real em subprocesso | Sem dependência nova; a CI continua sem serviços |

**Premissas (assumptions):**
- Interface decidida na entrevista: `Desfecho` com `falhou`, callback `ao_tentar`, chat com consulta prévia, `MockTransport`, 30 s sem jitter.
- Decisões do spec-writer: `ConnectError` → repetir; consultas registradas com `decisao="consulta"`; toda iteração conta para o limite de 30; reconciliação que encontra o efeito encerra como `criado` (ou `removido`) — e não `ja_existia`, porque o efeito foi desta operação.
- A F03 não usa o ADK; as skills `adk-agent-builder` e `adk-architecture` não se aplicam aqui. A integração com os nós do workflow fica na F06/F07.
- Convenções herdadas: `tests/` com `pytest-asyncio` (`asyncio_mode=auto`), sem seed; fixtures de arquivo não são necessárias.

## 4. Visão dos componentes (Component Overview)

**Backend:**

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `esteira/sistemas/__init__.py` | Novo | API pública | Reexporta `Sistemas`, `Desfecho`, `Tentativa`, `PoliticaRetentativa` |
| `esteira/sistemas/modelos.py` | Novo | Tipos | `Tentativa`, `Desfecho` (dataclasses `frozen`, `as_dict()`), literais `Resultado` e `Decisao`, `agora_iso()` |
| `esteira/sistemas/retentativa.py` | Novo | Garantia 3 (núcleo) | `PoliticaRetentativa`; `executar_com_retentativa(sistema, operacao, recurso, passo, politica, ao_tentar)`: laço, backoff, limite, classificação de transporte, avisos ao callback |
| `esteira/sistemas/email.py` | Novo | E-mail | `ClienteEmail.criar(email)`, `.remover(email)`, `.existe(email)` |
| `esteira/sistemas/github.py` | Novo | GitHub | `ClienteGithub.adicionar(time, email)`, `.remover(time, email)`, `.times_da_pessoa(email, times)` |
| `esteira/sistemas/chat.py` | Novo | Chat | `ClienteChat.adicionar(canal, email, pedido_id)`, `.remover(canal, email)`, `.canais_da_pessoa(email, canais)`; `chave_idempotencia(pedido_id, canal, email)` |
| `esteira/sistemas/nuvem.py` | Novo | Nuvem | `ClienteNuvem.atribuir(email, papel)`, `.listar(email)`, `.revogar(id_atribuicao, email)` |
| `esteira/sistemas/fachada.py` | Novo | Composição | `Sistemas(http, politica)` com `.email`, `.github`, `.chat`, `.nuvem`; `Sistemas.de_config(config, *, politica=None, transport=None)`; `aclose()` e uso como `async with` |

**Testes:**

| Arquivo | Novo/Alterado | Propósito |
|---|---|---|
| `tests/sistemas/__init__.py` | Novo | Pacote de testes |
| `tests/sistemas/conftest.py` | Novo | `SistemaFalso` (handler de `MockTransport` com fila de respostas por rota e registro das requisições), `dormir_falso`, fábrica de `Sistemas` |
| `tests/sistemas/test_retentativa.py` | Novo | Laço genérico |
| `tests/sistemas/test_email.py`, `test_github.py`, `test_chat.py`, `test_nuvem.py` | Novos | Estratégia de cada sistema |
| `tests/sistemas/test_fachada.py` | Novo | Composição a partir do `Config` |

## 5. Contratos de interface e de rede

### 5.1 Interface pública (consumida pela F06 e pela F07)

Todas as operações são `async` e aceitam `ao_tentar=None`.

| Operação | Desfechos possíveis (`resultado`) |
|---|---|
| `email.criar(email)` | `criado`, `ja_existia`, `falhou` |
| `email.remover(email)` | `removido`, `nao_encontrado`, `falhou` |
| `email.existe(email) -> bool` | — (consulta) |
| `github.adicionar(time, email)` | `criado`, `ja_existia`, `falhou` |
| `github.remover(time, email)` | `removido`, `falhou` |
| `github.times_da_pessoa(email, times) -> list[str]` | — |
| `chat.adicionar(canal, email, pedido_id)` | `criado`, `ja_existia`, `falhou` |
| `chat.remover(canal, email)` | `removido`, `nao_encontrado`, `falhou` |
| `chat.canais_da_pessoa(email, canais) -> list[str]` | — |
| `nuvem.atribuir(email, papel)` | `criado`, `ja_existia`, `falhou` |
| `nuvem.listar(email) -> list[dict]` | — (`[{id, email, papel}]`) |
| `nuvem.revogar(id_atribuicao, email)` | `removido`, `nao_encontrado`, `falhou` |

**`Desfecho`:** `sistema` (`email|github|chat|nuvem`), `recurso` (e-mail, time, canal, papel ou id), `resultado`, `tentativas: tuple[Tentativa, ...]`, `motivo: str | None`; propriedade `sucesso` (resultado ≠ `falhou`).

**`Tentativa`:** `sistema`, `operacao` (`criar_conta`, `remover_conta`, `listar_contas`, `adicionar_membro`, `remover_membro`, `listar_membros`, `atribuir_papel`, `listar_atribuicoes`, `remover_atribuicao`), `recurso`, `numero` (1..n), `status: int | None`, `erro: str | None` (`timeout`, `conexao`, `leitura`), `inicio`, `fim`, `decisao` (`sucesso`, `repetir`, `reconciliar`, `consulta`, `falhar`).

Exemplo de `Desfecho.as_dict()` (chat indisponível por 3 chamadas):

```json
{
  "sistema": "chat",
  "recurso": "geral",
  "resultado": "criado",
  "motivo": null,
  "tentativas": [
    {"numero": 1, "operacao": "listar_membros", "status": 200, "erro": null, "decisao": "consulta", "inicio": "2026-12-15T21:00:00.100-03:00", "fim": "2026-12-15T21:00:00.110-03:00"},
    {"numero": 2, "operacao": "adicionar_membro", "status": 503, "erro": null, "decisao": "repetir", "inicio": "...", "fim": "..."},
    {"numero": 3, "operacao": "listar_membros", "status": 200, "erro": null, "decisao": "consulta", "inicio": "...", "fim": "..."},
    {"numero": 4, "operacao": "adicionar_membro", "status": 503, "erro": null, "decisao": "repetir", "inicio": "...", "fim": "..."},
    {"numero": 5, "operacao": "listar_membros", "status": 200, "erro": null, "decisao": "consulta", "inicio": "...", "fim": "..."},
    {"numero": 6, "operacao": "adicionar_membro", "status": 503, "erro": null, "decisao": "repetir", "inicio": "...", "fim": "..."},
    {"numero": 7, "operacao": "listar_membros", "status": 200, "erro": null, "decisao": "consulta", "inicio": "...", "fim": "..."},
    {"numero": 8, "operacao": "adicionar_membro", "status": 201, "erro": null, "decisao": "sucesso", "inicio": "...", "fim": "..."}
  ]
}
```

(Cada objeto de tentativa também traz `sistema` e `recurso`; omitidos acima por brevidade.)

### 5.2 Tabela de decisão por sistema (contra `nimbus-sistemas`)

| Sistema / operação | Consulta antes | Escrita | Sucesso | Repetir | Reconciliar |
|---|---|---|---|---|---|
| E-mail criar | só após desconhecido: `GET /email/contas` (presente → `criado`) | `POST /email/contas {"email"}` | `201` → `criado`; `409` → `ja_existia` | `503`, conexão | `504`, timeout, leitura |
| E-mail remover | só após desconhecido: `GET /email/contas` (ausente → `removido`) | `DELETE /email/contas/{email}` | `204` → `removido`; `404` → `nao_encontrado` | idem | idem |
| GitHub adicionar | só após desconhecido: `GET /github/times/{time}/membros` (presente → `criado`) | `PUT /github/times/{time}/membros/{email}` | `200` + `ja_era_membro` | idem | idem |
| GitHub remover | só após desconhecido: mesmo `GET` (ausente → `removido`) | `DELETE /github/times/{time}/membros/{email}` | `204` → `removido` | idem | idem |
| Chat adicionar | **sempre**: `GET /chat/canais/{canal}/membros` (presente → `ja_existia` na 1ª consulta; `criado` após desconhecido) | `POST /chat/canais/{canal}/membros {"email"}` + `Idempotency-Key` | `201` → `criado`; `200` → `ja_existia` | idem | idem |
| Chat remover | só após desconhecido: mesmo `GET` (ausente → `removido`) | `DELETE /chat/canais/{canal}/membros/{email}` | `204` → `removido` | idem | idem |
| Nuvem atribuir | **sempre**: `GET /nuvem/papeis?email=` (papel presente → `ja_existia` na 1ª consulta; `criado` após desconhecido) | `POST /nuvem/papeis {"email","papel"}` | `201` → `criado` | idem | idem |
| Nuvem revogar | só após desconhecido: `GET /nuvem/papeis?email=` (id ausente → `removido`) | `DELETE /nuvem/papeis/{id}` | `204` → `removido`; `404` → `nao_encontrado` | idem | idem |

Uma consulta que falha (status ≠ 200 ou erro de transporte) conta como iteração e leva a repetir a consulta.

## 6. Modelo de dados (Data Model)

Sem tabela nova. Os tipos `Tentativa` e `Desfecho` (seção 5.1) são em memória; a persistência na trilha é da F06/F07 via F04.

## 7. Estratégia de testes (Testing Strategy)

TDD em todos os módulos. Sem rede: `httpx.MockTransport` com `SistemaFalso`, que responde por fila (`503`, `504`, `httpx.ReadTimeout`, `httpx.ConnectError`, status final) e guarda as requisições recebidas (método, caminho, cabeçalhos, corpo). O `dormir_falso` registra as esperas sem dormir.

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/sistemas/test_retentativa.py` | Unitário | `retentativa.py` |
| `tests/sistemas/test_email.py` | Unitário | `email.py` |
| `tests/sistemas/test_github.py` | Unitário | `github.py` |
| `tests/sistemas/test_chat.py` | Unitário | `chat.py` |
| `tests/sistemas/test_nuvem.py` | Unitário | `nuvem.py` |
| `tests/sistemas/test_fachada.py` | Unitário | `fachada.py` |

**`test_retentativa.py`:**

| Função | Descrição | Asserções |
|---|---|---|
| `test_backoff_exponencial_com_teto` | 6 × `503` e sucesso | Esperas `0.2, 0.4, 0.8, 1.6, 2.0, 2.0` |
| `test_limite_de_tentativas` | `503` sempre | `falhou`, 30 tentativas, motivo `limite de tentativas esgotado em email/<recurso>` |
| `test_status_inesperado_nao_repete` | `422` | `falhou`, 1 escrita, motivo cita `422` e o corpo |
| `test_timeout_vira_reconciliar` | `ReadTimeout` | `Tentativa.erro == "timeout"`, `decisao == "reconciliar"`, próxima chamada é consulta |
| `test_conexao_recusada_repete` | `ConnectError` | `decisao == "repetir"`, próxima chamada é escrita |
| `test_callback_recebe_cada_tentativa_em_ordem` | `503`, `201` | Callback chamado com `numero` 1..n |
| `test_erro_no_callback_nao_interrompe` | Callback lança | Desfecho de sucesso; erro logado |
| `test_horarios_com_fuso` | Qualquer | `inicio` ≤ `fim`, ambos ISO 8601 com offset |

**`test_email.py`:** `test_criar_201_criado`, `test_criar_409_ja_existia`, `test_criar_503_repete_e_conclui`, `test_criar_504_reconcilia_e_nao_repete_post` (consulta encontra a conta → `criado`, 1 POST só), `test_criar_504_reconcilia_e_repete_quando_ausente`, `test_remover_204`, `test_remover_404_nao_encontrado`, `test_remover_503_duas_vezes_conclui` (3 escritas, status `503, 503, 204`).

**`test_github.py`:** `test_adicionar_novo_criado`, `test_adicionar_ja_membro_ja_existia`, `test_remover_204_removido`, `test_remover_timeout_reconcilia`, `test_times_da_pessoa_filtra_pelos_membros`.

**`test_chat.py`:** `test_chave_deterministica` (`pedido:canal:email`), `test_mesma_chave_em_todas_as_tentativas`, `test_consulta_antes_e_presente_nao_escreve` (`ja_existia`, zero POST), `test_indisponivel_tres_vezes_conclui_com_um_post_efetivo`, `test_504_reconcilia_e_nao_reenvia`, `test_200_da_chave_e_ja_existia`, `test_remover_204`, `test_canais_da_pessoa`.

**`test_nuvem.py`:** `test_consulta_antes_de_cada_post`, `test_papel_existente_nao_escreve`, `test_grava_e_falha_reconcilia_sem_novo_post`, `test_timeout_reconcilia`, `test_revogar_204`, `test_revogar_404_nao_encontrado`, `test_revogar_504_reconcilia_id_ausente`, `test_listar`.

**`test_fachada.py`:** `test_de_config_usa_url_e_timeout` (base URL igual a `config.nimbus_sistemas_url`; timeout 30 s), `test_async_with_fecha_cliente`.

## Error Handling

| Situação | Comportamento |
|---|---|
| `503` ou `ConnectError` | `decisao="repetir"`; espera o backoff; escreve de novo |
| `504`, timeout ou erro de leitura | `decisao="reconciliar"`; espera o backoff; consulta; encerra se o efeito existe, senão escreve de novo |
| 30 iterações sem concluir | `Desfecho(resultado="falhou", motivo="limite de tentativas esgotado em <sistema>/<recurso>")` |
| Status inesperado (ex.: `422`, `500`) | `Desfecho(resultado="falhou", motivo="status inesperado <n> em <sistema>/<recurso>: <corpo>")`, sem repetir |
| Exceção no callback `ao_tentar` | `logging.exception`; a operação segue |
| Consulta com falha | Conta como iteração; repete a consulta com backoff |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD (F03) | Onde está nesta spec |
|---|---|
| Consumes | Seção 1 (Entrada) e `Sistemas.de_config` (seção 4) |
| Provides | Seção 5.1 (operações, `Desfecho`, `Tentativa`, callback) |
| Capabilities | Seção 3 (decisões) e seção 5.2 (tabela por sistema) |
| Error Handling | Seção "Error Handling" |
