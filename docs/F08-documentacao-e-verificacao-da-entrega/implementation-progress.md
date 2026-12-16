# Progresso da implementação: F08, Documentação e verificação da entrega

Branch: `feature/F08-documentacao-e-verificacao-da-entrega`. Nenhuma dependência
nova (`httpx` já estava no `pyproject.toml`) e nenhuma mudança em `esteira/`,
`dados/`, `nimbus/` ou `testes/`. O código de `scripts/avaliador/` não importa
`esteira` nem `nimbus`: trata a entrega como caixa-preta (HTTP,
`uv run nimbus-verificar` como subprocesso e arquivos do clone).

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Pacote do roteiro e regras do contrato | `4b38453` feat(F08): adiciona conferências puras do roteiro do avaliador | feito (TDD) |
| 2 | Conferidor do README | `bd38066` feat(F08): adiciona conferidor das garantias do README | feito (TDD) |
| 3 | Montagem do `.env` e relatório | `0be8fbc` feat(F08): adiciona montagem do .env do clone e relatório do roteiro | feito (TDD) |
| 4 | README | `d0a6c27` docs(F08): substitui o README pelo documento da entrega | feito |
| 5 | Gate do README | `a3b475d` test(F08): adiciona gate do README sobre as referências das garantias | feito |
| 6 | Gate de segredos e CI | `a46f192` test(F08): adiciona gate de segredos e amplia o CI para scripts | feito |
| 7 | Clone e processos | `845ed3b` feat(F08): adiciona subida, prontidão e parada dos serviços do clone | feito |
| 8 | Passos de 1 a 12 | `c291f02` feat(F08): adiciona os passos 1 a 12 do fluxo do avaliador; `dfc0765` fix(F08): tira o nome do arquivo do diretório do passo 12 | feito |
| 9 | Ponto de entrada | `3f73e3b` feat(F08): adiciona o ponto de entrada do roteiro do avaliador | feito |
| 10 | Execução do roteiro | relatório versionado nesta pasta (ver abaixo) | ver "Execuções do roteiro" |
| 11 | Progresso | este arquivo e `docs/prd_progress.json` | feito |

## Interface entregue

- `uv run python scripts/fluxo_avaliador.py [--origem] [--ref] [--env] [--modelo] [--manter-clone] [--saida]`:
  sai com 0 (12/12), 1 (passo falhou) ou 2 (porta ocupada, `.env` sem chave,
  clone ou `uv sync` falhou). Portas ocupadas: sai antes de clonar e sem relatório.
- `scripts/avaliador/__init__.py`: `COMMIT_BASE = "9acdff9"`, portas, URLs,
  textos dos pedidos e falhas dos passos 2 a 10, estado inicial do Marcos.
- `scripts/avaliador/conferencias.py`: `problemas_do_objeto`, `escritas`,
  `sobreposicoes_entre_sistemas`, `duplicados`, `um_por_recurso`, `sem_acessos`,
  `tem_sensiveis`, `problemas_da_trilha`.
- `scripts/avaliador/readme.py`: `secoes`, `referencias_de_garantias`,
  `funcao_definida`, `trecho_presente`, `conferir_readme`.
- `scripts/avaliador/clone.py`: `ler_env`, `montar_env`, `clonar`, `sha`, `preparar_env`.
- `scripts/avaliador/processos.py`: `Servico` (`SISTEMAS`, `DIRETORIO`, `API`),
  `subir`, `aguardar_pronto`, `parar`, `portas_ocupadas`, `ambiente_do_clone`, `cauda`.
- `scripts/avaliador/passos.py`: `passo_1` a `passo_12`, `executar_passo`.
- `scripts/avaliador/relatorio.py`: `Conferencia`, `ResultadoPasso`, `Execucao`, `montar_relatorio`.
- Gates: `tests/test_readme.py`, `tests/test_segredos.py` e `tests/avaliador/`.
  O CI (`.github/workflows/quality-gates.yml`) inclui `scripts` no lint, na
  formatação e no isolamento, compara as pastas protegidas com `9acdff9` e
  roda `uv lock --check`.

## Decisões e desvios

- O conferidor do README aceita a referência a uma função interna das
  fábricas (`calcular`, `pedir_aprovacao`, `revogar_nuvem`): a regra é
  textual (`def`/`async def`/`class`, inclusive aninhada), como diz a spec.
- O README cita mais trechos do que a tabela da spec: Garantia 2 também cita
  `responder` (`esteira/workflow/executor.py`, o `409`); Garantia 3 também cita
  `_classificar_escrita`; Garantia 4 também cita `criar_nos_provisionamento`
  (o `JoinNode`). Todos conferidos pelo gate.
- `montar_relatorio` recebe `segredos` e troca cada valor por `***`, além de
  nunca receber a chave como campo: as evidências trazem trechos de logs.
- Num passo que falha, o relatório traz as últimas linhas do log de cada
  serviço do clone (os logs somem com o clone apagado).
- O passo 5 também roda `nimbus-verificar --sem-sensiveis` enquanto a
  aprovação está pendente: é a prova de que os não sensíveis já existem.
- O passo 12 procura o nome do arquivo do diretório com o ponto escapado,
  porque o gate "sem leitura do diretório" busca o nome literal em `scripts/`.
- As execuções de desenvolvimento gravaram o relatório fora do repositório
  (`--saida` no scratchpad); só a execução registrada fica versionada aqui.
- Processos do clone recebem o ambiente sem `VIRTUAL_ENV` e sem as variáveis
  da esteira, para que o `.env` do clone (e o `--modelo`) valha.

## Execuções do roteiro

Todas no `HEAD` commitado `dfc0765`, com as portas 8000, 8100 e 8765 livres
antes e depois de cada execução e o clone temporário apagado no fim. A chave
não aparece em nenhum relatório.

| # | Modelo | Resultado | Causa da falha | Relatório |
|---|---|---|---|---|
| 1 | `gemini-3.5-flash-lite` | 3/4 (passo 4) | Gemini `503 UNAVAILABLE` ("high demand") nas 3 tentativas de extração da resposta "É do time de Dados" → `falhou` | fora do repositório |
| 2 | `gemini-3.5-flash-lite` | 1/2 (passo 2) | Gemini `503 UNAVAILABLE` na extração da Carla | fora do repositório |
| 3 | `gemini-3.5-flash-lite` | **12/12** | — | [`verificacao-2026-12-16T15-35-16Z.md`](verificacao-2026-12-16T15-35-16Z.md) |
| 4 | `gemini-3.8-flash` | 1/2 (passo 2) | Gemini `503 UNAVAILABLE` na extração da Carla | fora do repositório |
| 5 | `gemini-3.8-flash` | 1/2 (passo 2) | Gemini `503 UNAVAILABLE` na extração da Carla | fora do repositório |
| 6 | `gemini-3.8-flash` | 6/7 (passo 7) | Gemini `503 UNAVAILABLE` na extração do Tiago | [`verificacao-2026-12-16T15-49-55Z.md`](verificacao-2026-12-16T15-49-55Z.md) |

- A execução 3 (modelo de desenvolvimento) passou os 12 passos em cerca de
  4 min: sobreposição entre os 6 pares de sistemas no passo 2, pendência do
  Tiago intacta depois do Ctrl+C e da nova subida da API no passo 7, `409` sem
  escrita nova, nenhum `duplicado` com chat `indisponivel` e nuvem
  `grava_e_falha` no passo 8, Priscila intacta no passo 9, desligamento com
  e-mail fora do ar no passo 10, trilha do Tiago com `pedido_extraido`,
  `decisao_gestor` e `chamada_sistema` no passo 11 e as conferências do
  repositório no passo 12.
- A execução 6 (modelo de validação) passou os passos 1 a 6 em cerca de
  28 min (o passo 4, com duas respostas ao RH, levou 1001 s). No passo 7 o
  Gemini respondeu `503 UNAVAILABLE` nas três tentativas de extração do
  pedido do Tiago, e o pedido terminou em `falhou` antes de criar qualquer
  acesso. A cota não acabou: o erro é de sobrecarga do modelo.
- Os relatórios das execuções que falharam no passo 2 foram movidos para fora
  do repositório; o da execução 6 fica versionado como registro da tentativa
  com o modelo de validação. A evidência de 12/12 é o relatório da execução 3,
  com o modelo de desenvolvimento.

## Falha da esteira encontrada pelo roteiro (para um fix à parte)

- **Sintoma:** em janelas de sobrecarga do Gemini (`503 UNAVAILABLE`, "This
  model is currently experiencing high demand"), o pedido termina em
  `falhou` com "modelo não devolveu um pedido válido após 3 tentativas".
  Aconteceu nos dois modelos, em 5 de 6 execuções.
- **Causa:** `extrair` (`esteira/workflow/entendimento.py`) repete o agente
  `MAX_TENTATIVAS = 3` vezes, seguidas e sem espera, e trata o `503`
  transitório do modelo como qualquer outro erro. A F07 já tinha registrado o
  mesmo sintoma numa rodada.
- **Não contornado aqui:** a F08 não muda `esteira/`, e o roteiro não repete
  pedidos nem ignora o `falhou`. A correção sugerida é um `fix(F05)`:
  espera com backoff entre as tentativas de `extrair` quando o erro do modelo
  é transitório (`503`/`429`/`UNAVAILABLE`), sem LLM em laço infinito (um
  limite de tempo total). Depois do fix, repetir a execução registrada:
  `uv run python scripts/fluxo_avaliador.py --modelo gemini-3.8-flash`.

## Verificação

- `uv run pytest tests`: 416 passaram. `uv run pytest tests/test_guarda_de_rede.py`: 13 passaram. `uv run pytest testes`: 10 passaram.
- `uv run pytest tests/test_readme.py tests/test_segredos.py`: 9 passaram (o teste do valor do `.env` local rodou, não foi pulado).
- `ruff check` e `ruff format --check` em `esteira tests scripts`: sem apontamentos. `uv lock --check`: ok.
- `git grep` de `import nimbus`/`from nimbus` em `esteira tests scripts` e do nome do arquivo do diretório em `esteira scripts`: vazios. `git diff --exit-code 9acdff9 -- dados nimbus testes`: vazio.
- `CLI-FLUXO-02`: com um processo escutando na 8100, o roteiro saiu com código 2, citou a porta 8100 e não criou relatório.

## Fix-runner — ciclo 1 (CLI-FLUXO-01)

- **Situação do item:** `CLI-FLUXO-01` ficou `BLOCKED` no
  `eval-report-2026-12-16T16-22-08Z.md` porque a cota diária gratuita do
  `gemini-3.8-flash` acabou no passo 8 (`429 RESOURCE_EXHAUSTED`, volta em
  cerca de 15 h). Nenhum código resolve a cota; este ciclo não chamou esse
  modelo. A repetição do roteiro fica para depois do reset da cota:
  `uv run python scripts/fluxo_avaliador.py --modelo gemini-3.8-flash`.
- **Correção da falha registrada acima:** `esteira/agente/retentativa.py`
  (novo, puro) classifica a falha do extrator. Passageira = `5xx` do Gemini
  (`ServerError` 500/502/503/504), `429` cuja dica `RetryInfo.retryDelay`
  cabe no tempo restante, `TimeoutError` e `httpx.TimeoutException`/
  `NetworkError`. No `google-adk` 2.16.1 a falha chega ao `extrair` como
  `DynamicNodeFailError`, com o `google.genai.errors.ServerError`/`ClientError`
  original em `.error` (o `429` vem como `_ResourceExhaustedError`, subclasse
  de `ClientError`); o código classifica pelo `.code`.
- `extrair` (`esteira/workflow/entendimento.py`): falha passageira espera o
  backoff da `PoliticaModelo` (exponencial `2·2^(n−1)` s com teto de 30 s e
  jitter entre metade e o valor cheio; ao menos a dica do `429`) e repete sem
  gastar uma das `MAX_TENTATIVAS = 3`. Limite por rodada: 6 esperas e 120 s
  no total; esgotado, a falha volta ao caminho comum. Erro definitivo, cota
  diária (dica maior que o tempo restante), resposta vazia e JSON inválido
  seguem como antes: contam como tentativa e repetem sem espera. A política
  entra por `DependenciasEntendimento.politica_modelo` (padrão), com `dormir`
  e `sortear` injetáveis para os testes.
- Sem variável de ambiente nova: os limites são padrões da `PoliticaModelo`.
- Testes: `tests/agente/test_retentativa.py` (classificação, dica, backoff,
  jitter, limites) e cinco casos novos em `tests/workflow/test_entendimento.py`
  com o `LlmFalso` lançando `ServerError 503` e `ClientError 429` e um
  `dormir` falso (sem espera real).
- README, "Limitações do ADK": item novo sobre a sobrecarga passageira do
  Gemini e o contorno.

## Encerramento

- **Avaliação final:** [`eval-report-2026-12-16T18-13-30Z.md`](eval-report-2026-12-16T18-13-30Z.md)
  `clean`: 23/23 itens, 10/10 gates e 7/7 critérios verificados.
- **Execução registrada:** depois de trocar a `GOOGLE_API_KEY`, o roteiro com
  `--modelo gemini-3.8-flash` passou os 12 passos em cerca de 6 min no SHA
  `50cf7c4`, já com o backoff do ciclo 1:
  [`verificacao-2026-12-16T18-14-04Z.md`](verificacao-2026-12-16T18-14-04Z.md).
- **Integração:** PR #14 com merge na `main` do fork. A F08 está `done` no
  `docs/prd_progress.json`, e os critérios da F08 estão marcados no `docs/PRD.md`.
- **Pendente fora da F08:** nove critérios de *Cross-Feature Integration* do PRD
  continuam desmarcados. Nenhum eval-report os registra como verificados, embora
  o roteiro 12/12 exercite boa parte deles.
## Auditoria pós-entrega (2026-12-16)

Auditoria completa contra o `DESAFIO.md` (código, testes, roteiro 12/12 num
clone limpo). Três ajustes:

- **`.env.example` sem modelo.** O passo 1 do enunciado copia o exemplo e
  preenche só a chave; com `MODELO_AGENTE` vazio, `uv run esteira-api` parava
  com "Variável obrigatória ausente". O roteiro não pegava isso porque
  preenchia o modelo sozinho. **Correção:** o exemplo traz
  `MODELO_AGENTE=gemini-3.5-flash-lite` (não é segredo) e o roteiro preenche só
  a chave, mantendo o modelo do exemplo salvo `--modelo`; exemplo sem modelo
  vira pré-condição (código 2). Testes: `tests/avaliador/test_clone.py` e
  `tests/test_segredos.py`.
- **Modelo padrão.** O `gemini-3.8-flash` (132 s em média por pedido) arrisca o
  timeout do cliente HTTP do avaliador. O padrão passa a ser o
  `gemini-3.5-flash-lite` (4/4 na medição, cerca de 20 s por pedido no
  roteiro); o `gemini-3.8-flash` fica como alternativa no README.
- **Critérios de integração do PRD.** Os nove itens de *Cross-Feature
  Integration* foram conferidos e marcados: 550 e 552–558 no banco do clone
  do roteiro (sessões, registro, trilha: `pergunta_rh`/`resposta_rh`,
  `acessos_calculados` igual à política, sensíveis e gestor da pendência,
  e-mail da Carla, `chamada_sistema` com status e decisão); 549 no código
  (`Sistemas.de_config`, `abrir_diretorio`, `criar_extrator` lendo a `Config`)
  e em `tests/sistemas/test_fachada.py` e `tests/test_config.py`.

**Verificação:** `uv run python scripts/fluxo_avaliador.py`, sem `--modelo`,
passou os 12 passos no SHA `36477f8` em cerca de 3 min:
[`verificacao-2026-12-16T19-39-08Z.md`](verificacao-2026-12-16T19-39-08Z.md).
`uv run pytest tests`: 441 passed.
