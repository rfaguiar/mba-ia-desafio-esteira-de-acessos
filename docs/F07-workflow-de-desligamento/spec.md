# Spec: Workflow de desligamento

**Complexidade:** medium. Reaproveita os clientes da F03, a união da política da
F02, a trilha da F04 e a conferência da F05. A novidade é o ramo de revogação
no grafo: quatro ramos paralelos com junção própria.

## 1. Visão técnica (Technical Overview)

Hoje a rota `desligamento` de `conferir` termina em `encerrar` com o motivo
provisório `MOTIVO_PROVISORIO_F07` (`falhou`). A F07 troca esse destino por um
subgrafo de revogação:

```
conferir ─desligamento→ planejar_revogacao ─revogar→ (revogar_email, revogar_github,
                                                      revogar_chat, revogar_nuvem)
                                                      → juntar_desligamento
                                                      → consolidar_desligamento → encerrar
                         planejar_revogacao ─encerrar→ encerrar   (sem e-mail confirmado)
```

- **Entrada:** a saída de `conferir` na rota `desligamento`:
  `{"pedido": {...tipo: "desligamento", pessoa...}, "gestor": null, "email": "<e-mail confirmado no MCP>"}`.
  O e-mail vem de `consultar_colaborador` (F05) e é o **único** endereço usado
  nas rotas dos sistemas.
- **`planejar_revogacao`:** lê `uniao_desligamento(politica)` (F02) e monta o
  plano `{pedido, email, times_github, canais}`. Grava o plano na trilha
  (`acessos_calculados`) e no `state` da sessão, e faz o fan-out pela rota
  `revogar`. Sem e-mail, encerra com `falhou` sem nenhuma chamada.
- **Quatro ramos paralelos** (garantias 4 e 5). Cada um consulta antes de
  revogar, grava o que encontrou (`acessos_encontrados`) e então revoga:
  - **e-mail:** `ClienteEmail.existe(email)`, depois `ClienteEmail.remover(email)`;
    `404` = já removido.
  - **GitHub:** `ClienteGithub.times_da_pessoa(email, união)`, depois
    `ClienteGithub.remover(time, email)` para **cada** time da união, em série.
  - **chat:** `ClienteChat.canais_da_pessoa(email, união)`, depois
    `ClienteChat.remover(canal, email)` para **cada** canal da união, em série.
  - **nuvem:** `ClienteNuvem.listar(email)`, depois `ClienteNuvem.revogar(id, email)`
    para cada atribuição listada, em série; `404` = já revogada.
- **`juntar_desligamento`** (`JoinNode`) espera os quatro ramos.
- **`consolidar_desligamento`** monta a saída final com
  `acessos = {"criados": [], "revogados": [...]}`: `concluido` se nenhum ramo
  teve falha; `falhou`, com os revogados parciais e o motivo, caso contrário.
- Inclui os sensíveis (`infraestrutura`, `deploy-producao`) sem aprovação: no
  desligamento não existe `RequestInput`.
- A retentativa (`503` → repetir; `504`/timeout → reconciliar pela consulta;
  até 30 tentativas com backoff) é a da F03, sem mudança.

O modelo não participa de nada depois de `conferir`: a lista do que revogar sai
da política e da consulta aos sistemas, em código.

## 2. Impacto na arquitetura (Architecture Impact)

| Arquivo | Mudança |
|---|---|
| `esteira/workflow/desligamento.py` | **novo**: `DependenciasDesligamento`, `NosDesligamento`, `criar_nos_desligamento` (nós `planejar_revogacao`, `revogar_*`, `juntar_desligamento`, `consolidar_desligamento`) |
| `esteira/workflow/revogacao.py` | **novo**: funções puras do desligamento: `revogados_do_ramo`, `papeis_revogados`, `consolidar_revogacao`, constante `ORDEM_RAMOS_DESLIGAMENTO` |
| `esteira/workflow/grafo.py` | rota `desligamento` → `planejar_revogacao`; arestas do fan-out, da junção e da consolidação; docstring do grafo atualizada |
| `esteira/workflow/entendimento.py` | remove `MOTIVO_PROVISORIO_F07`; `encerrar` passa a devolver a entrada quando ela já tem `situacao`, e `falhou` com "saída inesperada do workflow" caso contrário |
| `esteira/auditoria/etapas.py` | nova etapa `ACESSOS_ENCONTRADOS = "acessos_encontrados"` |
| `esteira/app.py` | `criar_workflow_real` passa `DependenciasDesligamento` (mesmo gravador, sistemas e política da admissão) |
| `esteira/workflow/executor.py` | sem mudança de comportamento: `_concluir` e `_falhar` já gravam `pedido` e `acessos` da saída final |
| `tests/workflow/test_revogacao.py` | **novo**: testes das funções puras |
| `tests/workflow/test_desligamento.py` | **novo**: testes do grafo de desligamento sobre o `NimbusFalso` |
| `tests/workflow/test_provisionamento.py` | o teste `test_desligamento_continua_no_fim_provisorio_sem_escrita` sai (o comportamento provisório deixa de existir) |

Não importa `nimbus/`, não lê `dados/diretorio.json`, não muda portas e não
adiciona dependência.

## 3. Decisões técnicas (Technical Decisions)

**D1. Subgrafo próprio, com `JoinNode` próprio.** O `JoinNode` exige **todos**
os predecessores concluídos (`_requires_all_predecessors = True`). Reutilizar
o `juntar` da admissão faria o desligamento esperar ramos que nunca rodam. Por
isso há `juntar_desligamento`, com os quatro `revogar_*` como predecessores,
e `consolidar_desligamento`. Os dois subgrafos convergem só no terminal único
`encerrar`.

**D2. Consulta dentro de cada ramo** (decisão da entrevista). Cada ramo
consulta o próprio sistema e revoga em seguida. As consultas também correm em
paralelo, e nenhum sistema depende de outro. Não há nó de inventário antes do
fan-out.

**D3. `DELETE` em toda a união, em série dentro do ramo** (PRD + entrevista).
GitHub e chat recebem um `DELETE` para **cada** time e canal da união, mesmo
onde a consulta não achou a pessoa. O `DELETE` é idempotente e isso cobre a
corrida entre a consulta e a remoção. Dentro do ramo, as remoções são
sequenciais, como na admissão: o paralelismo é entre sistemas. O ramo do chat
(6 canais × ~800 ms) define o tempo total, cerca de 5 s.

**D4. `revogados` = o que a pessoa tinha e foi removido com sucesso.**
- Fonte: a consulta do ramo. O GitHub responde `204` mesmo quando a pessoa não
  é membro, então só a consulta prévia diz o que ela tinha.
- Um item entra em `revogados` se aparece na consulta **e** o desfecho da
  remoção é sucesso (`removido` ou `nao_encontrado`).
- Item consultado cuja remoção falhou vai para as falhas do ramo.
- Remoção de item que a consulta não achou não entra em `revogados`, porque a
  pessoa não o tinha.
- Formato `{sistema, recurso}`, igual ao `criados` da F06:
  - e-mail: `{"sistema": "email", "recurso": "<email>"}`;
  - GitHub: o time;
  - chat: o canal;
  - nuvem: **o papel, sem repetir** (decisão da entrevista). Duas atribuições
    do mesmo papel geram um item; os ids ficam só na trilha.
- Ordem: e-mail, GitHub, chat, nuvem; dentro do sistema, a ordem da união da
  política (GitHub e chat) ou da listagem (nuvem).

**D5. Trilha.**
- `acessos_calculados`: o plano (`email`, `times_github`, `canais` da união),
  gravado por `planejar_revogacao`.
- `acessos_encontrados` (**etapa nova**, decisão da entrevista): um item por
  ramo, com `{"sistema", "email", "encontrados": [...]}`. Na nuvem,
  `encontrados` é a lista `[{id, papel}]`; nos demais, a lista de recursos.
- `chamada_sistema`: cada tentativa, consultas incluídas, pelo `ao_tentar` da
  F03.
- `acesso_concluido`: o desfecho de cada remoção (`sistema`, `recurso`,
  `resultado`, `motivo`). Na nuvem, o `recurso` é o id da atribuição e há um
  campo extra `papel`.
- A gravação usa `registrar_async`, como na F06: os ramos dividem o loop com o
  `DatabaseSessionService`.

**D6. Falhas.**
- Remoção que esgota as 30 tentativas: desfecho `falhou`, que vai para as
  falhas do ramo. O ramo continua com os demais itens. O pedido termina
  `falhou`, com os revogados já obtidos em `acessos.revogados` e o motivo
  (`sistema/recurso: motivo`) em `pedido_falhou` na trilha.
- Consulta que esgota as tentativas (`ConsultaFalhou`; na prática não ocorre,
  porque consultas não sofrem falhas injetadas): o ramo não revoga nada e
  devolve a falha `{sistema, recurso: "*", motivo}`. Sem saber o que existe,
  não dá para afirmar a revogação.
- Atribuição de nuvem que some entre a listagem e a remoção: `404` →
  `nao_encontrado` = sucesso; o papel entra em `revogados`.

**D7. Pessoa inexistente.** Já tratada pela F05: `conferir` segue a rota
`perguntar` com `dado_faltante`, e nenhum nó de revogação é alcançável antes de
a pessoa ser confirmada. A F07 só garante, por teste, que nenhuma escrita
acontece nesse caminho.

**D8. Pessoa sem nenhum acesso** (já desligada antes): todas as consultas vêm
vazias, os `DELETE` da união rodam (idempotentes) e o pedido termina
`concluido` com `revogados = []`. Readmissão e desligamento repetido estão fora
do roteiro do avaliador.

**Referências ADK consultadas:** a skill `adk-agent-builder`
(`references/parallel-and-fanout.md`: fan-out por tupla numa rota e `JoinNode`
com saída por nome de predecessor; `references/routing-and-conditions.md`:
rotas por dict); o código instalado
`.venv/Lib/site-packages/google/adk/workflow/_join_node.py` (google-adk 2.16.1);
e a prova da F06 em `tests/workflow/test_padrao_adk.py`.

## 4. Visão dos componentes (Component Overview)

| Componente | Arquivo | Responsabilidade |
|---|---|---|
| `DependenciasDesligamento` | `esteira/workflow/desligamento.py` | dataclass congelada com `gravador: GravadorTrilha`, `sistemas: Sistemas` e `politica: Politica` |
| `NosDesligamento` | `esteira/workflow/desligamento.py` | dataclass com `planejar_revogacao`, `ramos` (tupla de 4 `FunctionNode`), `juntar` (`JoinNode`) e `consolidar` |
| `criar_nos_desligamento` | `esteira/workflow/desligamento.py` | fábrica dos nós; contém `planejar`, `revogar_email`, `revogar_github`, `revogar_chat`, `revogar_nuvem` e `consolidar` |
| `ROTA_REVOGAR`, `CHAVE_DESLIGAMENTO` | `esteira/workflow/desligamento.py` | nome da rota do fan-out (`"revogar"`) e chave do plano no `state` (`"desligamento"`) |
| `revogados_do_ramo` | `esteira/workflow/revogacao.py` | dados o sistema, os recursos encontrados e os desfechos por recurso, devolve `(revogados, falhas)` |
| `papeis_revogados` | `esteira/workflow/revogacao.py` | dadas as atribuições listadas e os desfechos por id, devolve os papéis revogados sem repetir e as falhas |
| `consolidar_revogacao` | `esteira/workflow/revogacao.py` | junta as saídas dos quatro ramos na ordem de `ORDEM_RAMOS_DESLIGAMENTO` → `{situacao, acessos: {criados: [], revogados}, motivo?}` |
| `Etapa.ACESSOS_ENCONTRADOS` | `esteira/auditoria/etapas.py` | etapa da trilha com o que a consulta achou da pessoa |
| `criar_workflow` | `esteira/workflow/grafo.py` | recebe também `DependenciasDesligamento` e liga o subgrafo |

Saída de cada ramo de revogação (formato fixo):

```json
{"sistema": "nuvem",
 "revogados": [{"sistema": "nuvem", "recurso": "leitura-basica"}],
 "falhas": [{"sistema": "nuvem", "recurso": "atr-4", "motivo": "esgotou 30 tentativas"}]}
```

A chave é `revogados`, e não `garantidos`, para que `executor._saida_de_ramo`
(que junta os `criados` parciais da admissão) nunca confunda as duas saídas.

## 5. Contratos da API (API Contracts)

Sem rota nova. `POST /pedidos` com texto de desligamento devolve o objeto do
contrato.

Desligamento concluído (Marcos Vieira, estado inicial após reset):

```json
{
  "pedido_id": "…",
  "situacao": "concluido",
  "pendencia": null,
  "pedido": {"tipo": "desligamento", "pessoa": "Marcos Vieira", "time": null, "cargo": null, "nivel": null},
  "acessos": {
    "criados": [],
    "revogados": [
      {"sistema": "email", "recurso": "marcos.vieira@nimbus.dev"},
      {"sistema": "github", "recurso": "pagamentos"},
      {"sistema": "chat", "recurso": "geral"},
      {"sistema": "chat", "recurso": "avisos"},
      {"sistema": "chat", "recurso": "pagamentos"},
      {"sistema": "nuvem", "recurso": "leitura-basica"},
      {"sistema": "nuvem", "recurso": "pagamentos-leitura"},
      {"sistema": "nuvem", "recurso": "deploy-homolog"},
      {"sistema": "nuvem", "recurso": "deploy-producao"}
    ]
  }
}
```

O `pedido` segue o formato que a F05 já devolve para desligamento: os campos
de admissão vêm `null` ou ausentes, conforme a F05.

Desligamento que falhou (um sistema esgotou as tentativas):

```json
{"pedido_id": "…", "situacao": "falhou", "pendencia": null,
 "pedido": {"tipo": "desligamento", "pessoa": "Marcos Vieira"},
 "acessos": {"criados": [], "revogados": [{"sistema": "github", "recurso": "pagamentos"}, "…"]}}
```

O motivo fica na trilha (`pedido_falhou.detalhe.motivo`), não no corpo.

## 6. Modelo de dados (Data Model)

Sem mudança de esquema. O registro do pedido (`persistencia/pedidos.py`)
guarda `acessos` como JSON, e a trilha (`persistencia/trilha.py`) recebe a
etapa nova como texto. O plano do desligamento vive no `state` da sessão ADK,
na chave `desligamento`:
`{pedido, email, times_github: [...], canais: [...]}`. O `consolidar` o usa
quando um ramo falta na entrada da junção, como a F06 faz com
`ramo_*`; cada ramo grava a própria saída em `state["revogar_<sistema>"]`.

## 7. Estratégia de testes (Testing Strategy)

TDD para a lógica determinística, com `pytest` em `tests/`, rodando por
`uv run pytest tests`, sem rede: a guarda de rede da suíte recusa as portas
8000, 8100 e 8765 e o Gemini.

**`tests/workflow/test_revogacao.py`** (funções puras):
- `test_revogados_do_ramo_lista_so_o_que_a_pessoa_tinha`: união com 5 times,
  pessoa em 1 → `revogados` com 1 item, `falhas` vazio.
- `test_revogados_do_ramo_nao_encontrado_conta_como_revogado`
- `test_revogados_do_ramo_remocao_falha_vai_para_falhas_e_nao_para_revogados`
- `test_papeis_revogados_sem_repetir_quando_ha_duas_atribuicoes_do_mesmo_papel`
- `test_papeis_revogados_404_entre_listar_e_remover_e_revogado`
- `test_consolidar_revogacao_concluido_na_ordem_dos_sistemas_com_criados_vazio`
- `test_consolidar_revogacao_falhou_com_revogados_parciais_e_motivo`
- `test_consolidar_revogacao_ramo_ausente_e_falha`

**`tests/workflow/test_desligamento.py`** (grafo inteiro com extrator falso,
`DiretorioFalso` e `NimbusFalso` da `tests/conftest.py`, semeado com os acessos
de duas pessoas):
- `test_desligamento_revoga_tudo_da_pessoa_e_conclui`: estado da pessoa vazio
  nos quatro sistemas; `situacao` `concluido`; `revogados` exatamente o que ela
  tinha, sensíveis incluídos; `criados == []`.
- `test_desligamento_nao_toca_outra_pessoa`: estado da colega idêntico antes e
  depois; toda escrita do `NimbusFalso` usa só o e-mail confirmado.
- `test_desligamento_faz_delete_em_cada_time_e_canal_da_uniao`
- `test_desligamento_remove_cada_atribuicao_de_nuvem_por_id`
- `test_desligamento_insiste_com_sistema_indisponivel`: e-mail `indisponivel`
  2 vezes → 3 tentativas de `DELETE` no e-mail e `concluido`.
- `test_desligamento_reconcilia_depois_de_504`: nuvem `grava_e_falha` 1 vez →
  conclui sem sobra e sem efeito duplicado.
- `test_desligamento_que_esgota_tentativas_falha_com_revogados_parciais`:
  política de retentativa curta no teste (`max_tentativas` baixo, `dormir`
  falso) e e-mail sempre indisponível → `falhou`, com os demais sistemas em
  `revogados` e o motivo em `pedido_falhou`.
- `test_desligamento_grava_trilha`: `acessos_calculados`, um
  `acessos_encontrados` por sistema, `chamada_sistema` dos quatro sistemas e
  `acesso_concluido` por remoção.
- `test_desligamento_de_pessoa_inexistente_pergunta_sem_escrita`:
  `aguardando_resposta` com `dado_faltante` e nenhuma escrita no `NimbusFalso`.
- `test_admissao_continua_igual`: a suíte da F06 (`test_provisionamento.py`,
  `test_workflow.py`, `test_api_contrato.py`) segue verde.

**Ponta a ponta** (serviços no ar, `POST /admin/reset` antes de cada cenário),
seguindo os passos 9 e 10 do `DESAFIO.md`:
- Marcos com as falhas desligadas:
  - `uv run nimbus-verificar --pessoa marcos.vieira@nimbus.dev --desligado` sai 0;
  - o `/admin/estado` da Priscila não muda;
  - o `/admin/registro` não tem efeito `duplicado` e tem intervalos
    sobrepostos entre sistemas.
- Priscila com `{"email": {"modo": "indisponivel", "vezes": 2}}`: conclui, e o
  verificador `--desligado` sai 0.
- `Fulano Inexistente da Silva`: `dado_faltante`, sem escrita.

## Error Handling

| Situação | Comportamento |
|---|---|
| Pessoa não encontrada no diretório | `dado_faltante` pedindo o nome correto (F05); nenhum `DELETE` |
| `conferir` entrega desligamento sem e-mail (defensivo) | `planejar_revogacao` encerra com `falhou` e motivo "desligamento sem e-mail confirmado no diretório", sem chamada aos sistemas |
| `503` | repetir (F03) |
| `504` ou timeout | reconciliar pela consulta antes de repetir (F03) |
| Remoção esgota as 30 tentativas | item nas falhas do ramo; o pedido termina `falhou` com os revogados parciais; motivo na trilha |
| Consulta esgota as tentativas | o ramo não revoga nada; falha `{sistema, "*", motivo}`; o pedido termina `falhou` |
| Atribuição de nuvem some entre listar e remover (`404`) | já revogada, conta como sucesso |
| Exceção inesperada no workflow | o executor grava `falhou` com `tipo: mensagem` na trilha (comportamento atual) |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD (F07) | Onde está nesta spec |
|---|---|
| Consumes: F02 (união) | §1 `planejar_revogacao`; D3 |
| Consumes: F03 (listar, revogar e tentativas) | §1 ramos; D5; D6 |
| Consumes: F04 (trilha) | D5 |
| Consumes: F05 (pedido e e-mail confirmados) | §1 entrada; D7 |
| Capabilities: roteamento | §1 diagrama; §2 `grafo.py` |
| Capabilities: 4 ramos paralelos com junção | D1; §4 |
| Capabilities: sensíveis sem aprovação | §1 |
| Capabilities: GET antes, `revogados`, `criados = []` | D2; D4; §5 |
| Capabilities: só o e-mail da pessoa | §1 entrada; §7 `test_desligamento_nao_toca_outra_pessoa` |
| Capabilities: retentativa até concluir | D6 |
| Experience 1–3 | §5; §7 ponta a ponta |
| Error Handling | seção Error Handling; D6; D7 |

### Premissas e decisões da entrevista

- Quality gates: os mesmos 8 da F06 (confirmado).
- Consulta dentro de cada ramo, sem nó de inventário (confirmado).
- `DELETE` em série dentro do ramo, com paralelismo entre sistemas (confirmado).
- Nuvem em `revogados` pelo papel, sem repetir (confirmado).
- Etapa nova `acessos_encontrados` na trilha (confirmado).
- Premissa: `ConsultaFalhou` não revoga nada do sistema (D6). Pessoa sem
  acessos conclui com `revogados = []` (D8).
