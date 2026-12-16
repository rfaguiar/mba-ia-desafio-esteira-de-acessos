# Spec: Documentação e verificação da entrega

Complexidade: **medium**. A feature não muda o comportamento da esteira. Ela
entrega o `README.md` da entrega, o roteiro automatizado do avaliador
(`scripts/fluxo_avaliador.py` e o pacote `scripts/avaliador/`) e os gates que
impedem o README e o repositório de saírem do que o `DESAFIO.md` exige.

## 1. Visão técnica (Technical Overview)

**O quê.** Três entregas:

1. **README da entrega.** O `README.md` hoje é uma cópia do enunciado, que já
   está preservado em `DESAFIO.md`. Ele passa a ter quatro seções, nesta ordem:
   - **Arquitetura**: o grafo do workflow, cada nó e o agente, com o motivo de
     cada escolha;
   - **Garantias**: para cada uma das cinco, o arquivo, a função e um trecho
     literal do código, e por que ela não depende do modelo;
   - **Como rodar**: pré-requisitos, variáveis do `.env`, comandos dos dois
     serviços da Nimbus, comando da API, modelos de desenvolvimento e de
     validação, e como rodar o roteiro do avaliador;
   - **Limitações do ADK**: o problema e o contorno de cada limitação
     encontrada.

   Antes das seções, um parágrafo curto apresenta o projeto e aponta para o
   `DESAFIO.md`.
2. **Roteiro do avaliador num clone limpo.** O script
   `scripts/fluxo_avaliador.py`:
   - clona o repositório num diretório temporário;
   - monta o `.env` a partir do `.env.example`, como no passo 1;
   - roda `uv sync`;
   - sobe os dois serviços da Nimbus e a API como subprocessos;
   - executa os passos de 1 a 12 do `DESAFIO.md`, inclusive a parada e a nova
     subida da API no passo 7;
   - grava um relatório em
     `docs/F08-documentacao-e-verificacao-da-entrega/verificacao-<ts>.md`.
3. **Gates de entrega.**
   - `tests/test_readme.py` confere que cada referência da seção Garantias
     aponta um arquivo, uma função e um trecho que existem.
   - `tests/test_segredos.py` confere que nenhum segredo está versionado.
   - O gate das pastas protegidas passa a comparar com o commit do repositório
     base (`9acdff9`), não com a `origin/main`.

**Por quê.** O `DESAFIO.md` corrige pelo README (passo 12) e pelo fluxo do
avaliador executado num clone limpo (passos 1 a 12). Um README escrito à mão
envelhece quando o código muda. Por isso as referências da seção Garantias
são conferidas por teste, no mesmo commit que muda o código. O fluxo do
avaliador passa por três processos, pelo modelo real e por um reinício da API.
Executado à mão, não é repetível. O script torna a verificação final
reproduzível e deixa um registro auditável. Ele também serve ao usuário para
repetir a verificação contra o fork, depois do merge.

**Escopo.**

*Incluído:*
- `README.md` novo, com as quatro seções e as referências conferidas por teste.
- Pacote `scripts/avaliador/`, com conferências puras, gestão de processos,
  passos do roteiro, conferência do README e relatório, e o ponto de entrada
  `scripts/fluxo_avaliador.py`.
- Testes TDD da lógica determinística do roteiro: conferências do registro, do
  estado, do objeto do contrato e da trilha, conferência do README e
  montagem do `.env` do clone.
- `tests/test_readme.py` (gate sobre o README real) e `tests/test_segredos.py`.
- Ampliação dos gates de lint, formatação e isolamento para `scripts/`, no
  contrato e no `.github/workflows/quality-gates.yml`. A comparação das pastas
  protegidas passa a usar o commit base `9acdff9`.
- A execução registrada do roteiro com o modelo de validação
  (`gemini-3.8-flash`), com o relatório versionado na pasta da feature.
- Entradas da F08 em `docs/prd_progress.json` e no
  `implementation-progress.md`.

*Consome (Consumes):*
- F06: os arquivos e trechos das garantias 1 a 4 e o grafo da admissão
  (`esteira/politica.py`, `esteira/workflow/provisionamento.py`,
  `esteira/workflow/grafo.py`, `esteira/sistemas/`).
- F07: os arquivos e trechos da garantia 5 e o roteamento do desligamento
  (`esteira/workflow/desligamento.py`, `esteira/workflow/revogacao.py`).
- Os diários `implementation-progress.md` da F05 à F07 (limitações do ADK) e
  `docs/F05-.../medicao-modelos.md` (modelos escolhidos).

*Fornece (Provides):* o README da entrega e o comando reproduzível
`uv run python scripts/fluxo_avaliador.py`, que devolve código 0 quando os
passos de 1 a 12 passam.

*Fora do escopo:*
- Qualquer mudança de comportamento em `esteira/`. Se o roteiro encontrar uma
  falha da esteira, a correção é um `fix(F0x)` à parte, e a F08 não reescreve
  a garantia.
- Testes ponta a ponta dentro de `uv run pytest tests`. A guarda de rede
  continua proibindo as portas 8000, 8100 e 8765 e o Gemini. O roteiro roda
  fora do pytest.
- Deploy, interface visual e seções extras do README (Testes, Verificação),
  por decisão da entrevista.

## 2. Impacto na arquitetura (Architecture Impact)

Arquivos afetados:
- Novos: `scripts/__init__.py`, `scripts/avaliador/__init__.py`,
  `scripts/avaliador/conferencias.py`, `scripts/avaliador/readme.py`,
  `scripts/avaliador/processos.py`, `scripts/avaliador/clone.py`,
  `scripts/avaliador/passos.py`, `scripts/avaliador/relatorio.py`,
  `scripts/fluxo_avaliador.py`, `tests/avaliador/`, `tests/test_readme.py` e
  `tests/test_segredos.py`.
- Alterados: `README.md`, `.github/workflows/quality-gates.yml`,
  `docs/prd_progress.json` e `docs/F08-.../implementation-progress.md`.
- Sem mudança: `esteira/`, `dados/`, `nimbus/`, `testes/`, `pyproject.toml`
  (nenhuma dependência nova: `httpx` já está no projeto) e `uv.lock`.

```mermaid
graph TD
    CLI["scripts/fluxo_avaliador.py"] --> CL["avaliador/clone.py: git clone e .env"]
    CLI --> PR["avaliador/processos.py: sobe e para serviços"]
    CLI --> PA["avaliador/passos.py: passos 1 a 12"]
    PA --> CF["avaliador/conferencias.py: regras puras"]
    PA --> RM["avaliador/readme.py: confere Garantias"]
    PA --> HTTP["httpx: API 8000 e sistemas 8100"]
    PA --> VER["subprocesso: uv run nimbus-verificar"]
    PA --> GIT["subprocesso: git no clone"]
    CLI --> REL["avaliador/relatorio.py"]
    REL --> MD["docs/F08-.../verificacao-ts.md"]
    TR["tests/test_readme.py"] --> RM
    TR --> README["README.md"]
    TS["tests/test_segredos.py"] --> GIT2["git ls-files e git grep"]
```

O código de `scripts/` não importa nada de `esteira/` nem de `nimbus/`. Ele
trata a esteira como o avaliador trata: por HTTP, pelo `nimbus-verificar`
como subprocesso e pela leitura de arquivos do clone. Assim o roteiro mede a
entrega como caixa-preta.

## 3. Decisões técnicas (Technical Decisions)

| Decisão | Escolha | Alternativa considerada | Trade-off |
|---|---|---|---|
| Execução do fluxo do avaliador | Script que gerencia os três processos no clone, inclusive o reinício do passo 7 | Script sem gerenciar processos, ou checklist manual | Mais código de processo, mas a verificação é repetível e roda sem intervenção humana |
| Origem do clone | Padrão: o repositório local no `HEAD` commitado, por `git clone <raiz> <tmp>`. Com `--origem <caminho ou URL>` e `--ref <branch ou SHA>`, repete contra o fork | Sempre o fork no GitHub | Antes do merge, verifica o commit da branch. Só o que está versionado entra no clone (sem `.env`, sem `var/`). O relatório registra a origem e o SHA |
| Modelo da execução registrada | `--modelo` grava `MODELO_AGENTE` no `.env` do clone. A execução que fecha a F08 usa `gemini-3.8-flash`, e os ciclos de correção usam o `MODELO_AGENTE` do `.env` (desenvolvimento) | Usar sempre o modelo de desenvolvimento | Cerca de 20 a 30 min por execução final e consumo da cota de validação, mas segue o `AGENTS.md` (seção 10) e a medição da F05 |
| Referência das garantias no README | Link relativo ao arquivo, nome da função e bloco de código copiado literalmente, sem números de linha | Âncora de linha ou permalink por SHA | O trecho é conferido por teste e não envelhece com linhas deslocadas. O leitor procura a função no arquivo |
| Formato parseável da seção Garantias | Cada garantia é um `### Garantia N — <título>`, seguido de uma linha `**Onde:** [<caminho>](<caminho>), função \`<nome>\``, de um bloco ```` ```python ```` com o trecho e de um parágrafo `**Por que não depende do modelo:**`. Uma garantia pode ter mais de um par Onde e trecho | Texto livre conferido à mão | O formato rígido permite o gate automático |
| Regra de "trecho existe" | Cada linha não vazia do bloco, sem espaços nas pontas, aparece no arquivo como linha (também sem espaços nas pontas), na mesma ordem e de forma contígua, desconsiderando as linhas vazias. Uma linha `...` no bloco marca um corte e quebra a contiguidade | Substring exata do bloco | Tolera a indentação do recorte e ainda garante que o trecho é real |
| Regra de "função existe" | O arquivo contém `def <nome>(` ou `async def <nome>(`, inclusive aninhada, ou `class <nome>` | Importar o módulo e inspecionar | Não executa código da solução e funciona com as funções internas das fábricas `criar_nos_*` |
| Comparação das pastas protegidas | `git diff --exit-code 9acdff9 -- dados nimbus testes`. `9acdff9` é o primeiro commit do fork e o `HEAD` de `devfullcycle/...` | `origin/main` | Compara com o repositório base de verdade, como pede o passo 12. A constante fica num lugar só (`scripts/avaliador/__init__.py`), e o teste e o roteiro a reutilizam |
| Segredos | `.env` fora do `git ls-files`. Nenhum arquivo versionado casa com o formato de chave do Google (`AIza` seguido de 35 caracteres). Se existir um `.env` local, o valor de `GOOGLE_API_KEY` não aparece em nenhum arquivo versionado. No `.env.example`, `GOOGLE_API_KEY` e `MODELO_AGENTE` estão vazios | Só conferir o `.env` | Pega a chave colada por engano em qualquer arquivo. O valor nunca é impresso, nem no teste nem no relatório |
| Parada da API no passo 7 | No Windows, `CREATE_NEW_PROCESS_GROUP` e `CTRL_BREAK_EVENT`. No POSIX, `start_new_session=True` e `SIGINT` no grupo. Após 20 s, `kill` no grupo | `terminate()` direto | Equivale ao Ctrl+C do avaliador e alcança o Python filho do `uv run`. O fallback evita processo órfão segurando a porta |
| Prontidão dos serviços | Sistemas: `GET :8100/admin/falhas` responde `200`. Diretório: a porta 8765 aceita TCP. API: `GET :8000/pedidos/__inexistente__` responde `404`. Espera de até 120 s cada | Dormir um tempo fixo | Robusto a máquinas lentas e ao primeiro `uv sync` |
| Portas ocupadas | Antes de clonar, o script confere 8000, 8100 e 8765. Se alguma estiver ocupada, sai com código 2 e nomeia a porta | Tentar assim mesmo | Evita testar os serviços de outro diretório (o de desenvolvimento) em vez do clone |
| Timeout HTTP do roteiro | 900 s nas rotas `/pedidos` e 30 s nas rotas `/admin` | O padrão do `httpx` (5 s) | O `gemini-3.8-flash` levou até 228 s por pedido na F05, e uma pergunta ao RH soma rodadas |
| Falha de um passo | O roteiro para no primeiro passo que falha (os passos dependem do estado deixado pelos anteriores), grava o relatório com o passo, a conferência e a evidência, para os processos e sai com código 1 | Continuar | Evita falhas em cascata que escondem a primeira |
| Limpeza | Ao fim, sempre para os processos. O diretório temporário é apagado, a menos que se passe `--manter-clone`. O caminho do clone vai para o relatório | Deixar tudo | Não deixa portas presas. `--manter-clone` ajuda a investigar uma falha |
| Seções extras do README | Só as quatro (as três obrigatórias e as Limitações do ADK). O roteiro aparece como um parágrafo em Como rodar | Seções de Verificação e Testes | README enxuto, por decisão da entrevista |

### Premissas e decisões da entrevista

- Os quality gates da F07 continuam, ampliados para `scripts/`, e ganham três
  mudanças: a base `9acdff9` nas pastas protegidas, o teste do README e o
  teste de segredos (confirmado pelo usuário).
- O roteiro é um script que gerencia os processos e clona o repositório local
  no commit atual, com `--origem` e `--ref` opcionais (confirmado).
- A execução registrada que fecha a F08 usa o `gemini-3.8-flash`. Os ciclos
  de correção usam o modelo de desenvolvimento do `.env` (confirmado).
- As garantias são citadas com link, função e trecho, sem números de linha
  (confirmado).
- O README tem só as três seções obrigatórias e as Limitações (confirmado).
- Premissa: o `.env` de origem fica, por padrão, na raiz do repositório local
  (`--env` muda o caminho). O roteiro copia o `.env.example` do clone para o
  `.env` do clone e preenche só `GOOGLE_API_KEY` e `MODELO_AGENTE` com os
  valores do `.env` de origem (o `MODELO_AGENTE` vem de `--modelo`, se
  informado). As demais variáveis ficam como no exemplo.
- Premissa: as limitações do ADK no README são as registradas nos diários da
  F05 e da F06, além da ausência de `create_request_input_response` pública:
  a F05 monta `types.FunctionResponse` direto. A F07 não trouxe limitação
  nova.
- Premissa: os nomes dos passos do relatório seguem a numeração do
  `DESAFIO.md`, de 1 a 12.

## 4. Visão dos componentes (Component Overview)

| Caminho | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `README.md` | Alterado (substituído) | Documento da entrega | Arquitetura com diagrama Mermaid do grafo (o mesmo da docstring de `esteira/workflow/grafo.py`), tabela de nós com o motivo, o agente extrator e o `output_schema`. Garantias de 1 a 5 no formato parseável. Como rodar. Limitações do ADK. Link para o `DESAFIO.md` |
| `scripts/__init__.py` | Novo | Torna `scripts` importável pelos testes | Vazio |
| `scripts/avaliador/__init__.py` | Novo | Constantes compartilhadas | `COMMIT_BASE = "9acdff9"`, as portas, os URLs e os textos dos pedidos dos passos 2 a 10 |
| `scripts/avaliador/conferencias.py` | Novo | Regras puras do avaliador | `problemas_do_objeto(corpo)` (os cinco campos, `situacao`, `pendencia` e `acessos`). `escritas(registro)`. `sobreposicoes_entre_sistemas(registro)`. `duplicados(registro)`. `um_por_recurso(estado)` (cada canal com `registros == 1`, cada papel com `atribuicoes == 1`). `sem_acessos(estado)`. `tem_sensiveis(estado)`. `problemas_da_trilha(itens, etapas_exigidas)` (lista ordenada por `horario`, itens com `horario`, `etapa` e `detalhe`) |
| `scripts/avaliador/readme.py` | Novo | Conferência do README | `secoes(texto)`. `referencias_de_garantias(texto)`, que devolve as garantias com caminho, função e trecho. `conferir_readme(texto, raiz)`, que devolve a lista de problemas (seção faltando, menos de cinco garantias, arquivo inexistente, função não definida, trecho não encontrado). Usado pelo teste e pelo passo 12 |
| `scripts/avaliador/clone.py` | Novo | Preparação do clone | `clonar(origem, ref, destino)` e `sha(destino)`. `montar_env(exemplo, origem_env, modelo)`, função pura que devolve o texto do `.env`. `ler_env(caminho)`, que nunca registra valores |
| `scripts/avaliador/processos.py` | Novo | Processos do clone | `Servico` (nome, comando, porta, prontidão). `subir(servico, cwd)`, `parar(processo)` (Ctrl+C equivalente e fallback), `portas_ocupadas(portas)` e `aguardar_pronto(...)`. Grava stdout e stderr de cada serviço em `<clone>/var/logs/<nome>.log` |
| `scripts/avaliador/passos.py` | Novo | Os passos de 1 a 12 | Uma função por passo, que recebe o contexto (cliente HTTP, clone, ids dos pedidos anteriores) e devolve `ResultadoPasso` (número, título, `ok`, conferências com evidência curta). O passo 7 chama `parar` e `subir` da API. O passo 11 lê `<clone>/var/diretorio-consultas.log`. O passo 12 roda git no clone e `conferir_readme` |
| `scripts/avaliador/relatorio.py` | Novo | Relatório markdown | `montar_relatorio(execucao)`, função pura com origem, ref, SHA, modelo, início, fim, uma tabela de passos e as conferências de cada passo. Nunca inclui a chave |
| `scripts/fluxo_avaliador.py` | Novo | Ponto de entrada | `argparse` com `--origem`, `--ref`, `--env`, `--modelo`, `--manter-clone` e `--saida`. Orquestra o clone, `uv sync`, a subida, os passos, o relatório e a limpeza. Sai com 0 (tudo ok), 1 (um passo falhou) ou 2 (pré-condição: portas ocupadas, `.env` ausente ou sem chave, clone falhou) |
| `tests/avaliador/__init__.py` | Novo | Pacote de testes | — |
| `tests/avaliador/test_conferencias.py` | Novo | TDD das regras puras | Ver seção 7 |
| `tests/avaliador/test_readme_conferencia.py` | Novo | TDD do conferidor do README | Ver seção 7 |
| `tests/avaliador/test_clone.py` | Novo | TDD de `montar_env` | Ver seção 7 |
| `tests/avaliador/test_relatorio.py` | Novo | TDD do relatório | Ver seção 7 |
| `tests/test_readme.py` | Novo | Gate sobre o README real | `conferir_readme(README.md, raiz)` sem problemas. Garantias 2 e 4 citam arquivos da F06. Garantia 5 cita `esteira/workflow/desligamento.py` |
| `tests/test_segredos.py` | Novo | Gate de segredos | `.env` não versionado, sem chave do Google versionada, valor do `.env` local ausente dos arquivos versionados e `.env.example` sem valores nos segredos |
| `.github/workflows/quality-gates.yml` | Alterado | CI | Inclui `scripts` no lint, na formatação e no isolamento, e compara as pastas protegidas com `9acdff9` |

**Onde fica cada garantia (o que o README cita):**

| Garantia | Arquivo | Função |
|---|---|---|
| 1. A política decide | `esteira/politica.py`. `esteira/workflow/provisionamento.py` | `calcular_acessos`. `calcular` (nó `calcular_acessos`). O agente só tem `PedidoExtraido` em `esteira/agente/extrator.py` |
| 2. Nada sensível sem o gestor | `esteira/workflow/provisionamento.py`. `esteira/workflow/grafo.py` | `pedir_aprovacao` (`RequestInput`) e `aplicar_decisao`. `criar_app_adk` (`ResumabilityConfig`) |
| 3. Uma vez só | `esteira/sistemas/retentativa.py`. `esteira/sistemas/chat.py`. `esteira/sistemas/nuvem.py` | `executar_com_retentativa`. `chave_idempotencia`. `atribuir` (consulta antes de criar) |
| 4. Paralelo | `esteira/workflow/grafo.py` | `criar_workflow` (fan-out por tupla e `JoinNode`) |
| 5. Desligamento sem sobra | `esteira/workflow/desligamento.py`. `esteira/politica.py`. `esteira/workflow/revogacao.py` | `planejar`, `revogar_nuvem`. `uniao_desligamento`. `consolidar_revogacao` |

## 5. Contratos da API (API Contracts)

A F08 não cria nem muda rotas. O roteiro exercita o contrato do `DESAFIO.md`
como cliente:

| Rota | Uso no roteiro | Conferência |
|---|---|---|
| `POST :8000/pedidos` | Passos 2, 3, 5, 7, 8, 9 e 10 | `201`. `problemas_do_objeto` vazio. `situacao` esperada |
| `POST :8000/pedidos/{id}/respostas` | Passos 4, 6 e 7 | `200` e o mesmo objeto. Repetir a resposta no passo 7 devolve `409` |
| `GET :8000/pedidos/{id}` | Passo 7, depois do reinício | `200` e pendência de aprovação ainda aberta |
| `GET :8000/pedidos/{id}/trilha` | Passo 11 | `200`. Lista ordenada com `pedido_extraido`, `decisao_gestor` e `chamada_sistema` |
| `POST :8100/admin/reset` | Passo 1 (uma vez) | `200` |
| `POST :8100/admin/falhas` | Passos 8, 9 e 10 | `200` |
| `GET :8100/admin/estado?email=` | Passos 1, 3, 4, 5, 8 e 9 | Formato `{email, times_github, canais:[{canal, registros}], papeis_nuvem:[{papel, atribuicoes}]}` |
| `GET :8100/admin/registro` | Passos 2, 4 e 8 | Itens com `sistema`, `operacao`, `alvo`, `status`, `efeito`, `inicio` e `fim` |

Interface de linha de comando:

```
uv run python scripts/fluxo_avaliador.py [--origem <caminho|URL>] [--ref <branch|SHA>]
                                         [--env <caminho do .env>] [--modelo <nome>]
                                         [--manter-clone] [--saida <pasta do relatório>]
```

Exemplo de cabeçalho do relatório:

```markdown
# Verificação do fluxo do avaliador — 2026-12-16T18-00-00Z

- Origem: `C:/.../mba-ia-desafio-esteira-de-acessos` · Ref: `HEAD` · SHA: `abc1234`
- Modelo: `gemini-3.8-flash`
- Resultado: **12/12 passos ok**

| Passo | Título | Resultado | Duração |
|---|---|---|---|
| 1 | Ambiente limpo e estado inicial do Marcos | ok | 95 s |
```

## 6. Modelo de dados (Data Model)

Não se aplica. A F08 não toca no SQLite da solução. O roteiro usa o `var/` do
próprio clone, que é descartado no fim.

## 7. Estratégia de testes (Testing Strategy)

TDD para a lógica determinística do roteiro e do README. A gestão de
processos e os passos com HTTP não têm teste unitário: são validados pela
execução real do roteiro. Nenhum teste abre rede: a guarda de rede do
`tests/conftest.py` continua valendo.

| Arquivo | Tipo | Alvo |
|---|---|---|
| `tests/avaliador/test_conferencias.py` | Unidade | `scripts/avaliador/conferencias.py` |
| `tests/avaliador/test_readme_conferencia.py` | Unidade | `scripts/avaliador/readme.py` sobre textos e arquivos temporários (`tmp_path`) |
| `tests/avaliador/test_clone.py` | Unidade | `montar_env` |
| `tests/avaliador/test_relatorio.py` | Unidade | `montar_relatorio` |
| `tests/test_readme.py` | Gate | O `README.md` real |
| `tests/test_segredos.py` | Gate | Os arquivos versionados (`git ls-files`, `git grep`) |

| Função de teste | Descrição | Asserções |
|---|---|---|
| `test_objeto_completo_sem_problemas` | Corpo com os cinco campos válidos | Lista vazia |
| `test_objeto_sem_campo_aponta_o_campo` | Falta `acessos` | Um problema que cita `acessos` |
| `test_objeto_situacao_fora_do_enum` | `situacao = "ok"` | Problema citando `situacao` |
| `test_pendencia_aprovacao_exige_id_tipo_mensagem` | Pendência sem `mensagem` | Problema |
| `test_sobreposicao_entre_sistemas_diferentes` | Duas escritas de sistemas diferentes que se cruzam | Um par devolvido |
| `test_sem_sobreposicao_quando_em_fila` | Escritas encadeadas (fim antes do início da seguinte) | Nenhum par |
| `test_leituras_sao_ignoradas` | `operacao` `listar_*` sobreposta | Nenhum par |
| `test_duplicados_encontra_efeito_duplicado` | Registro com um `duplicado` | Um item |
| `test_um_por_recurso_rejeita_dois_registros` | Canal com `registros: 2` | Falso |
| `test_sem_acessos_estado_vazio` | Estado vazio e estado com e-mail | Verdadeiro e falso |
| `test_estado_sem_sensiveis` | Sem `infraestrutura` nem `deploy-producao` | Falso em `tem_sensiveis` |
| `test_trilha_fora_de_ordem` | `horario` decrescente | Problema |
| `test_trilha_sem_etapa_exigida` | Sem `decisao_gestor` | Problema citando a etapa |
| `test_readme_sem_secao` | Sem `## Garantias` | Problema citando a seção |
| `test_readme_menos_de_cinco_garantias` | Quatro garantias | Problema |
| `test_readme_arquivo_inexistente` | Caminho que não existe | Problema citando o caminho |
| `test_readme_funcao_nao_definida` | Função ausente do arquivo | Problema |
| `test_readme_funcao_aninhada_e_async` | `async def` indentada dentro de outra | Sem problema |
| `test_readme_trecho_com_indentacao_diferente` | Trecho com outra indentação | Sem problema |
| `test_readme_trecho_inexistente` | Linha alterada | Problema |
| `test_readme_trecho_com_corte` | `...` entre duas partes reais | Sem problema |
| `test_montar_env_preenche_chave_e_modelo` | Exemplo e origem | Texto com os dois valores, demais linhas iguais |
| `test_montar_env_modelo_sobrescreve` | `modelo="x"` | `MODELO_AGENTE=x` |
| `test_montar_env_sem_chave_erro` | Origem sem `GOOGLE_API_KEY` | Exceção |
| `test_relatorio_tabela_de_passos` | Dois passos (um ok, um falhou) | Linhas da tabela e "1/2 passos ok" |
| `test_relatorio_nao_vaza_chave` | Execução cujo contexto tem a chave | A chave não aparece no texto |
| `test_readme_real_sem_problemas` | README da raiz | `conferir_readme` vazio |
| `test_readme_cita_f06_e_f07` | Garantias 2, 4 e 5 | Caminhos de `provisionamento.py`, `grafo.py` e `desligamento.py` presentes |
| `test_env_nao_versionado` | `git ls-files .env` | Vazio |
| `test_nenhuma_chave_google_versionada` | `git grep -E "AIza[0-9A-Za-z_-]{35}"` | Sem resultado |
| `test_valor_do_env_local_nao_versionado` | Pula se não houver `.env` | `git grep -F` sem resultado |
| `test_env_example_sem_valores_secretos` | `.env.example` | `GOOGLE_API_KEY=` e `MODELO_AGENTE=` vazios |

Validação ponta a ponta: `uv run python scripts/fluxo_avaliador.py` com os
serviços de desenvolvimento parados. Durante os ciclos de correção, roda com o
modelo do `.env`. A execução registrada roda com `--modelo gemini-3.8-flash`.

## Error Handling

| Situação | Comportamento |
|---|---|
| Porta 8000, 8100 ou 8765 ocupada | Código 2, mensagem com a porta, nada clonado |
| `.env` de origem ausente ou sem `GOOGLE_API_KEY` | Código 2, mensagem sem valor |
| `git clone` ou `uv sync` falha | Código 2, com o stderr resumido no relatório |
| Serviço não fica pronto em 120 s | Código 1 no passo 1, com o caminho do log do serviço no relatório |
| Pedido demora mais que 900 s | O passo falha com "timeout" e a evidência. Os processos são parados |
| `nimbus-verificar` sai com código diferente de 0 | O passo falha. O stdout do verificador entra na evidência |
| API não para em 20 s no passo 7 | `kill` no grupo, aviso no relatório, e o passo segue |
| Exceção inesperada | Relatório parcial gravado, processos parados, código 1 |
| README fora do formato | `tests/test_readme.py` e o passo 12 listam cada problema |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD | Onde está na spec |
|---|---|
| Consumes (F06, F07) | Seção 1 (Consome) e tabela "Onde fica cada garantia" |
| Capabilities: README com três seções | Seções 1 e 4 (`README.md`) e decisões de formato |
| Capabilities: limitações do ADK e modelo de validação | Seção 1 e premissas |
| Capabilities: verificação num clone limpo | `scripts/avaliador/` e `scripts/fluxo_avaliador.py` |
| Capabilities: `git diff` das pastas e nenhuma chave | Decisões (commit base, segredos) e `tests/test_segredos.py` |
| Experience 1 (seguir Como rodar sem outra fonte) | O roteiro sobe tudo com os comandos documentados |
| Experience 2 (cada referência abre um arquivo existente) | `scripts/avaliador/readme.py` e `tests/test_readme.py` |
