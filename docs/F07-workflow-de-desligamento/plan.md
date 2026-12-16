# Plano de implementação: Workflow de desligamento

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto das ondas 1 a 4 instalado (`uv sync`).
  Nenhuma dependência nova: `google-adk[db]==2.16.1` e `httpx` já estão no
  `pyproject.toml`.
- `.env` com `GOOGLE_API_KEY` e `MODELO_AGENTE` com o modelo de
  **desenvolvimento**.
- Para a verificação ponta a ponta: `uv run nimbus-sistemas`,
  `uv run nimbus-diretorio` e `uv run esteira-api`, a partir da raiz, com
  `POST /admin/reset` antes de cada cenário.

**Referências ADK consultadas** (confirme a assinatura no código instalado
antes de escrever):
- Skill `adk-agent-builder`:
  - `references/parallel-and-fanout.md`: fan-out por tupla numa rota e
    `JoinNode` com saída por nome de predecessor;
  - `references/routing-and-conditions.md`: rotas por dict em
    `Event(route=...)`;
  - `references/function-nodes.md`: `FunctionNode` assíncrono com `ctx` e
    `node_input`, e `Event(output=..., state=...)`.
- Skill `adk-architecture`: `references/architecture-checkpoint-resume.md`
  (nós concluídos reemitem a saída na retomada, sem re-executar).
- Código instalado (`.venv/Lib/site-packages/google/adk/workflow/_join_node.py`):
  `_requires_all_predecessors = True`. Por isso o desligamento tem uma junção
  própria.
- Prova da F06 no ADK fixado: `tests/workflow/test_padrao_adk.py`.

**Onde ficam as garantias tocadas por esta feature** (para o README apontar
trechos reais):

| Garantia | Arquivo | Função |
|---|---|---|
| 1. A política decide (o que revogar) | `esteira/workflow/desligamento.py` | `planejar_revogacao` (chama `esteira.politica.uniao_desligamento`) |
| 3. Uma vez só (consumida da F03) | `esteira/workflow/desligamento.py` → `esteira/sistemas/*` | `revogar_*` usam `ClienteEmail.remover`, `ClienteGithub.remover`, `ClienteChat.remover` e `ClienteNuvem.revogar` |
| 4. Paralelo com junção | `esteira/workflow/grafo.py` | `criar_workflow` (fan-out de `planejar_revogacao` e `JoinNode` `juntar_desligamento`) |
| 5. Desligamento sem sobra | `esteira/workflow/desligamento.py`, `esteira/workflow/revogacao.py` | `revogar_*` (`DELETE` em toda a união; nuvem por id); `consolidar_revogacao` (`falhou` se sobrar algo) |
| Só a pessoa desligada | `esteira/workflow/desligamento.py` | `planejar_revogacao` (o e-mail vem só de `consultar_colaborador`) |
| Trilha | `esteira/workflow/desligamento.py` | callback `ao_tentar`; gravação de `acessos_encontrados` e `acesso_concluido` |

Cada step abaixo é um commit verde, feito por TDD (teste vermelho primeiro).
Antes de cada commit, rode `code-simplifier` no que mudou e os gates
(`uv run pytest tests`, `uv run ruff check esteira tests`,
`uv run ruff format --check esteira tests`).

---

### Etapa 1: Lógica pura da revogação

**1. Revogados por ramo** - Criar `esteira/workflow/revogacao.py` com
`revogados_do_ramo` e `papeis_revogados`, que transformam o que a consulta
encontrou e os desfechos das remoções em `(revogados, falhas)` no formato
`{sistema, recurso}`, conforme a D4 e a D6 da spec. Testes em
`tests/workflow/test_revogacao.py`.

**2. Consolidação do desligamento** - Acrescentar `consolidar_revogacao` e
`ORDEM_RAMOS_DESLIGAMENTO` em `esteira/workflow/revogacao.py`: ordem fixa dos
sistemas, `criados` vazio, `falhou` com motivo quando há falha ou ramo
ausente. Testes no mesmo arquivo.

**3. Etapa da trilha** - Adicionar `ACESSOS_ENCONTRADOS` ao enum `Etapa` em
`esteira/auditoria/etapas.py` e ajustar `tests/auditoria/test_etapas.py`.

### Etapa 2: Subgrafo de revogação

**4. Nós do desligamento** - Criar `esteira/workflow/desligamento.py` com
`DependenciasDesligamento`, `NosDesligamento` e `criar_nos_desligamento`:
- `planejar_revogacao`, com a união e o plano no `state`;
- os quatro `revogar_*`, que consultam, gravam `acessos_encontrados`, revogam
  em série e gravam `acesso_concluido`;
- `juntar_desligamento`;
- `consolidar_desligamento`.

Usar `registrar_async` na trilha. Testar os nós isolados com o `NimbusFalso`.

**5. Roteamento no grafo** - Em `esteira/workflow/grafo.py`:
- `criar_workflow` recebe `DependenciasDesligamento`;
- a rota `desligamento` de `conferir` vai para `planejar_revogacao`;
- ligar o fan-out, a junção e `consolidar_desligamento → encerrar`.

Em `esteira/workflow/entendimento.py`, remover `MOTIVO_PROVISORIO_F07` e
fazer `encerrar` repassar a saída final, com `falhou` para entrada inesperada.
Trocar o teste provisório de `tests/workflow/test_provisionamento.py` e
atualizar os pontos que montam o workflow (`tests/conftest.py`,
`esteira/app.py`).

**6. Fluxo completo nos testes** - Em `tests/workflow/test_desligamento.py`,
cobrir o pedido inteiro pelo `ServicoPedidos`:
- conclusão sem sobra, com sensíveis incluídos;
- colega intacta;
- `DELETE` em toda a união;
- insistência com `503`, reconciliação depois de `504` e esgotamento das
  tentativas (`falhou` com os revogados parciais);
- trilha;
- pessoa inexistente sem escrita.

Conferir que as suítes da F05 e da F06 continuam verdes.

### Etapa 3: Verificação ponta a ponta e registro

**7. Fluxo do avaliador** - Com os três serviços no ar e `POST /admin/reset`
antes de cada cenário, executar:
- o passo 9 do `DESAFIO.md`: Marcos, verificador `--desligado` e Priscila
  intacta;
- o passo 10: Priscila com o e-mail indisponível 2 vezes;
- o desligamento de `Fulano Inexistente da Silva`.

Conferir no `/admin/registro` que não há `duplicado` e que há sobreposição
entre sistemas. Corrigir divergências com `systematic-debugging`.

**8. Registro do progresso** - Registrar em
`docs/F07-workflow-de-desligamento/implementation-progress.md` o andamento, as
evidências e as limitações do ADK encontradas (para o README). Atualizar o
estado da F07 em `docs/prd_progress.json`.
