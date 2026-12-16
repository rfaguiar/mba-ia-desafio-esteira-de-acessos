# Spec: Workflow de admissão com aprovação do gestor

Complexidade: **complexa** (grafo paralelo com junção, pausa humana num ramo,
retomada depois de reinício, falhas dos sistemas).

## 1. Visão técnica (Technical Overview)

A F06 liga o entendimento do pedido (F05) ao provisionamento. Depois de
`conferir`, um pedido de admissão completo segue para um nó de código que
calcula os acessos pela política (F02). Em seguida o grafo abre **cinco ramos
paralelos**: um por sistema (`email`, `github`, `chat`, `nuvem`) para os
acessos não sensíveis e um ramo de **aprovação**. Todos convergem num
`JoinNode`. O ramo de aprovação sempre existe, porque o `JoinNode` do ADK
2.16.1 só dispara quando **todos** os predecessores concluíram
(`Workflow._buffer_barrier_trigger`):

- sem sensíveis, ele conclui na hora, sem pausar;
- com sensíveis, pausa com `RequestInput`. Isso só pausa o próprio ramo: os
  quatro ramos de sistema seguem até o fim, e a chamada HTTP devolve quando o
  único item aberto é a aprovação.

Respondida a pendência, o nó seguinte do ramo cria os sensíveis se houve
aprovação (GitHub e nuvem em paralelo, pelos clientes da F03). Então a junção
dispara, `consolidar` monta `acessos.criados` e a situação final, e `encerrar`
(o terminal único da F05) devolve a saída final ao executor.

Fluxo:

```
START → preparar_extracao → extrair → conferir ─perguntar→ perguntar_rh → preparar_extracao
                                         │
                                         ├─desligamento→ encerrar   (provisório até a F07)
                                         ├─encerrar────→ encerrar
                                         └─admissao──→ calcular_acessos ─encerrar→ encerrar
                                                              │ (fan-out)
            ┌───────────────┬──────────────┬─────────────────┼──────────────────┐
         ramo_email     ramo_github     ramo_chat        ramo_nuvem      pedir_aprovacao
            │               │              │                 │                  │
            │               │              │                 │           aplicar_decisao
            └───────────────┴──────────────┴────────┬────────┴──────────────────┘
                                                 juntar (JoinNode)
                                                    │
                                               consolidar → encerrar
```

Princípios mantidos:

- **A política decide** (garantia 1): a lista sai de `calcular_acessos` da F02,
  com `time` e `nivel` validados no diretório pela F05. O modelo não participa
  de nenhum nó depois de `extrair`.
- **Nada sensível sem o gestor** (garantia 2): o único nó que escreve
  sensíveis, `aplicar_decisao`, só é alcançado depois da resposta à pausa. Ele
  só escreve com `aprovado is True`.
- **Uma vez só** (garantia 3): toda escrita passa pelos clientes da F03, que
  reconciliam pela consulta e usam a `Idempotency-Key` determinística no chat.
- **Paralelo** (garantia 4): os quatro sistemas estão em ramos de fan-out
  distintos, executados como tarefas concorrentes pelo `Workflow`.

## 2. Impacto na arquitetura (Architecture Impact)

| Arquivo | Mudança |
|---|---|
| `esteira/workflow/provisionamento.py` (novo) | `DependenciasProvisionamento`, `NosProvisionamento` e `criar_nos_provisionamento`: os nós `calcular_acessos`, `ramo_email`, `ramo_github`, `ramo_chat`, `ramo_nuvem`, `pedir_aprovacao`, `aplicar_decisao`, `juntar` e `consolidar` |
| `esteira/workflow/consolidacao.py` (novo) | Funções puras: `id_pendencia_aprovacao`, `montar_aprovacao`, `do_sistema`, `consolidar_resultados`, `criados_parciais` |
| `esteira/workflow/entendimento.py` | `conferir` passa a rotear pelo `tipo` (`ROTA_ADMISSAO`, `ROTA_DESLIGAMENTO`) no lugar de `ROTA_COMPLETO`; `encerrar` mantém o fim provisório só para o desligamento (`MOTIVO_PROVISORIO_F07`) |
| `esteira/workflow/grafo.py` | `criar_workflow(entendimento, provisionamento)` monta as arestas da seção 1 |
| `esteira/workflow/executor.py` | `_rodar` junta os `criados` parciais das saídas dos ramos de sistema; a pausa grava esses `criados` no registro; `responder` valida a resposta de aprovação (`aprovado` booleano, senão `RespostaInvalida`) |
| `esteira/api/erros.py` | Mensagem do `422` cita os dois formatos de resposta |
| `esteira/app.py` | O ciclo de vida abre `Sistemas.de_config(config)`, carrega a política e fecha o `httpx` no desligamento da API; `criar_workflow_real` recebe os sistemas |
| `tests/conftest.py` | `NimbusFalso` (os quatro sistemas em memória sobre `httpx.MockTransport`, com latência e falhas programáveis) e `montar_workflow` com as dependências de provisionamento |

Nada muda em `esteira/sistemas/`, `esteira/politica.py`, `esteira/email.py`,
`esteira/persistencia/` e `esteira/auditoria/`: a F06 só consome essas peças.
As etapas `ACESSOS_CALCULADOS`, `APROVACAO_SOLICITADA`, `DECISAO_GESTOR`,
`CHAMADA_SISTEMA` e `ACESSO_CONCLUIDO` já existem em `Etapa`.

## 3. Decisões técnicas (Technical Decisions)

**APIs do ADK 2.16.1 usadas.** Foram confirmadas nas skills e no código
instalado em `.venv/Lib/site-packages/google/adk/`:

- `Workflow(edges=[...])`, com fan-out por tupla de destinos:
  `(calcular_acessos, (ramo_email, ...))`. Ver `adk-agent-builder`,
  `references/parallel-and-fanout.md`.
- `JoinNode(name="juntar")` (`google.adk.workflow`): a saída é
  `{nome_do_predecessor: saída}`, e ele exige todos os predecessores
  concluídos (`workflow/_join_node.py`, `workflow/_workflow.py:_buffer_barrier_trigger`).
- `RequestInput(interrupt_id, message, payload)` e
  `FunctionNode(rerun_on_resume=False)`: na retomada, a resposta vira a saída
  do nó e segue para `aplicar_decisao`. Ver `references/human-in-the-loop.md`.
- Retomada por replay dos eventos da sessão persistida. Nós concluídos não
  re-executam e as saídas deles são reemitidas
  (`_maybe_reemit_replayed_output`). Ver `adk-architecture`,
  `references/architecture-workflow-resumability.md`.

**Ramo de aprovação sempre presente.** Sem sensíveis, `pedir_aprovacao` devolve
`{"aprovado": None}` sem pausar, e `aplicar_decisao` devolve um resultado vazio.
Assim a junção não espera um predecessor que nunca rodaria.

**Sensíveis em paralelo dentro do ramo.** `aplicar_decisao` cria GitHub e nuvem
com `asyncio.gather`, cada um pelo seu cliente da F03. Não abre um segundo
fan-out: evita outra junção e outro caso de "ramo que não roda".

**Dados entre nós.** `calcular_acessos` emite como saída, e grava no `state` com
a chave `admissao`, o objeto `{pedido, email, gestor, nao_sensiveis,
sensiveis}`. Os ramos de sistema filtram a parte deles pela saída. O
`aplicar_decisao` lê o `state`, porque a entrada dele é a resposta do gestor.

**Saída padrão de cada ramo.**
`{"sistema", "garantidos": [{sistema, recurso}], "falhas": [{sistema, recurso, motivo}]}`.
Dentro de um ramo as operações são sequenciais, na ordem da política. Uma falha
(`Desfecho.resultado == "falhou"`) não interrompe as demais operações do ramo.
`aplicar_decisao` usa o mesmo formato, com `sistema = "sensiveis"` e o campo
extra `aprovado`.

**Resultados também no `state` (contorno de retomada).** Cada ramo grava a
saída também em `state["ramo_<nome>"]`. `consolidar` usa a entrada da junção e,
se faltar algum ramo nela, completa pelo `state`. O step 3 do plano prova com
teste que a junção dispara depois de um reinício. Se o ADK não reconstruir as
chegadas da junção no replay, a limitação vai para o
`implementation-progress.md` e o contorno passa a ser o caminho principal.

**`consolidar` decide a situação.** `criados` = os `garantidos` de todos os
ramos, na ordem do cálculo (não sensíveis por sistema, depois os sensíveis).
Havendo qualquer falha, a saída é `{"situacao": "falhou", "motivo": ...}` com
os `criados` já garantidos e o motivo de cada falha. Sem falha, é
`"concluido"`. `revogados` é sempre `[]`.

**Falha de ramo com sensíveis pendentes.** Os ramos rodam em paralelo. Então,
se um sistema não sensível esgotar as tentativas, a pendência de aprovação já
foi aberta e continua aberta. Depois da resposta do gestor, `consolidar` marca
`falhou`. Decisão da entrevista.

**Pendência de aprovação.** O id é determinístico: `<pedido_id>-aprovacao`. O
payload do `RequestInput` é `{"tipo": "aprovacao", "gestor": {nome, email,
time}, "acessos": [{sistema, recurso}], "pedido": {...}}`. O executor já tira
`pedido` do payload e mescla o resto na pendência. A mensagem é montada em
código: `"Aprovar os acessos sensíveis de <pessoa> no time <time>:
github/infraestrutura, nuvem/deploy-producao?"`. O gestor vem de
`conferencia.gestor` (MCP `consultar_time`), e o `time` é o id do time.

**`criados` durante a espera.** O executor guarda os `garantidos` das saídas
dos quatro ramos de sistema vistas no stream do Runner. Na pausa, grava
`acessos = {"criados": <garantidos>, "revogados": []}`. Decisão da entrevista.

**Resposta de aprovação.** Com a pendência aberta de tipo `aprovacao`, o
`responder` exige que `resposta["aprovado"]` seja `bool`. Do contrário lança
`RespostaInvalida` (`422`) sem mexer na sessão, no registro ou na trilha.
Pendência inexistente, de outro pedido ou já respondida continua `409` pela
regra da F05 (`situacao != aguardando_resposta` ou `id` diferente).

**Trilha.** Toda gravação é explícita, por `GravadorTrilha`:

| Etapa | Onde | Detalhe |
|---|---|---|
| `acessos_calculados` | `calcular_acessos` | `{email, nao_sensiveis, sensiveis}` |
| `chamada_sistema` | callback `ao_tentar` de cada operação | `Tentativa.as_dict()` (`sistema`, `operacao`, `recurso`, `numero`, `status`, `erro`, `inicio`, `fim`, `decisao`) |
| `acesso_concluido` | ramos e `aplicar_decisao`, por `Desfecho` | `{sistema, recurso, resultado, motivo}` |
| `aprovacao_solicitada` | `pedir_aprovacao` | `{pendencia_id, gestor, acessos}` |
| `decisao_gestor` | `aplicar_decisao` | `{pendencia_id, aprovado}` |

`pedido_concluido` e `pedido_falhou` continuam no executor.

**Desligamento até a F07.** `conferir` roteia `desligamento` para `encerrar`,
que devolve `falhou` com `MOTIVO_PROVISORIO_F07 = "desligamento ainda não
implementado (F07)"`, sem nenhuma escrita. A F07 troca o destino dessa rota.

**Composição.** `criar_api` abre um `Sistemas.de_config(config)` (um
`httpx.AsyncClient`, `PoliticaRetentativa()` padrão: 30 tentativas e timeout de
30 s) e carrega `carregar_politica()` no ciclo de vida. Fecha o cliente no
`finally`. Nos testes, o workflow injetado traz o `NimbusFalso`.

**Premissas.**

- O avaliador abre um pedido por vez (fora de escopo do `DESAFIO.md`). O
  `Sistemas` é compartilhado entre pedidos.
- O reinício só é garantido durante a espera humana. Um reinício no meio das
  escritas fica fora de escopo (PRD, F06, Error Handling).
- Os itens do contrato da F05 que esperavam `falhou` pelo fim provisório
  (`API-EXTRACAO-01`, `API-PERGUNTA-05`) ficam superados por este contrato. Os
  testes da solução que dependiam de `MOTIVO_PROVISORIO_F05` mudam para o novo
  comportamento.

## 4. Visão dos componentes (Component Overview)

| Arquivo | Componente | Responsabilidade |
|---|---|---|
| `esteira/workflow/consolidacao.py` | `id_pendencia_aprovacao(pedido_id)` | `"<pedido_id>-aprovacao"` |
| | `montar_aprovacao(pessoa, time, gestor, sensiveis)` | Mensagem e payload da pendência (sem `pedido`) |
| | `do_sistema(acessos, sistema)` | Filtra a lista calculada por sistema, mantendo a ordem |
| | `consolidar_resultados(ordem, saidas)` | `{situacao, acessos, motivo?}` a partir das saídas dos ramos |
| | `criados_parciais(saidas)` | `garantidos` dos ramos de sistema vistos até a pausa |
| `esteira/workflow/provisionamento.py` | `DependenciasProvisionamento` | `gravador`, `sistemas: Sistemas`, `politica: Politica` |
| | `calcular_acessos` | E-mail por `gerar_email`, `calcular_acessos` da F02, trilha, `state["admissao"]`; `ForaDaPolitica` → rota `encerrar` com `falhou` |
| | `ramo_<sistema>` (4) | Executa as operações do sistema em sequência, com `ao_tentar` gravando `chamada_sistema` |
| | `pedir_aprovacao` | Sem sensíveis: `{"aprovado": None}`. Com sensíveis: grava `aprovacao_solicitada` e devolve `RequestInput` |
| | `aplicar_decisao` | Grava `decisao_gestor`; se `aprovado is True`, cria os sensíveis com `asyncio.gather` |
| | `juntar` | `JoinNode` dos cinco ramos |
| | `consolidar` | Saída final para `encerrar` |
| `esteira/workflow/entendimento.py` | `conferir`, `encerrar` | Roteamento por `tipo`; fim provisório só do desligamento |
| `esteira/workflow/grafo.py` | `criar_workflow` | Grafo da seção 1 |
| `esteira/workflow/executor.py` | `ServicoPedidos._rodar`, `_processar`, `responder` | `criados` parciais na pausa; validação de `aprovado` |
| `esteira/app.py` | `criar_api`, `criar_workflow_real` | `Sistemas` e política no ciclo de vida |
| `tests/conftest.py` | `NimbusFalso`, `montar_workflow` | Sistemas em memória com latência e falhas; grafo completo nos testes |

## 5. Contratos da API (API Contracts)

As rotas e o objeto de cinco campos não mudam (F01). Exemplos do que a F06
passa a produzir:

`POST /pedidos` com a Beatriz (perfil com sensíveis) → `201`:

```json
{
  "pedido_id": "9f1c…",
  "situacao": "aguardando_resposta",
  "pendencia": {
    "id": "9f1c…-aprovacao",
    "tipo": "aprovacao",
    "mensagem": "Aprovar os acessos sensíveis de Beatriz Nunes no time plataforma: github/infraestrutura, nuvem/deploy-producao?",
    "gestor": {"nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev", "time": "plataforma"},
    "acessos": [
      {"sistema": "github", "recurso": "infraestrutura"},
      {"sistema": "nuvem", "recurso": "deploy-producao"}
    ]
  },
  "pedido": {"tipo": "admissao", "pessoa": "Beatriz Nunes", "time": "plataforma", "cargo": "engenheiro-de-software", "nivel": "senior"},
  "acessos": {
    "criados": [
      {"sistema": "email", "recurso": "beatriz.nunes@nimbus.dev"},
      {"sistema": "github", "recurso": "plataforma"},
      {"sistema": "chat", "recurso": "geral"},
      {"sistema": "chat", "recurso": "avisos"},
      {"sistema": "chat", "recurso": "plataforma"},
      {"sistema": "nuvem", "recurso": "leitura-basica"},
      {"sistema": "nuvem", "recurso": "infra-leitura"},
      {"sistema": "nuvem", "recurso": "deploy-homolog"}
    ],
    "revogados": []
  }
}
```

`POST /pedidos/{id}/respostas` com `{"pendencia_id": "9f1c…-aprovacao", "resposta": {"aprovado": false}}`
→ `200`, `situacao: concluido`, `pendencia: null` e os mesmos 8 `criados`.
Com `{"aprovado": true}`, chegam 10 `criados`: os 8 mais
`{github, infraestrutura}` e `{nuvem, deploy-producao}`.

Erros:

| Situação | Status | Corpo |
|---|---|---|
| `resposta` sem `aprovado` booleano numa pendência de aprovação | `422` | `{"detail": "resposta inválida: informe {\"texto\": \"...\"} ou {\"aprovado\": true\|false}"}` |
| `pendencia_id` que não é a aberta (inclusive depois da conclusão) | `409` | `{"detail": "não existe pendência com esse id nesse pedido"}` |
| Pedido inexistente | `404` | `{"detail": "pedido não encontrado"}` |

`POST /pedidos` com a Carla (`risco`/`pleno`) → `201`, `concluido`,
`pendencia: null` e 8 `criados`: e-mail, GitHub `risco`, canais `geral`,
`avisos` e `risco`, nuvem `leitura-basica`, `risco-leitura` e `deploy-homolog`.

## 6. Modelo de dados (Data Model)

Sem tabela nova. As tabelas `pedidos` e `trilha` (F01/F04) e as sessões do ADK
(`DatabaseSessionService`, mesmo SQLite) bastam.

- `pedidos.pendencia` guarda a pendência de aprovação inteira (JSON), inclusive
  `gestor` e `acessos`. Por isso o `GET /pedidos/{id}` depois de um reinício
  mostra a mesma pendência sem precisar do Runner.
- `pedidos.acessos` guarda os `criados` parciais na pausa e os finais na
  conclusão.
- Chaves novas no `state` da sessão ADK: `admissao` (pedido, e-mail, gestor e
  listas calculadas) e `ramo_email`, `ramo_github`, `ramo_chat`, `ramo_nuvem` e
  `ramo_sensiveis` (saídas dos ramos).

## 7. Estratégia de testes (Testing Strategy)

TDD para a lógica determinística, com `pytest` em `tests/` e o comando
`uv run pytest tests`. Nenhum teste alcança a rede: a guarda da F05 continua
ativa, e os sistemas são o `NimbusFalso` sobre `httpx.MockTransport`.

**`NimbusFalso` (`tests/conftest.py`).** Os quatro sistemas em memória, com a
semântica do `DESAFIO.md`:

- e-mail: `201`/`409`;
- GitHub: `PUT` sempre `200`;
- chat: cria um registro por chamada, a menos que a `Idempotency-Key` se repita;
- nuvem: um id novo por `POST`.

Ele guarda o registro de chamadas com início, fim e efeito (inclusive
`duplicado`). A latência das escritas é configurável (`asyncio.sleep`) e as
falhas são programáveis por sistema: `indisponivel` (`503` sem efeito) e
`grava_e_falha` (efeito e `504`). As consultas nunca falham.

**`tests/workflow/test_consolidacao.py`** (puro):

- `test_id_pendencia_aprovacao_e_deterministico`
- `test_montar_aprovacao_traz_gestor_time_e_sensiveis`
- `test_mensagem_de_aprovacao_lista_sistema_e_recurso`
- `test_do_sistema_filtra_e_mantem_ordem`
- `test_consolidar_sem_falhas_conclui_com_criados_na_ordem_do_calculo`
- `test_consolidar_recusa_nao_inclui_sensiveis`
- `test_consolidar_com_falha_marca_falhou_com_garantidos_e_motivo`
- `test_criados_parciais_ignora_ramo_de_sensiveis`

**`tests/workflow/test_provisionamento.py`** (Runner real, `LlmFalso`,
`DiretorioFalso`, `NimbusFalso`):

- `test_carla_conclui_com_8_criados_sem_pendencia`
- `test_quatro_sistemas_rodam_com_intervalos_sobrepostos` (latência de 200 ms;
  existe sobreposição entre chamadas de sistemas diferentes)
- `test_beatriz_pausa_com_aprovacao_e_nao_sensiveis_ja_criados`
- `test_nenhuma_escrita_sensivel_antes_da_decisao`
- `test_recusa_conclui_sem_sensiveis_e_sem_erro`
- `test_aprovacao_cria_os_dois_sensiveis_uma_vez`
- `test_retomada_apos_reinicio_cria_sensiveis_e_nao_repete_nao_sensiveis` (um
  Runner novo sobre o mesmo SQLite: a junção dispara, nenhuma nova escrita de
  não sensível)
- `test_chat_indisponivel_e_nuvem_grava_e_falha_concluem_sem_duplicado`
- `test_sistema_esgotado_termina_em_falhou_com_garantidos`
- `test_trilha_tem_calculo_aprovacao_decisao_e_chamadas`
- `test_desligamento_continua_no_fim_provisorio_sem_escrita`

**`tests/test_workflow.py` e `tests/test_api_contrato.py`** (executor e API):

- `test_resposta_de_aprovacao_sem_booleano_da_422_sem_efeito`
- `test_responder_aprovacao_duas_vezes_da_409`
- `test_pendencia_de_aprovacao_sobrevive_a_nova_instancia_da_api` (dois
  `TestClient` sobre o mesmo banco)
- ajuste dos testes que dependiam de `MOTIVO_PROVISORIO_F05`

**Ponta a ponta** (serviços no ar, `POST /admin/reset` antes de cada cenário):
os passos 2, 4, 5, 6, 7, 8 e 11 do fluxo do avaliador, conferindo
`GET /admin/registro` (nenhum `duplicado`, sobreposição entre sistemas),
`GET /admin/estado` e `uv run nimbus-verificar`.

## Error Handling

| Situação | Comportamento |
|---|---|
| Sistema esgota as 30 tentativas | O `Desfecho` volta como `falhou` e o ramo segue com as demais operações. `consolidar` devolve `falhou` com os garantidos em `criados` e o motivo, e o executor grava `pedido_falhou` |
| Falha de sistema com aprovação pendente | A pendência continua aberta; depois da resposta, o pedido termina em `falhou` |
| `ForaDaPolitica` em `calcular_acessos` (time ou nível sem bloco) | Rota `encerrar` com `falhou` e o motivo, sem nenhuma escrita |
| Exceção inesperada num nó | O executor converte em `falhou` (regra da F01), com o motivo na trilha |
| Resposta de aprovação sem `aprovado` booleano | `422`, e pendência, sessão e trilha ficam intactas |
| Resposta repetida depois da conclusão | `409`, sem chamada aos sistemas |
| Reinício durante a espera do gestor | O `GET` lê a pendência do registro; a resposta retoma a sessão persistida pelo replay |
| Reinício no meio das escritas | Fora de escopo |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD (F06) | Onde está nesta spec |
|---|---|
| Consumes (F02, F03, F04, F05) | Seções 2 e 3 (`calcular_acessos`, `gerar_email`, `Sistemas`, `GravadorTrilha`, `conferencia.gestor`) |
| Capabilities: grafo com extração, cálculo, fan-out, aprovação e junção | Seções 1 e 3 |
| Capabilities: ramo pausado não para os irmãos; devolução só com a aprovação pendente | Seção 3 ("Ramo de aprovação sempre presente", "`criados` durante a espera") |
| Capabilities: formato da pendência e das respostas | Seções 3 e 5 |
| Capabilities: retomada depois de reinício | Seções 3 e 6 |
| Capabilities: `criados` no formato `{sistema, recurso}` | Seções 3 e 5 |
| Experience 1–4 | Seções 5 e 7 |
| Error Handling | Seção Error Handling |
