# Prompt 02 — Spec e implementação de uma feature ou onda

**Uso:** numa conversa nova, na raiz do repositório, envie:

```
Execute @docs/prompts/02-spec-e-implementacao.md ALVO=<alvo> [MODO=interativo|autonomo] [RETRIES=<n>]
```

| Parâmetro | Obrigatório | Valores | Padrão |
|---|---|---|---|
| `ALVO` | sim | `wave <N>` (ex.: `wave 2`), um ID (`F03`), vários IDs da mesma onda (`F02,F03`) ou o nome da feature como está no PRD (`Política e e-mail`) | — |
| `MODO` | não | `interativo`: a entrevista da `spec-writer` é feita com o usuário. `autonomo`: as recomendações da entrevista são aceitas e registradas como premissas | `interativo` |
| `RETRIES` | não | número máximo de ciclos de correção da `implement-and-evaluate` | `3` |

Exemplos:

```
Execute @docs/prompts/02-spec-e-implementacao.md ALVO=wave 1
Execute @docs/prompts/02-spec-e-implementacao.md ALVO=F06 MODO=autonomo RETRIES=5
Execute @docs/prompts/02-spec-e-implementacao.md ALVO=Desligamento
```

Se `ALVO` não for informado, pare e pergunte. Não escolha a feature por conta
própria.

---

## Papel e objetivo

Para cada feature do `ALVO`, siga **exatamente esta sequência**: primeiro a
spec, depois a implementação. Só comece uma feature quando a anterior estiver
com o PR aberto.

```
para cada feature do ALVO, em ordem:
  1. pré-checagem    → dependências prontas, branch criada
  2. SPEC            → spec-writer gera spec.md, plan.md e contract.md, que passam por validação e commit
  3. IMPLEMENTAÇÃO   → implement-and-evaluate (implement-feature, evaluator e fix-runner)
  4. PR              → no fork, para a main, sem merge próprio
```

Nunca implemente sem os três arquivos da spec. Nunca gere a spec de uma feature
e pule para outra sem implementá-la.

## Leitura obrigatória antes de começar

1. `AGENTS.md`, inteiro.
2. `docs/PRD.md`: a feature, as dependências (seção 8) e os critérios de
   aceite (seção 9).
3. `docs/prd_progress.json`: o estado de cada feature.
4. `DESAFIO.md`: as seções de contrato, de regras e do fluxo do avaliador ligadas
   à feature.

Se `docs/PRD.md` não existir, pare e oriente o usuário a rodar antes o
`docs/prompts/01-criar-prd.md`.

## Passo 0 — Resolver o ALVO

1. Converta o `ALVO` numa lista ordenada de features usando o PRD:
   - `wave <N>`: todas as features daquela onda, por prioridade e depois por ID;
   - IDs: aceite só features da mesma onda; caso contrário, pare e avise;
   - nome: resolva pela seção 6 do PRD; se for ambíguo, liste as candidatas e
     pergunte.
2. Descarte as features com `status` igual a `done` no `prd_progress.json` e
   avise quais foram puladas.
3. Mostre ao usuário a lista final, a ordem e o modo, e siga. No modo
   `interativo`, espere a confirmação.

## Passo 1 — Pré-checagem, para cada feature

- Todas as dependências da feature precisam estar com `status: done` **e** com
  o merge feito na `main` (`git log origin/main`). Se não estiverem, pare essa
  feature e informe o que falta. Não implemente dependência por conta própria.
- A fundação (F01) roda sozinha. As features da mesma onda rodam **em série**.
- Atualize a `main` com `git fetch origin && git switch main && git pull`.
- Crie a branch `feature/F<ID>-<nome-kebab>`, com o mesmo `<nome-kebab>` da
  pasta que a `spec-writer` vai gerar.
- Confira que nada em `dados/`, `nimbus/` e `testes/` difere da `main`.

## Passo 2 — SPEC

Invoque a skill **`spec-writer`** em modo de **uma feature só**, com a entrada:

```
docs/PRD.md F<ID>
```

No modo `autonomo`, acrescente a instrução de aceitar as recomendações da
entrevista e registrá-las como premissas. Não use o modo em lote: neste
fluxo, cada feature vai da spec à implementação antes da próxima.

Diretrizes para a spec:

- **Idioma:** escreva em português, mantendo as seções, os nomes de arquivo e os
  identificadores que a skill exige.
- **Stack e estrutura:** use as seções 3 e 5 do `AGENTS.md`. O pacote é
  `esteira/` e os testes da solução ficam em `tests/`, nunca em `testes/`.
- **ADK 2:** antes de escrever o `plan.md`, confirme as APIs nas skills
  `adk-agent-builder` (workflow em grafo, ramos paralelos e junção, nós de
  função e de agente, `RequestInput`, plugins) e `adk-architecture` (checkpoint
  e retomada, `Runner`, eventos). Não invente nomes de classes. Cite no plano a
  referência consultada.
- **Garantias:** o `plan.md` diz em que arquivo e função cada garantia da
  feature vai ficar, para que o README possa apontar trechos reais depois.
- **Contrato** (`contract.md`):
  - cada item verificável por HTTP na API (`:8000`) ou nos sistemas
    (`:8100/admin/registro`, `/admin/estado`), pelo `uv run nimbus-verificar`
    ou pela trilha;
  - os critérios da seção 9 do PRD atribuídos à feature, todos no Coverage
    Manifest;
  - como pré-requisitos em execução: `uv run nimbus-sistemas`,
    `uv run nimbus-diretorio`, a API e o `POST /admin/reset` antes dos cenários;
  - como configuração: `GOOGLE_API_KEY` e a variável do modelo no `.env`,
    sem valores.
- **Testes:** o plano prevê TDD para a lógica determinística (política, e-mail,
  idempotência e retentativa por sistema, mapeamento do contrato), com `pytest`
  em `tests/` e o comando `uv run pytest tests`.

### Validação da spec, antes de implementar

Confira por conta própria antes de seguir:

- [ ] Os três arquivos existem em `docs/F<ID>-<nome>/`.
- [ ] Nenhum item do contrato contradiz o `DESAFIO.md` (rotas, campos, status,
      `situacao`, `tipo`).
- [ ] O plano não importa `nimbus/`, não lê `dados/diretorio.json` e não deixa
      o modelo decidir acesso.
- [ ] Cada step do plano é pequeno o bastante para virar um commit verde.

Se algum item falhar, corrija a spec com a `spec-writer` antes de seguir. Depois
faça o commit `docs(F<ID>): cria spec, plano e contrato` na branch da feature.

## Passo 3 — Implementação

Antes de implementar, confira o ambiente. Para as features que chamam o
Gemini, o `.env` precisa ter `GOOGLE_API_KEY` e o modelo de **desenvolvimento**,
não o de validação final (seção 10 do `AGENTS.md`).

Invoque a skill **`implement-and-evaluate`** com a entrada:

```
F<ID> max <RETRIES> retries progress-path=docs/prd_progress.json
```

Essa skill roda a `implement-feature` (um commit por fase do plano, com TDD), o
`evaluator` em contexto separado contra o `contract.md` e, em caso de falha, a
`fix-runner`, até o contrato passar ou o limite de ciclos acabar.

Regras durante a implementação:

- Siga o `AGENTS.md`: proibições (seção 4), domínio (6), garantias (7),
  trilha (8) e contrato (9).
- Use as skills de tecnologia conforme o assunto (tabela da seção 12):
  - `adk-agent-builder`, `adk-architecture` e `adk-debug` para o ADK;
  - `fastapi`;
  - `uv` e `ruff`;
  - `api-idempotency-retry`;
  - `async-python-patterns` e `python-testing-patterns`.
- Dependência nova só com `uv add`. O `google-adk` fica com versão exata.
- Para bug ou teste falhando, use a `systematic-debugging`. Antes de declarar
  qualquer coisa pronta, use a `verification-before-completion`: rode o comando
  e veja a saída.
- Antes de cada commit, rode a `code-simplifier` no que acabou de mudar.
- Ao verificar garantias com os serviços no ar, chame `POST /admin/reset` antes
  de cada cenário e confira o `/admin/registro`:
  - nenhum efeito `duplicado`;
  - intervalos sobrepostos entre sistemas diferentes nas admissões.

Se a `implement-and-evaluate` terminar sem sucesso (limite de ciclos ou
circuit breaker), **pare o ALVO inteiro**. Informe os itens que falharam e o
caminho do `eval-report`. Não siga para a próxima feature, porque as seguintes
podem depender desta.

## Passo 4 — PR

O PR é aberto pela própria `implement-and-evaluate` no passo 7 dela. Confira
que ele segue a seção 13 do `AGENTS.md`:

```
gh pr create --repo rfaguiar/mba-ia-desafio-esteira-de-acessos --base main --head feature/F<ID>-<nome> ...
```

- Se a skill não abriu o PR, abra você com o comando acima.
- Confira que a URL começa com `https://github.com/rfaguiar/`. Nunca abra PR,
  issue nem push no `devfullcycle/...`.
- Não aprove nem faça o merge no mesmo contexto da implementação. Quem faz é um
  revisor separado ou o usuário.
- Confira que o `docs/prd_progress.json` e o
  `docs/F<ID>-<nome>/implementation-progress.md` foram atualizados.

Depois passe para a próxima feature do `ALVO`, voltando ao passo 1. Se a
próxima depende de uma feature cujo PR ainda não teve merge, pare e avise.

## Relatório final

Ao terminar o `ALVO`, ou ao parar antes, mostre uma tabela:

| Feature | Spec | Implementação | Ciclos | Eval-report | PR | Situação |
|---|---|---|---|---|---|---|

Depois liste as premissas assumidas no modo `autonomo`, as limitações do ADK
encontradas (que vão para o README) e os próximos passos, como o merge
pendente ou a próxima onda.
