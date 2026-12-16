# Plano de implementação: Trilha de auditoria

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto da F01 instalado (`uv sync`); nenhuma dependência nova.
- `.env` com `GOOGLE_API_KEY` e `MODELO_AGENTE` (modelo de desenvolvimento) para subir a API; nenhuma chamada ao modelo nesta feature.
- Para o cenário de reinício: `uv run esteira-api` em `http://localhost:8000`.

**Referências ADK consultadas:**
- skill `adk-agent-builder`, `references/callbacks-and-plugins.md`: `BasePlugin` (`google.adk.plugins.base_plugin`), registro em `App(plugins=[...])`, contrato "devolver `None` para não interferir".
- skill `adk-architecture`, `references/architecture-runner-roles.md`: eventos produzidos pelo Runner e o momento do `on_event_callback`.
- Código instalado (`google-adk` 2.16.1): `.venv/Lib/site-packages/google/adk/plugins/base_plugin.py` (assinaturas de `on_event_callback`, `after_tool_callback`, `on_run_error_callback`) e `google/adk/events/event.py` (`Event.output`, `Event.author`, `Event.node_info.path`). Confirme a assinatura de cada callback antes de escrever.

**Onde ficam as garantias tocadas por esta feature:**

| Garantia / requisito | Arquivo | Função |
|---|---|---|
| Trilha persistida e sobrevivendo a reinício | `esteira/persistencia/trilha.py` | `registrar_etapa`, `listar_trilha` |
| A gravação nunca interrompe o pedido | `esteira/auditoria/gravador.py` | `GravadorTrilha.registrar` |
| Pedido extraído gravado explicitamente (não depende do plugin) | `esteira/auditoria/etapas.py` | `Etapa.PEDIDO_EXTRAIDO`, usada pela F05 |
| Caminho no grafo registrado pelo plugin | `esteira/auditoria/plugin.py` | `PluginTrilha.on_event_callback` |

Cada step abaixo é um commit verde, feito por TDD (teste vermelho primeiro).

---

### Etapa 1: Gravação

**1. Vocabulário e horário com fuso** - Criar o pacote `esteira/auditoria/` com o vocabulário de etapas e trocar o horário gravado na trilha para o fuso local com milissegundos, ajustando os testes existentes ao novo formato (ver spec, seções 3 e 5).

**2. Gravador tolerante a falhas** - Implementar o gravador que registra e lista as etapas de um pedido e que, quando a gravação falha, só registra o erro no log da aplicação (ver spec, "Error Handling").

**3. Executor usando o gravador** - Fazer o serviço de pedidos gravar `pedido_recebido`, `pedido_concluido` e `pedido_falhou` pelo gravador, montado na composição da API.

### Etapa 2: Plugin do ADK

**4. Plugin da trilha** - Implementar o plugin que grava a saída de cada nó, cada chamada de ferramenta e os erros de execução, com o detalhe resumido, sem nunca alterar os eventos (ver spec, seção 3).

**5. Plugin no App** - Registrar o plugin no `App` retomável na composição, de forma que o pedido processado pelo nó provisório mostre a etapa do nó na trilha.

### Etapa 3: Registro

**6. Atualização do progresso** - Registrar o andamento em `docs/F04-trilha-de-auditoria/implementation-progress.md` e o estado da F04 em `docs/prd_progress.json`.
