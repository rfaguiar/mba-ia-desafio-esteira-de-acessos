# Progresso da implementação: F03, Clientes idempotentes dos quatro sistemas

Branch: `feature/F03-clientes-idempotentes-dos-quatro-sistemas`. Nenhuma dependência nova
(`httpx` e `pytest-asyncio` já estavam no projeto). A F03 não usa o ADK.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Tipos de tentativa e desfecho | `db75abb` feat(F03): cria tipos de tentativa e desfecho e o sistema falso de testes | feito |
| 2 | Laço de retentativa | `abf3a5a` feat(F03): implementa o laço de retentativa com reconciliação | feito |
| 3 | Cliente do e-mail | `4d76832` feat(F03): adiciona o cliente do e-mail com 409 como já existente | feito (inclui `ClienteBase`) |
| 4 | Cliente do GitHub | `e490d13` feat(F03): adiciona o cliente do GitHub com PUT idempotente | feito |
| 5 | Cliente do chat | `67d53c4` feat(F03): adiciona o cliente do chat com chave determinística | feito |
| 6 | Cliente da nuvem | `25b022a` feat(F03): adiciona o cliente da nuvem com consulta antes de cada POST | feito |
| 7 | Fachada dos sistemas | `32e0bcf` feat(F03): monta a fachada dos sistemas a partir da configuração | feito |
| 8 | Atualização do progresso | este arquivo e `docs/prd_progress.json` | feito |

## Comportamento observado no `nimbus-sistemas` (lido em `nimbus/sistemas.py`, sem importar)

- Listagens: `GET /email/contas` → `{"contas": [...]}`; `GET /github/times/{t}/membros` →
  `{"membros": [...]}`; `GET /chat/canais/{c}/membros` → `{"registros": [{id, canal, email, ...}]}`;
  `GET /nuvem/papeis?email=` → `{"atribuicoes": [{id, email, papel}]}`.
- `grava_e_falha` aplica o efeito e devolve `504`; `lento` aplica o efeito **antes** da espera,
  então a consulta depois do timeout do cliente já encontra o efeito.
- `DELETE` do chat sempre devolve `204` (mesmo sem registro); `DELETE` do e-mail e da nuvem
  devolvem `404` quando não há o que remover.
- Requisição inválida (ex.: `nao-e-email`) devolve `422` e fica no registro.

## Verificação contra o serviço real

Script de smoke (fora do repositório) exercitou os 19 itens do `contract.md` contra
`uv run nimbus-sistemas`, com `POST /admin/reset` antes de cada cenário: todos passaram e
nenhuma chamada do `/admin/registro` teve efeito `duplicado`. Gates: `pytest` (114 passaram),
`ruff check`, `ruff format --check`, `uv lock --check`, isolamento do `nimbus`, sem leitura do
diretório e `dados/ nimbus/ testes/` sem diferença em relação a `origin/main`.

## Desvios em relação à spec e ao plano

- `executar_com_retentativa(sistema, recurso, passo, politica, ao_tentar)`: o nome da operação
  saiu da assinatura e foi para o `Passo`, que carrega dois nomes (`escrita` e `consulta`), já que
  a mesma operação registra tentativas de escrita e de consulta.
- `ClienteBase` (em `retentativa.py`) concentra `http`, `politica` e os atalhos `_executar` e
  `_consultar` dos quatro clientes. Não estava na spec.
- As consultas avulsas (`email.existe`, `github.times_da_pessoa`, `chat.canais_da_pessoa`,
  `nuvem.listar`) usam `consultar_com_retentativa`: repetem até `200` e, se esgotarem o limite,
  lançam `ConsultaFalhou`. A spec não definia o que fazer quando uma consulta avulsa esgota as
  tentativas (o simulador nunca falha consultas).
- O limite de 30 conta todas as tentativas registradas (consultas e escritas). No chat e na nuvem,
  com falha permanente, isso dá 15 escritas e 15 consultas.
- `httpx.TransportError` fora de timeout e de conexão (ex.: `WriteError`) também é tratado como
  resultado desconhecido, com `erro="leitura"`.
- `chat.remover` também aceita `404` como `nao_encontrado`, por defesa (o simulador devolve `204`).
- Testes extras, além dos listados na spec: `test_modelos.py`, consulta que falha no meio da
  reconciliação, limite configurável, `consultar_com_retentativa`, revogação com id ainda presente
  depois do `504` e `de_config` com `transport` e com política própria.

## Situação final

- Avaliação: clean (17/17 itens, 7/7 ACs, também depois da merge da main), em `eval-report-2026-12-16T00-02-53Z.md`.
- PR: [#5](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/5), com merge na `main` do fork (commit `22020f4`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature marcados na seção 9 do `docs/PRD.md`.
