# Plano de implementação: Política de acessos e regra de e-mail

**Pré-requisitos:**
- Python 3.12 e uv, com o projeto da F01 instalado (`uv sync`).
- Nenhuma dependência nova: só a biblioteca padrão (`json`, `unicodedata`, `pathlib`, `dataclasses`).
- Nenhuma variável de ambiente nova; nenhum serviço da Nimbus precisa estar no ar.
- Leitura permitida: `dados/politica.json`. Proibido: ler `dados/diretorio.json` e importar `nimbus`.

**Referências ADK consultadas:** nenhuma. A F02 não usa o ADK: são funções puras que a F06 e a F07 chamam a partir dos nós de código do workflow.

**Onde ficam as garantias tocadas por esta feature:**

| Garantia / regra | Arquivo | Função |
|---|---|---|
| G1: a política decide o acesso, em código | `esteira/politica.py` | `calcular_acessos` (lê a `Politica` vinda de `carregar_politica`) |
| G2 (base): separação do que exige o gestor | `esteira/politica.py` | `calcular_acessos` (lista `sensiveis`) |
| G5 (base): o que o desligamento revoga | `esteira/politica.py` | `uniao_desligamento` |
| Regra 3 do desafio: endereço de e-mail | `esteira/email.py` | `gerar_email` |
| Proibição: não ler o diretório direto | `tests/test_isolamento.py` | `test_esteira_nao_cita_diretorio_json` |

Cada step abaixo é um commit verde, feito por TDD (teste vermelho primeiro).

---

### Etapa 1: Política em código

**1. Modelo e carga da política** - Criar o módulo da política com os tipos imutáveis, as exceções e a carga validada do arquivo, com o caminho padrão resolvido a partir da raiz do projeto. Versionar as fixtures de política em `tests/fixtures/politica/` (ver spec, seções 3, 4 e 6).

**2. Cálculo dos acessos da admissão** - Implementar o cálculo para um time, um nível e um e-mail, somando os três blocos sem repetir, na ordem definida, separando os sensíveis e recusando time ou nível fora da política (ver spec, seções 3 e 5).

**3. União para o desligamento** - Implementar a união dos times do GitHub e dos canais citados em todos os blocos da política, sem repetir e em ordem de aparição.

### Etapa 2: Regra do e-mail

**4. Geração do endereço** - Criar o módulo do e-mail com a normalização do nome, a escolha do primeiro nome e do último sobrenome e a recusa de nomes incompletos (ver spec, seção 3, "Regra do e-mail").

### Etapa 3: Guardas e registro

**5. Guarda contra leitura do diretório** - Acrescentar ao teste de isolamento a verificação de que nenhum arquivo do pacote cita `diretorio.json`, e o passo equivalente no workflow de quality gates da CI.

**6. Atualização do progresso** - Registrar o andamento em `docs/F02-politica-de-acessos-e-regra-de-e-mail/implementation-progress.md` e o estado da F02 em `docs/prd_progress.json`.
