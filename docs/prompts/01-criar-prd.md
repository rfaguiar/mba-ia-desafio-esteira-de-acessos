# Prompt 01 — Criar o PRD da esteira de acessos

**Uso:** numa conversa nova, na raiz do repositório, envie:

```
Execute @docs/prompts/01-criar-prd.md
```

Rode este prompt **uma vez**. Para revisar o PRD depois, rode de novo: a skill
preserva o estado das features já existentes em `docs/prd_progress.json`.

---

## Papel e objetivo

Você vai produzir o PRD da esteira de acessos da Nimbus, o documento que
alimenta o fluxo PRD → SPEC → IMPLEMENT. O PRD precisa decompor o desafio em
features pequenas, com dependências e ondas (waves) de execução, e trazer os
critérios de aceite que depois viram os contratos de cada feature.

Não escreva código, não crie specs e não altere nada fora de `docs/`.

## Leitura obrigatória antes de começar

1. `AGENTS.md`: regras, stack, proibições, as cinco garantias e o contrato da API.
2. `DESAFIO.md`: o enunciado inteiro. É a fonte de verdade.
3. `dados/politica.json`, para entender a política. Não leia `dados/diretorio.json`:
   o diretório só é consultado por MCP, inclusive na fase de documentação.
4. `pyproject.toml` e a pasta `nimbus/`, só para conhecer os serviços externos.
   Não importe nem altere nada de `nimbus/`.

## Skills

- **`prd-writer`**: conduz o trabalho. Siga as cinco fases dela, inclusive a
  validação interna e a gravação do arquivo de progresso.
- **`spec-driven-development`**: apoio para delimitar o escopo e decompor
  requisitos em capacidades testáveis.
- **`adk-agent-builder`** e **`adk-architecture`**: consulte só para
  confirmar que a decomposição é viável no Google ADK 2 (workflow em grafo,
  ramos paralelos com junção, `RequestInput`, checkpoint e retomada, plugins).
  Não use o fluxo do `agents-cli` (veja a seção 3 do `AGENTS.md`).

Invoque a `prd-writer` com estes parâmetros:

| Parâmetro | Valor |
|---|---|
| `PROJECT_NAME` | Esteira de acessos da Nimbus |
| `OUTPUT_FOLDER` | `docs` |
| `PRD_PATH` | `docs/PRD.md` |
| `PROGRESS_PATH` | `docs/prd_progress.json` |
| `PRODUCT_DESCRIPTION` | O conteúdo integral de `DESAFIO.md`, mais as seções 3 a 9 do `AGENTS.md` |

## Regras que sobrescrevem a skill

- **Idioma:** escreva o PRD em **português**. Isso substitui a instrução da
  `prd-writer` de escrever em inglês. Mantenha a estrutura de nove seções, a
  numeração e os IDs `F01`, `F02`... exigidos pela skill, porque as skills
  seguintes (`spec-writer`, `implement-feature`, `evaluator`) dependem deles.
- **Entrevista enxuta:** o `DESAFIO.md` já responde à maior parte das
  perguntas da fase 2. Não pergunte o que ele já define (problema, público,
  stack, contrato, regras de negócio, fora de escopo). Pergunte, **uma por
  vez**, só o que ficar realmente em aberto: por exemplo, a granularidade das
  features, o modelo Gemini de desenvolvimento e o de validação, e o formato dos
  campos livres (`criados`, `revogados` e os campos extras da pendência de
  aprovação). Para cada pergunta, traga a sua recomendação.
- **Não invente requisitos:** tudo o que não estiver no `DESAFIO.md` nem
  for respondido pelo usuário entra como premissa explícita, marcada como tal.
- **Contrato literal:** rotas, campos, valores de `situacao` e de `tipo` e os
  códigos de status entram no PRD exatamente como no `DESAFIO.md`.

## O que o PRD precisa cobrir

### Critérios de aceite (seção 9)

- Transcreva **todos** os itens de "Critérios de aceite" do `DESAFIO.md`, com
  o mesmo texto, cada um atribuído a uma feature.
- Cada passo de 1 a 12 do "Fluxo do avaliador" precisa estar coberto por pelo
  menos um critério. Indique entre parênteses o passo de origem, como em
  `(passo 8)`.
- Os critérios descrevem comportamento observável pela API, pelo
  `GET /admin/registro`, pelo `GET /admin/estado`, pelo `nimbus-verificar`, pela
  trilha e pelo `var/diretorio-consultas.log`. Não descreva a implementação.

### Garantias como requisitos não funcionais

Cada uma das cinco garantias precisa estar ligada à feature que a implementa,
com o critério que a verifica:

1. A política decide os acessos.
2. Nada sensível sem o gestor.
3. Cada acesso acontece uma vez só.
4. Os quatro sistemas em paralelo.
5. O desligamento não deixa sobra.

Inclua também a trilha de auditoria persistente.

### Decomposição sugerida

A decomposição abaixo é um ponto de partida, não uma imposição. Valide com o
usuário e ajuste se fizer sentido, mas mantenha a fundação separada e as
garantias rastreáveis.

| ID | Feature | Depende de | Garantias e requisitos |
|---|---|---|---|
| F01 | Fundação: `pyproject` com `google-adk` fixado, `config` (`.env` e `.env.example`), persistência SQLite em `var/`, esqueleto FastAPI do contrato com `404`, App e Runner do ADK com sessões persistentes | — | base de tudo |
| F02 | Política e e-mail: cálculo determinístico dos acessos e dos sensíveis a partir de `dados/politica.json`, e a regra do endereço de e-mail | F01 | garantia 1, regra 3 |
| F03 | Clientes dos quatro sistemas: idempotência por sistema, retentativa e reconciliação após `503`, `504` e timeout | F01 | garantia 3 |
| F04 | Trilha de auditoria: gravação persistente, plugin e `GET /pedidos/{id}/trilha` | F01 | requisito 7 |
| F05 | Agente extrator e diretório: `LlmAgent` com `output_schema`, validação por MCP e pendência `dado_faltante` | F01, F04 | requisito 1, regra 5 |
| F06 | Admissão: workflow com quatro ramos paralelos e junção, aprovação de sensíveis com `RequestInput`, resposta pela API, `409` e retomada após reinício | F02, F03, F04, F05 | garantias 1, 2, 3 e 4 |
| F07 | Desligamento: roteamento no grafo, revogação paralela e idempotente com insistência até concluir | F02, F03, F04, F05 | garantia 5 |
| F08 | Entrega: README com Arquitetura, Garantias e Como rodar, e verificação dos passos 1 a 12 num clone limpo | F06, F07 | entregável |

### Dependências e ondas (seção 8)

- Calcule as ondas mecanicamente, como manda a `prd-writer`.
- A F01 é fundação e roda sozinha na primeira onda.
- Registre que, neste projeto, as features de uma mesma onda são implementadas
  **em série**, uma por vez. O desafio é pequeno e compartilha arquivos, e o
  ambiente é Windows, sem o orquestrador de tmux.

### Fora de escopo

Copie a lista "Fora de escopo" do `DESAFIO.md`. Acrescente que os testes
automatizados não são cobrados pelo avaliador, mas o `AGENTS.md` exige TDD na
lógica determinística.

## Entrega deste prompt

1. Crie a branch `feature/prd` a partir da `main` atualizada.
2. Gere `docs/PRD.md` e `docs/prd_progress.json`, com todas as features em
   `pending`.
3. Confira por conta própria:
   - todos os critérios de aceite do `DESAFIO.md` estão no PRD e atribuídos;
   - os passos de 1 a 12 estão cobertos;
   - as ondas batem com a tabela de dependências;
   - nenhum arquivo fora de `docs/` foi alterado (`git status`).
4. Faça o commit `docs: cria PRD e progresso da esteira de acessos`.
5. Faça o push e abra o PR seguindo a regra da seção 13 do `AGENTS.md`:

   ```
   gh pr create --repo rfaguiar/mba-ia-desafio-esteira-de-acessos --base main --head feature/prd ...
   ```

   Confira que a URL devolvida começa com `https://github.com/rfaguiar/`. Não
   faça o merge você mesmo.
6. Termine com um resumo: as features, as ondas, as premissas assumidas e o link
   do PR.
