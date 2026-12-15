# Plano de implementação: Clientes idempotentes dos quatro sistemas

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto da F01 instalado (`uv sync`). `httpx` e `pytest-asyncio` já estão no `pyproject.toml`; nenhuma dependência nova.
- Configuração: `NIMBUS_SISTEMAS_URL` (padrão `http://localhost:8100`), lida só pelo `esteira/config.py`.
- Testes unitários sem serviços. Para conferir o contrato: `uv run nimbus-sistemas` no ar, `POST /admin/reset` antes de cada cenário e conferência do `/admin/registro` (nenhum efeito `duplicado`) e do `/admin/estado`.
- Skills de apoio: `api-idempotency-retry`, `async-python-patterns`, `python-testing-patterns`.

**Referências ADK consultadas:** nenhuma. A F03 não usa o ADK; os clientes são chamados pelos nós de função do workflow na F06/F07.

**Onde ficam as garantias tocadas por esta feature:**

| Garantia / regra | Arquivo | Função |
|---|---|---|
| G3: `503` repete, `504`/timeout reconcilia, backoff e limite | `esteira/sistemas/retentativa.py` | `executar_com_retentativa` |
| G3: e-mail com `409` = sucesso | `esteira/sistemas/email.py` | `ClienteEmail.criar` |
| G3: GitHub com `PUT` idempotente | `esteira/sistemas/github.py` | `ClienteGithub.adicionar` |
| G3: chat com `Idempotency-Key` determinística e consulta prévia | `esteira/sistemas/chat.py` | `chave_idempotencia`, `ClienteChat.adicionar` |
| G3: nuvem consulta antes de cada `POST` | `esteira/sistemas/nuvem.py` | `ClienteNuvem.atribuir` |
| G5 (base): revogações idempotentes (`404` = ok) | `esteira/sistemas/*.py` | `remover` / `revogar` |
| Trilha (base): cada tentativa com status e horários | `esteira/sistemas/modelos.py` | `Tentativa`, `Desfecho` |

Cada step abaixo é um commit verde, feito por TDD (teste vermelho primeiro).

---

### Etapa 1: Núcleo de retentativa

**1. Tipos de tentativa e desfecho** - Criar o pacote `esteira/sistemas/` com os tipos imutáveis de tentativa e desfecho, os vocabulários de resultado e decisão e o horário com fuso. Preparar o sistema falso de testes sobre o transporte simulado do `httpx` (ver spec, seções 4, 5.1 e 7).

**2. Laço de retentativa** - Implementar a política de retentativa e o laço genérico: classificação de status e de erros de transporte, backoff com teto, limite de tentativas, status inesperado sem repetição e aviso de cada tentativa ao callback, sem deixar o callback interromper a operação (ver spec, seção 3 e "Error Handling").

### Etapa 2: Clientes por sistema

**3. Cliente do e-mail** - Implementar criar, remover e consultar a conta, com o conflito tratado como conta já existente e a reconciliação pela listagem de contas.

**4. Cliente do GitHub** - Implementar adicionar e remover membro de time e descobrir em quais times de uma lista a pessoa está, com a reconciliação pela listagem de membros.

**5. Cliente do chat** - Implementar a chave de idempotência determinística, a inclusão com consulta prévia ao canal, a remoção e a descoberta dos canais da pessoa.

**6. Cliente da nuvem** - Implementar a atribuição com consulta antes de cada escrita, a listagem por e-mail e a revogação por id com a ausência tratada como já revogada.

### Etapa 3: Composição

**7. Fachada dos sistemas** - Montar a fachada que cria o cliente HTTP a partir da configuração da F01, expõe os quatro clientes com a mesma política de retentativa e fecha o cliente ao final (ver spec, seção 4).

**8. Atualização do progresso** - Registrar o andamento em `docs/F03-clientes-idempotentes-dos-quatro-sistemas/implementation-progress.md` e o estado da F03 em `docs/prd_progress.json`.
