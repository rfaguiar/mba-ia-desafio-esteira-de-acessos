# Plano de implementação: Agente extrator e conferência no diretório

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto das ondas 1 e 2 instalado (`uv sync`). Nenhuma dependência nova: `mcp` (1.30) e `google-adk[db]==2.16.1` já estão no `pyproject.toml`.
- `.env` com `GOOGLE_API_KEY` e `MODELO_AGENTE` com o modelo de **desenvolvimento** (`gemini-2.5-flash-lite`).
- Para a medição e a verificação ponta a ponta: `uv run nimbus-sistemas`, `uv run nimbus-diretorio` e `uv run esteira-api`, a partir da raiz.

**Referências ADK consultadas** (confirme a assinatura no código instalado antes de escrever):
- skill `adk-agent-builder`: `references/llm-agent-nodes.md` (`LlmAgent` com `output_schema`, `mode="single_turn"`, `include_contents="none"`); `references/human-in-the-loop.md` (`RequestInput`, `rerun_on_resume`, `FunctionNode`, resposta pelo cliente); `references/dynamic-nodes.md` (`ctx.run_node`, `run_id` com caractere não numérico, nó chamador com `rerun_on_resume=True`); `references/routing-and-conditions.md` (rotas por dict, `Event(route=...)`); `references/best-practices.md` (`interrupt_id` único por iteração); `references/testing.md` (`FakeLlm(BaseLlm)`).
- skill `adk-architecture`: `references/architecture-checkpoint-resume.md` e `references/architecture-workflow-resumability.md` (retomada por replay; nós concluídos não re-executam).
- Código instalado (`.venv/Lib/site-packages/google/adk/`): `events/request_input.py`; `workflow/utils/_workflow_hitl_utils.py` (`create_request_input_response`; `interrupt_id` = id da chamada `adk_request_input`); `workflow/_llm_agent_wrapper.py` (texto vazio → `output=None`; JSON inválido → exceção de `validate_schema`); `agents/context.py` (`Context.run_node`).

**Onde ficam as garantias tocadas por esta feature** (para o README apontar trechos reais):

| Garantia / requisito | Arquivo | Função |
|---|---|---|
| O modelo só extrai, sem ferramentas e sem acessos (garantia 1) | `esteira/agente/extrator.py` | `criar_extrator`, `PedidoExtraido`, `instrucao` |
| O código confere tudo no diretório, sem chute | `esteira/diretorio/conferencia.py` | `conferir_pedido` |
| Diretório consultado só pelo MCP | `esteira/diretorio/cliente.py` | `ClienteDiretorio`, `abrir_diretorio` |
| Nada criado com `dado_faltante` aberto | `esteira/workflow/grafo.py`, `esteira/workflow/entendimento.py` | `criar_workflow` (a rota `perguntar` não leva a nenhum nó de sistema), `perguntar_rh` |
| Resposta de modelo inválida não vira dado | `esteira/workflow/entendimento.py` | `extrair` (`MAX_TENTATIVAS`) |
| Pendência antiga ou inexistente → `409` | `esteira/workflow/executor.py` | `ServicoPedidos.responder` |
| Pedido extraído gravado explicitamente na trilha | `esteira/workflow/entendimento.py` | `extrair` (`Etapa.PEDIDO_EXTRAIDO`) |

Cada step abaixo é um commit verde, feito por TDD (teste vermelho primeiro). Antes de cada commit, rode `code-simplifier` no que mudou e os gates (`uv run pytest tests`, `ruff check`, `ruff format --check`).

---

### Etapa 1: Base dos testes e diretório

**1. Guarda de rede nos testes** - Acrescentar ao `tests/conftest.py` a guarda `autouse` que recusa conexões fora do loopback e às portas 8000, 8100 e 8765, e um teste que prova a recusa e que o `socketpair` do loop asyncio continua funcionando (ver spec, seção 3, "Guarda de rede"). Confirmar que a suíte atual continua verde.

**2. Normalização** - Criar `esteira/diretorio/normalizacao.py` com as funções puras de normalização de texto, prefixos de time, cargo, nível, tipo e validade do nome da pessoa (ver spec, seções 3 e 7).

**3. Cliente MCP** - Criar `esteira/diretorio/cliente.py` com o `Protocol` `Diretorio`, o `ClienteDiretorio` sobre `mcp.ClientSession` e streamable HTTP, o callback `ao_consultar` e a conversão de falhas em `DiretorioIndisponivel`, testado com sessão falsa. Conferir manualmente, uma vez, contra o `nimbus-diretorio` no ar, que as quatro ferramentas respondem e que o `var/diretorio-consultas.log` cresce.

**4. Conferência** - Criar `esteira/diretorio/conferencia.py` com `conferir_pedido` (admissão e desligamento, fusão com a rodada anterior, faltantes e valores citados inexistentes) e a mensagem única ao RH, com as fixtures `diretorio_falso` no `conftest` (ver spec, seções 3 e 7).

### Etapa 2: Agente extrator

**5. Agente e credenciais** - Criar `esteira/agente/extrator.py` com `PedidoExtraido`, a instrução com o catálogo, `montar_prompt` e `criar_extrator` (agente de turno único, sem ferramentas). Criar também `aplicar_credenciais_gemini` em `esteira/config.py` e a fixture `llm_falso` no `conftest`.

**6. Extração com repetição** - Criar em `esteira/workflow/entendimento.py` o nó `extrair`, que chama o agente por `ctx.run_node` até 3 vezes, trata saída vazia e exceção como tentativa e grava `pedido_extraido`. Antes, confirmar num teste mínimo com `FakeLlm` que a exceção do `output_schema` chega ao nó chamador como exceção capturável e que um `run_id` por tentativa não reaproveita a saída anterior.

### Etapa 3: Grafo e retomada

**7. Grafo de entendimento** - Completar os nós `preparar_extracao`, `conferir`, `perguntar_rh` e `encerrar` e trocar `criar_workflow` pelo grafo da spec (seção 2), com `DependenciasEntendimento` injetadas. O executor passa a separar o pedido parcial do payload da pausa. Os testes de integração rodam com Runner real, `FakeLlm` e `DiretorioFalso`.

**8. Retomada pela API** - Implementar `ServicoPedidos.responder` (`409`, `RespostaInvalida` → `422`, `resposta_rh` na trilha, `FunctionResponse` de `adk_request_input`, processamento compartilhado com `executar_pedido`) e o handler `422` em `esteira/api/erros.py`. Incluir os testes de uma chamada ao modelo por rodada e de retomada com um Runner novo sobre o mesmo banco.

**9. Composição** - Montar em `esteira/app.py` o workflow real (gravador, `abrir_diretorio` com a URL da config, extrator com `MODELO_AGENTE`, credenciais do Gemini) e ajustar os testes da F01/F04 que dependiam do nó provisório. Subir a API com os serviços da Nimbus e conferir à mão os fluxos da Carla e do Rodrigo (Jurídico → Dados), após `POST /admin/reset`, com `GET /admin/registro` sem chamadas de escrita.

### Etapa 4: Medição e registro

**10. Medição de modelos** - Criar `scripts/medir_modelos.py` e rodá-lo uma vez com `gemini-2.5-flash-lite` e `gemini-2.5-flash` contra o diretório no ar, gravando `docs/F05-agente-extrator-e-conferencia-no-diretorio/medicao-modelos.md` com latência, acerto por pedido e a recomendação do modelo de validação.

**11. Atualização do progresso** - Registrar o andamento em `docs/F05-agente-extrator-e-conferencia-no-diretorio/implementation-progress.md` (incluindo as limitações do ADK encontradas, para o README) e o estado da F05 em `docs/prd_progress.json`.
