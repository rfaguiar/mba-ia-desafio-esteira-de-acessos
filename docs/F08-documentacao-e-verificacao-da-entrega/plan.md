# Plano de implementação: Documentação e verificação da entrega

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto das ondas 1 a 4 instalado (`uv sync`).
  Nenhuma dependência nova: `httpx` já está no `pyproject.toml`.
- `git` no PATH. O repositório local contém o commit base `9acdff9`, que é o
  primeiro commit do fork e o `HEAD` de `devfullcycle/...`.
- `.env` na raiz com `GOOGLE_API_KEY` e `MODELO_AGENTE`, este com o modelo de
  **desenvolvimento** (`gemini-3.5-flash-lite`). Na execução registrada do
  roteiro, o modelo de validação (`gemini-3.8-flash`) entra por `--modelo`.
- Para o roteiro, as portas 8000, 8100 e 8765 precisam estar livres: os
  serviços de desenvolvimento ficam parados, porque o roteiro sobe os dele no
  clone.

**Referências ADK consultadas.** A F08 não escreve código ADK, mas o README
descreve o grafo com o vocabulário da versão instalada (`google-adk` 2.16.1):
- Skill `adk-agent-builder`:
  - `references/parallel-and-fanout.md`: fan-out por tupla numa rota e
    `JoinNode`;
  - `references/human-in-the-loop.md`: `RequestInput` pausa só o próprio
    ramo;
  - `references/llm-agent-nodes.md`: `LlmAgent` com `output_schema`;
  - `references/callbacks-and-plugins.md`: `BasePlugin`, que não recebe a
    saída do agente como saída de nó.
- Skill `adk-architecture`:
  - `references/architecture-checkpoint-resume.md` e
    `references/architecture-workflow-resumability.md`: `App` com
    `ResumabilityConfig` e retomada depois de reinício;
  - `references/interface-runner.md`: `Runner` com `DatabaseSessionService`.
- O código de referência é o já entregue: `esteira/workflow/grafo.py` (a
  docstring traz o diagrama) e os diários `implementation-progress.md` da F05
  à F07 (limitações).

**Onde ficam as garantias** (o que o README cita, conferido por
`tests/test_readme.py`):

| Garantia | Arquivo | Função |
|---|---|---|
| 1. A política decide | `esteira/politica.py`, `esteira/workflow/provisionamento.py` | `calcular_acessos`, `calcular` |
| 2. Nada sensível sem o gestor | `esteira/workflow/provisionamento.py`, `esteira/workflow/grafo.py` | `pedir_aprovacao`, `aplicar_decisao`, `criar_app_adk` |
| 3. Uma vez só | `esteira/sistemas/retentativa.py`, `esteira/sistemas/chat.py`, `esteira/sistemas/nuvem.py` | `executar_com_retentativa`, `chave_idempotencia`, `atribuir` |
| 4. Paralelo | `esteira/workflow/grafo.py` | `criar_workflow` |
| 5. Desligamento sem sobra | `esteira/workflow/desligamento.py`, `esteira/politica.py`, `esteira/workflow/revogacao.py` | `planejar`, `revogar_nuvem`, `uniao_desligamento`, `consolidar_revogacao` |

### Etapa 1: Conferências puras do avaliador

**1. Pacote do roteiro e regras do contrato** - Criar o pacote
`scripts/avaliador/` com as constantes compartilhadas (commit base, portas,
URLs e textos dos pedidos). Criar também as conferências puras do objeto do
contrato, do registro (sobreposição entre sistemas e efeito `duplicado`), do
estado consolidado e da trilha, conforme a seção 4 da spec.

**2. Conferidor do README** - Implementar a leitura das seções e das
referências da seção Garantias e a conferência de arquivo, função e trecho,
com as regras de "função existe" e "trecho existe" da seção 3 da spec.

**3. Montagem do `.env` e relatório** - Implementar a função pura que monta o
`.env` do clone a partir do `.env.example` e do `.env` de origem, sem expor
valores. Implementar também a montagem do relatório markdown dos passos.

### Etapa 2: README da entrega e gates

**4. README** - Substituir o `README.md` pelo documento da entrega:
introdução com link para o `DESAFIO.md`, Arquitetura (diagrama do grafo, nós,
agente e motivos), Garantias de 1 a 5 no formato parseável, Como rodar e
Limitações do ADK, com o conteúdo vindo dos diários das features e da medição
de modelos da F05.

**5. Gate do README** - Adicionar o teste que aplica o conferidor ao README
real e exige as referências de arquivos da F06 e da F07.

**6. Gate de segredos e CI** - Adicionar o teste de segredos versionados.
Atualizar o workflow de CI para incluir `scripts` no lint, na formatação e no
isolamento e para comparar as pastas protegidas com o commit base.

### Etapa 3: Roteiro do avaliador num clone limpo

**7. Clone e processos** - Implementar o clone (origem e ref configuráveis,
SHA registrado), a checagem de portas livres e a subida, a prontidão e a
parada dos três serviços no clone, com um equivalente de Ctrl+C no Windows e
no POSIX e um log por serviço.

**8. Passos de 1 a 12** - Implementar um passo por função, seguindo o
`DESAFIO.md`, usando as conferências da etapa 1. O passo 7 reinicia a API, o
passo 11 lê o log do diretório do clone e o passo 12 roda git e o conferidor
do README no clone.

**9. Ponto de entrada** - Implementar `scripts/fluxo_avaliador.py` com as
opções da seção 5 da spec. Ele orquestra o clone, o `uv sync`, os serviços, os
passos, o relatório e a limpeza, com os códigos de saída 0, 1 e 2.

### Etapa 4: Verificação registrada e progresso

**10. Execução do roteiro** - Rodar o roteiro com o modelo de
desenvolvimento até passar e, por fim, a execução registrada com
`--modelo gemini-3.8-flash`, versionando o relatório na pasta da feature. Se
uma falha for da esteira, registrá-la e tratá-la num `fix` à parte, sem
contornar a garantia no roteiro.

**11. Progresso** - Registrar o andamento, a evidência e o relatório final em
`docs/F08-documentacao-e-verificacao-da-entrega/implementation-progress.md`
e o estado da F08 em `docs/prd_progress.json`.
