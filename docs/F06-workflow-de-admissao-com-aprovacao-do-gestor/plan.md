# Plano de implementação: Workflow de admissão com aprovação do gestor

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto das ondas 1 a 3 instalado (`uv sync`).
  Nenhuma dependência nova: `google-adk[db]==2.16.1` e `httpx` já estão no
  `pyproject.toml`.
- `.env` com `GOOGLE_API_KEY` e `MODELO_AGENTE` com o modelo de
  **desenvolvimento**.
- Para a verificação ponta a ponta: `uv run nimbus-sistemas`,
  `uv run nimbus-diretorio` e `uv run esteira-api`, a partir da raiz, com
  `POST /admin/reset` antes de cada cenário.

**Referências ADK consultadas** (confirme a assinatura no código instalado
antes de escrever):
- skill `adk-agent-builder`: `references/parallel-and-fanout.md` (fan-out por
  tupla, `JoinNode` com saída por nome de predecessor, só um terminal com
  saída); `references/human-in-the-loop.md` (`RequestInput`,
  `FunctionNode(rerun_on_resume=False)`: a resposta vira a saída do nó;
  resposta pelo cliente com `FunctionResponse` de `adk_request_input`);
  `references/routing-and-conditions.md` (rotas por dict).
- skill `adk-architecture`: `references/architecture-workflow-resumability.md`
  e `references/architecture-checkpoint-resume.md` (retomada por replay dos
  eventos; nós concluídos reemitem a saída e não re-executam).
- Código instalado (`.venv/Lib/site-packages/google/adk/workflow/`):
  `_join_node.py` (`_requires_all_predecessors = True`);
  `_workflow.py` (`_buffer_barrier_trigger`: a junção exige **todos** os
  predecessores `COMPLETED`; `_collect_remaining_interrupts`: a execução
  termina com o nó pausado em `WAITING` depois que os irmãos acabam).

**Onde ficam as garantias tocadas por esta feature** (para o README apontar
trechos reais):

| Garantia | Arquivo | Função |
|---|---|---|
| 1. A política decide | `esteira/workflow/provisionamento.py` | `calcular_acessos` (chama `esteira.politica.calcular_acessos` com time e nível validados) |
| 2. Nada sensível sem o gestor | `esteira/workflow/provisionamento.py` | `pedir_aprovacao` (`RequestInput`), `aplicar_decisao` (só escreve com `aprovado is True`) |
| 2. Pendência com gestor e sensíveis | `esteira/workflow/consolidacao.py` | `montar_aprovacao` |
| 2. Retomada e `409` | `esteira/workflow/executor.py` | `ServicoPedidos.responder` |
| 3. Uma vez só (consumida da F03) | `esteira/workflow/provisionamento.py` → `esteira/sistemas/*` | `ramo_*` usam `ClienteEmail.criar`, `ClienteGithub.adicionar`, `ClienteChat.adicionar` e `ClienteNuvem.atribuir` |
| 4. Paralelo com junção | `esteira/workflow/grafo.py` | `criar_workflow` (fan-out de `calcular_acessos` e `JoinNode` `juntar`) |
| Trilha das chamadas e da decisão | `esteira/workflow/provisionamento.py` | callback `ao_tentar`, `aplicar_decisao` |

Cada step abaixo é um commit verde, feito por TDD (teste vermelho primeiro).
Antes de cada commit, rode `code-simplifier` no que mudou e os gates
(`uv run pytest tests`, `ruff check`, `ruff format --check`).

---

### Etapa 1: Base de teste e lógica pura

**1. Sistemas falsos com estado** - Criar no `tests/conftest.py` o
`NimbusFalso`: os quatro sistemas em memória sobre `httpx.MockTransport`, com
registro de chamadas (início, fim e efeito), latência configurável e falhas
programáveis (`indisponivel` e `grava_e_falha`), além de uma fixture que monta
`Sistemas` sobre ele com espera de retentativa zerada. Testar o próprio falso:
efeito `duplicado` quando a escrita se repete sem idempotência, e falhas que
não afetam as consultas.

**2. Consolidação pura** - Criar `esteira/workflow/consolidacao.py` com
`id_pendencia_aprovacao`, `montar_aprovacao`, `do_sistema`,
`consolidar_resultados` e `criados_parciais` (spec, seções 3 e 4), com os
testes de `tests/workflow/test_consolidacao.py`.

### Etapa 2: Grafo de provisionamento

**3. Prova do padrão no ADK instalado** - Antes do grafo real, escrever um
teste mínimo com dois ramos de fan-out (um que pausa com `RequestInput` e
outro que conclui) convergindo num `JoinNode`. O teste deve confirmar três
coisas: a execução termina com o ramo irmão concluído e a pausa aberta; a
resposta retoma e faz a junção disparar; com um Runner novo sobre o mesmo
SQLite, a junção também dispara sem re-executar o ramo concluído. Se o último
caso falhar, adotar o contorno da spec (resultados no `state`) e registrar a
limitação.

**4. Nós de cálculo e de sistema** - Criar `esteira/workflow/provisionamento.py`
com `DependenciasProvisionamento`, `calcular_acessos` (e-mail, política,
`acessos_calculados`, `state["admissao"]`) e os quatro `ramo_*`. Cada ramo
roda as operações do seu sistema em sequência, grava `chamada_sistema` por
tentativa e `acesso_concluido` por desfecho, e devolve a saída padrão.

**5. Aprovação e consolidação** - Acrescentar `pedir_aprovacao` (passa direto
sem sensíveis, pausa com a pendência de `montar_aprovacao` quando há),
`aplicar_decisao` (`decisao_gestor` e sensíveis com `asyncio.gather` só se
aprovado), o `JoinNode` `juntar` e `consolidar`.

**6. Grafo e roteamento por tipo** - Trocar em `esteira/workflow/entendimento.py`
a rota `completo` de `conferir` pelas rotas `admissao` e `desligamento`, com
`encerrar` mantendo o fim provisório só para o desligamento. Montar em
`esteira/workflow/grafo.py` o grafo da spec (seção 1) e ajustar
`montar_workflow` e os testes que dependiam de `MOTIVO_PROVISORIO_F05`. Cobrir
com os testes de `tests/workflow/test_provisionamento.py`: Carla, Beatriz
(recusa e aprovação), falhas do passo 8, sistema esgotado, sobreposição e
trilha.

### Etapa 3: Executor, API e composição

**7. Executor na aprovação** - Em `esteira/workflow/executor.py`, juntar os
`criados` parciais das saídas dos ramos durante o stream e gravá-los na pausa.
Validar em `responder` a resposta de aprovação (`aprovado` booleano →
`RespostaInvalida`), e ajustar a mensagem do `422` em `esteira/api/erros.py`.
Testar `422` sem efeito, `409` na repetição e a retomada por um Runner novo
sobre o mesmo banco, que cria os sensíveis sem repetir os não sensíveis.

**8. Composição real** - Em `esteira/app.py`, abrir `Sistemas.de_config(config)`
e carregar a política no ciclo de vida, passar as dependências de
provisionamento para `criar_workflow_real` e fechar o `httpx` no
desligamento. Incluir um teste de dois `TestClient` sobre o mesmo banco em
que a pendência de aprovação sobrevive e a resposta conclui o pedido.

### Etapa 4: Verificação ponta a ponta e registro

**9. Fluxo do avaliador** - Com os três serviços no ar e `POST /admin/reset`
antes de cada cenário, executar os passos 2, 4, 5, 6, 7 (com Ctrl+C e
religação da API), 8 e 11 do `DESAFIO.md`. Em cada um, conferir o
`nimbus-verificar`, o `/admin/estado`, e no `/admin/registro` a ausência de
`duplicado` e a sobreposição de sistemas diferentes. Corrigir o que divergir
com `systematic-debugging`.

**10. Registro do progresso** - Registrar em
`docs/F06-workflow-de-admissao-com-aprovacao-do-gestor/implementation-progress.md`
o andamento, as evidências e as limitações do ADK encontradas (para o README).
Atualizar o estado da F06 em `docs/prd_progress.json`.
