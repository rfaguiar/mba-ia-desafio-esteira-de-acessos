# Progresso da implementação: F02, Política de acessos e regra de e-mail

Branch: `feature/F02-politica-de-acessos-e-regra-de-e-mail`. Nenhuma dependência nova; a F02 não usa o ADK.

## Etapas do plano

| # | Etapa | Commit | Situação |
|---|---|---|---|
| 1 | Modelo e carga da política | `f47cb64` feat(F02): carrega e valida a política de acessos | feito (inclui as fixtures) |
| 2 | Cálculo dos acessos da admissão | `39e1efe` feat(F02): calcula os acessos da admissão pela política | feito |
| 3 | União para o desligamento | `eb7ce0e` feat(F02): calcula a união da política para o desligamento | feito |
| 4 | Geração do endereço | `3baeb98` feat(F02): gera o endereço de e-mail a partir do nome | feito |
| 5 | Guarda contra leitura do diretório | `ca9bd4f` test(F02): impede leitura direta do diretório no pacote | feito (teste e passo da CI) |
| 6 | Atualização do progresso | este arquivo e `docs/prd_progress.json` | feito |

## Interface entregue

- `esteira.politica`: `CAMINHO_POLITICA`, `SISTEMA_POR_CATEGORIA`, `Acesso` (com `as_dict()`), `AcessosCalculados`, `UniaoDesligamento`, `Bloco`, `Politica`, `PoliticaInvalida`, `ForaDaPolitica(categoria, valor)`, `carregar_politica`, `calcular_acessos` e `uniao_desligamento`.
- `esteira.email`: `DOMINIO`, `NomeInvalido` e `gerar_email`.

## Desvios em relação à spec e ao plano

- A representação em memória ganhou a dataclass `Bloco(email, recursos)`, que não está listada na seção 4 da spec. Os mapeamentos (`por_time`, `por_nivel`, `sensiveis` e os recursos de cada bloco) são `MappingProxyType`, para que a `Politica` seja imutável de fato.
- Na união do desligamento, os itens que só aparecem em `sensiveis` entram ordenados alfabeticamente depois dos que aparecem nos blocos, porque `sensiveis` é guardado como `frozenset`. Sem isso, a ordem variaria entre execuções. Na política oficial, todo sensível já aparece em algum bloco, então a ordem é a de aparição.
- `NomeInvalido` herda de `ValueError`, e os acentos saem por NFKD seguido de codificação ASCII, que descarta as marcas combinantes.
- O teste de isolamento monta a string proibida (`"diretorio" + ".json"`) para não citar o arquivo nem no próprio teste.
- Testes extras, além dos listados na spec: JSON malformado, estrutura inválida parametrizada (e-mail não booleano, item não texto, lista como texto, seção que não é objeto, categoria desconhecida em `sensiveis`), política sem `email`, e união incluindo blocos de nível e `sensiveis`.

## Verificação

- `uv run pytest tests`: 84 testes passaram. `uv run pytest` (os `testes/` do repositório base) continua com 10 passando.
- `uv run ruff check esteira tests` e `uv run ruff format --check esteira tests`: sem apontamentos.
- `uv lock --check`: ok.
- `git grep -nE "^\s*(import nimbus|from nimbus)" -- esteira tests`: vazio.
- `git grep -n "diretorio.json" -- esteira`: vazio. `git grep -n "politica.json" -- esteira/politica.py` encontra o caminho padrão.
- `git diff --exit-code origin/main -- dados nimbus testes`: vazio.
- O guarda foi conferido com um arquivo temporário em `esteira/` citando o diretório: o teste falhou, e voltou a passar depois que o arquivo foi removido.
- Execução manual por `uv run python -c`: `risco`/`pleno` e `plataforma`/`senior` devolveram as listas do contrato, a união bateu com a seção 5 da spec, e as fixtures inválida e ausente lançaram `PoliticaInvalida` citando `por_nivel` e `nao-existe.json`.

## Pendências para o avaliador

- Nenhuma. A F02 não tem rota HTTP nem chamada de rede; a F06 e a F07 consomem estas funções.

## Situação final

- Avaliação: clean (16/16 itens, 8/8 ACs), em `eval-report-2026-12-15T23-03-43Z.md`.
- PR: [#4](https://github.com/rfaguiar/mba-ia-desafio-esteira-de-acessos/pull/4), com merge na `main` do fork (commit `aa2cd63`).
- `docs/prd_progress.json`: `done`.
- Critérios de aceite da feature marcados na seção 9 do `docs/PRD.md`.
