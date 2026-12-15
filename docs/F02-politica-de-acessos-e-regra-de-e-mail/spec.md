# Spec: Política de acessos e regra de e-mail

**Complexidade:** simple

## 1. Visão técnica (Technical Overview)

**O quê.** Criar dois módulos puros no pacote `esteira/`:

- `esteira/politica.py`:
  - carrega `dados/politica.json` numa estrutura imutável (`Politica`);
  - calcula os acessos da admissão para um time e um nível (`todos` + `por_time[time]` + `por_nivel[nivel]`, sem repetir), separados em não sensíveis e sensíveis;
  - calcula a união de todos os times do GitHub e de todos os canais citados na política, para o desligamento.
- `esteira/email.py`: deriva o endereço de e-mail do nome completo (primeiro nome + `.` + último sobrenome, minúsculas, sem acentos, `@nimbus.dev`).

**Por quê.** Estes módulos são a base da Garantia 1: a lista de acessos sai do arquivo de política, aplicada por código, sem nenhuma participação do modelo. Como são funções puras (fora a leitura do arquivo), dá para cobri-los com testes unitários por TDD e citá-los no README como o ponto em que a política decide. A F06 (admissão) e a F07 (desligamento) consomem estas funções. A F02 não expõe rota HTTP nem toca no workflow.

**Escopo.**

**Incluído:**
- Saída para a F06 (Provides):
  - `calcular_acessos(politica, time, nivel, email) -> AcessosCalculados`, com `nao_sensiveis` e `sensiveis` como tuplas de `Acesso(sistema, recurso)`;
  - `gerar_email(nome) -> str`.
- Saída para a F07 (Provides): `uniao_desligamento(politica) -> UniaoDesligamento`, com `times_github` e `canais`.
- `carregar_politica(caminho=CAMINHO_POLITICA) -> Politica`, com validação estrutural do arquivo.
- Exceções de domínio: `PoliticaInvalida`, `ForaDaPolitica` e `NomeInvalido`.
- Testes unitários em `tests/test_politica.py` e `tests/test_email.py`, contra a política real e contra fixtures em `tests/fixtures/politica/`.
- Guarda de isolamento: um teste que impede qualquer referência a `diretorio.json` no pacote `esteira/` e o gate correspondente na CI.

**Entrada (Consumes):** nenhuma feature. A F02 depende da F01 só pela estrutura do pacote, pelo `pyproject.toml` e pela CI. Não lê o `Config`, porque o caminho da política não vem de variável de ambiente.

**Excluído:**
- Validar time, cargo e nível no diretório (F05, via MCP).
- Chamar os sistemas (F03) e orquestrar a admissão e o desligamento (F06 e F07).
- Gravar `acessos_calculados` na trilha (F06, com a gravação da F04).

## 2. Impacto na arquitetura (Architecture Impact)

**Componentes afetados:**
- `esteira/politica.py` (novo)
- `esteira/email.py` (novo)
- `tests/test_politica.py`, `tests/test_email.py` (novos)
- `tests/test_isolamento.py` (alterado: guarda contra `diretorio.json`)
- `tests/fixtures/politica/` (novo)
- `.github/workflows/quality-gates.yml` (alterado: gate "sem leitura do diretório")

```mermaid
graph TD
    A["dados/politica.json"] -->|"carregar_politica"| B["Politica (imutável)"]
    B --> C["calcular_acessos(time, nivel, email)"]
    B --> D["uniao_desligamento()"]
    E["gerar_email(nome)"] --> C
    C --> F["AcessosCalculados: nao_sensiveis + sensiveis"]
    D --> G["UniaoDesligamento: times_github + canais"]
    F -->|"consumido por"| H["F06 workflow de admissão"]
    G -->|"consumido por"| I["F07 workflow de desligamento"]
```

## 3. Decisões técnicas (Technical Decisions)

| Decisão | Abordagem escolhida | Alternativa considerada | Trade-off |
|---|---|---|---|
| Formato da saída | `AcessosCalculados(nao_sensiveis, sensiveis)`, duas tuplas de `Acesso(sistema, recurso)` (dataclasses `frozen`). O sistema é `email`, `github`, `chat` ou `nuvem`, e o recurso do e-mail é o endereço | Dicionário por categoria da política | A F06 usa os itens direto em `acessos.criados` e na pendência de aprovação; o mapeamento categoria → sistema fica num lugar só |
| Mapeamento categoria → sistema | Constante no módulo: `email`→`email`, `times_github`→`github`, `canais`→`chat`, `papeis_nuvem`→`nuvem` | Nomes da política na saída | Um único vocabulário (o do contrato da API) para F03, F06 e F07 |
| Carga da política | `carregar_politica(caminho=CAMINHO_POLITICA)`. O caminho padrão é `Path(__file__).resolve().parents[1] / "dados" / "politica.json"`, e a `Politica` imutável é injetada nas funções de cálculo | Variável `ESTEIRA_POLITICA` no `Config`; `lru_cache` global | Sem variável nova e sem estado global; os testes passam políticas de fixture. A F06 carrega uma vez na composição |
| Representação em memória | `Politica` com `todos`, `por_time` e `por_nivel` (bloco = mapeamento categoria → tupla de recursos; `email` vira tupla vazia ou marcador booleano), `sensiveis` (categoria → frozenset) | Guardar o `dict` cru do JSON | Validação feita na carga, e os cálculos não tratam formato |
| Validação da carga | Falta de `todos`, `por_time`, `por_nivel` ou `sensiveis`, categoria fora das quatro conhecidas, lista com item não-string ou `email` não-booleano → `PoliticaInvalida` com o caminho e o motivo; JSON malformado idem | Aceitar e ignorar o desconhecido | Uma política quebrada falha na subida, não no meio de uma admissão |
| Time ou nível fora da política | `ForaDaPolitica(categoria, valor)`; nunca lista parcial. Bloco presente e vazio (`junior: {}`) é válido | Tratar como bloco vazio | A F06 transforma em `falhou` antes de criar qualquer acesso |
| Ordem e repetição | Ordem fixa por sistema (`email`, `github`, `chat`, `nuvem`); dentro do sistema, primeira ocorrência em `todos` → `por_time` → `por_nivel`; repetidos descartados | Ordenar alfabeticamente | Saída determinística e legível, que bate com a ordem do arquivo |
| Sensível | Item cujo recurso está em `sensiveis[categoria]` da mesma categoria vai para `sensiveis`; o resto vai para `nao_sensiveis`. O e-mail nunca é sensível | — | Regra do `AGENTS.md`, seção 6 |
| União do desligamento | `times_github` e `canais` de todos os blocos (`todos`, cada `por_time`, cada `por_nivel` e `sensiveis`), sem repetir, em ordem de aparição | Só `por_time` | Cobre a política inteira: o que aparece em qualquer bloco é revogado |
| Regra do e-mail | NFKD, remover marcas combinantes, minúsculas; dividir por espaço; em cada parte manter só `[a-z0-9]`; descartar partes vazias; menos de 2 partes → `NomeInvalido`; resultado `<primeira>.<última>@nimbus.dev` | Manter hífen; aceitar nome único | Padrão "nome.sobrenome" sempre; ninguém inventa e-mail de nome incompleto |
| Nome do módulo `email.py` | `esteira/email.py`, conforme a estrutura do `AGENTS.md` | `esteira/endereco_email.py` | Não sombreia a stdlib, porque o import é absoluto (`esteira.email`) e `esteira/` não entra no `sys.path` |

**Premissas (assumptions):**
- Interface decidida na entrevista: itens `{sistema, recurso}`, política injetada, `NomeInvalido` para nome com menos de 2 partes e `ForaDaPolitica` para time ou nível ausente.
- Ordem da saída e união incluindo o bloco `sensiveis`: decisão do spec-writer, sem impacto no verificador, que compara conjuntos.
- A política pode trazer `email: true` em qualquer bloco; basta um bloco com `true` para a pessoa receber o e-mail. Hoje só `todos` tem.
- A F02 não usa o ADK; as skills `adk-agent-builder` e `adk-architecture` não se aplicam a esta feature.
- Convenções herdadas da F01: fixtures em `tests/fixtures/`, dados de teste via `tmp_path`, sem seed e sem mocks externos; testes com `uv run pytest tests`.

## 4. Visão dos componentes (Component Overview)

**Backend:**

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `esteira/politica.py` | Novo | Política em código | Constantes `CAMINHO_POLITICA` e `SISTEMA_POR_CATEGORIA`; dataclasses `Acesso`, `AcessosCalculados`, `UniaoDesligamento`, `Politica`; exceções `PoliticaInvalida` e `ForaDaPolitica`; funções `carregar_politica`, `calcular_acessos` e `uniao_desligamento` |
| `esteira/email.py` | Novo | Regra do endereço | Constante `DOMINIO = "nimbus.dev"`; exceção `NomeInvalido`; função `gerar_email` |

**Testes e CI:**

| Arquivo | Novo/Alterado | Propósito | Responsabilidades |
|---|---|---|---|
| `tests/test_politica.py` | Novo | TDD da política | Perfis de referência, sensíveis, repetição, união, erros de carga e de time/nível |
| `tests/test_email.py` | Novo | TDD do e-mail | Exemplos do PRD, acentos, partículas, apóstrofo, hífen, espaços, nome único |
| `tests/test_isolamento.py` | Alterado | Guarda | Nenhum arquivo de `esteira/` cita `diretorio.json` |
| `tests/fixtures/politica/com-repeticao.json` | Novo | Fixture | Política fictícia com itens repetidos entre blocos e um time `alfa` que não existe na política real |
| `tests/fixtures/politica/invalida.json` | Novo | Fixture | JSON válido sem a seção `por_nivel` |
| `.github/workflows/quality-gates.yml` | Alterado | CI | Passo "Sem leitura do diretório" |

## 5. Interface pública (consumida pela F06 e pela F07)

Não há rota HTTP nova. A interface é Python, importada de `esteira.politica` e `esteira.email`.

| Símbolo | Entrada | Saída | Erros |
|---|---|---|---|
| `carregar_politica(caminho=CAMINHO_POLITICA)` | `Path` do JSON | `Politica` | `PoliticaInvalida` (arquivo ausente, JSON malformado, estrutura inválida) |
| `calcular_acessos(politica, time, nivel, email)` | `Politica`, ids `time` e `nivel` do diretório, e-mail da pessoa | `AcessosCalculados(nao_sensiveis: tuple[Acesso, ...], sensiveis: tuple[Acesso, ...])` | `ForaDaPolitica` (`categoria` = `time` ou `nivel`, `valor`) |
| `uniao_desligamento(politica)` | `Politica` | `UniaoDesligamento(times_github: tuple[str, ...], canais: tuple[str, ...])` | — |
| `gerar_email(nome)` | nome completo | `str` | `NomeInvalido` |
| `Acesso` | — | `sistema: str`, `recurso: str`; `as_dict()` → `{"sistema", "recurso"}` | — |

**Exemplo de saída** (`risco`, `pleno`, `carla.mendes@nimbus.dev`), serializada com `as_dict()`:

```json
{
  "nao_sensiveis": [
    {"sistema": "email", "recurso": "carla.mendes@nimbus.dev"},
    {"sistema": "github", "recurso": "risco"},
    {"sistema": "chat", "recurso": "geral"},
    {"sistema": "chat", "recurso": "avisos"},
    {"sistema": "chat", "recurso": "risco"},
    {"sistema": "nuvem", "recurso": "leitura-basica"},
    {"sistema": "nuvem", "recurso": "risco-leitura"},
    {"sistema": "nuvem", "recurso": "deploy-homolog"}
  ],
  "sensiveis": []
}
```

**Exemplo** (`plataforma`, `senior`): `sensiveis` = `[{"sistema": "github", "recurso": "infraestrutura"}, {"sistema": "nuvem", "recurso": "deploy-producao"}]`; `nao_sensiveis` = e-mail, `github/plataforma`, `chat/geral`, `chat/avisos`, `chat/plataforma`, `nuvem/leitura-basica`, `nuvem/infra-leitura`, `nuvem/deploy-homolog`.

**União** (política real): `times_github` = `pagamentos`, `risco`, `plataforma`, `infraestrutura`, `dados`; `canais` = `geral`, `avisos`, `pagamentos`, `risco`, `plataforma`, `dados`.

## 6. Modelo de dados (Data Model)

Sem tabela nova. A F02 lê `dados/politica.json`, cujo formato esperado é:

| Seção | Tipo | Regra |
|---|---|---|
| `todos` | bloco | obrigatório |
| `por_time` | objeto `time → bloco` | obrigatório |
| `por_nivel` | objeto `nivel → bloco` | obrigatório; bloco pode ser `{}` |
| `sensiveis` | objeto `categoria → lista de recursos` | obrigatório; categorias entre `times_github`, `canais`, `papeis_nuvem` |
| bloco | objeto com chaves opcionais `email` (bool), `times_github`, `canais`, `papeis_nuvem` (listas de string) | outra chave → `PoliticaInvalida` |

## 7. Estratégia de testes (Testing Strategy)

TDD (vermelho → verde → refatorar) nas duas funções puras. Testes sem rede e sem serviços, com `uv run pytest tests`.

| Arquivo de teste | Tipo | Alvo |
|---|---|---|
| `tests/test_politica.py` | Unitário | `esteira/politica.py` |
| `tests/test_email.py` | Unitário | `esteira/email.py` |
| `tests/test_isolamento.py` | Estático | pacote `esteira/` |

**`tests/test_politica.py`:**

| Função | Descrição | Asserções |
|---|---|---|
| `test_carrega_politica_real` | Carga do arquivo padrão | Devolve `Politica` com os 4 times e os 3 níveis |
| `test_risco_pleno` | Perfil de referência | `nao_sensiveis` igual à lista da seção 5; `sensiveis` vazio |
| `test_plataforma_senior_separa_sensiveis` | Perfil com sensíveis | `sensiveis` = `github/infraestrutura` e `nuvem/deploy-producao`; `nao_sensiveis` contém `deploy-homolog` e `infra-leitura` e não contém nenhum sensível |
| `test_pagamentos_junior_bloco_de_nivel_vazio` | Nível sem bloco | Nuvem só `leitura-basica` e `pagamentos-leitura` |
| `test_email_e_o_primeiro_item` | E-mail como recurso | Primeiro item é `Acesso("email", <email recebido>)` |
| `test_sem_repeticao_em_todos_os_perfis` | Repetição | Para cada time × nível da política real, nenhum `Acesso` repetido na união das duas listas |
| `test_remove_repeticao_entre_blocos` | Fixture `com-repeticao.json` | `chat` = `geral`, `avisos`, `alfa`; `nuvem` = `leitura-basica`, `alfa-leitura`, `deploy-homolog` |
| `test_time_fora_da_politica` | Erro | `ForaDaPolitica` com `categoria == "time"` e `valor == "juridico"` |
| `test_nivel_fora_da_politica` | Erro | `ForaDaPolitica` com `categoria == "nivel"` |
| `test_politica_sem_secao_e_invalida` | Fixture `invalida.json` | `PoliticaInvalida` citando `por_nivel` |
| `test_politica_inexistente_e_invalida` | Arquivo ausente | `PoliticaInvalida` citando o caminho |
| `test_categoria_desconhecida_e_invalida` | Política em `tmp_path` com `slack` num bloco | `PoliticaInvalida` |
| `test_uniao_desligamento` | União | `times_github` e `canais` iguais aos da seção 5 |
| `test_as_dict` | Serialização | `{"sistema": ..., "recurso": ...}` |

**`tests/test_email.py`:**

| Função | Descrição | Asserções |
|---|---|---|
| `test_exemplos_do_prd` (parametrizado) | `Carla Mendes`, `José da Silva Souza`, `Ana Côrtes` | `carla.mendes@`, `jose.souza@`, `ana.cortes@nimbus.dev` |
| `test_espacos_extras` | `"  Beatriz   Nunes "` | `beatriz.nunes@nimbus.dev` |
| `test_maiusculas_e_cedilha` | `"JOÃO Conceição"` | `joao.conceicao@nimbus.dev` |
| `test_apostrofo_e_hifen` | `"João D'Ávila"`, `"Ana-Maria Lopes"` | `joao.davila@`, `anamaria.lopes@nimbus.dev` |
| `test_nome_unico_invalido` (parametrizado) | `"Carla"`, `""`, `"   "`, `"'"` | `NomeInvalido` |

**`tests/test_isolamento.py`:**

| Função | Descrição | Asserções |
|---|---|---|
| `test_esteira_nao_cita_diretorio_json` | Busca textual em `esteira/**/*.py` | Nenhum arquivo contém `diretorio.json` |

## Error Handling

| Situação | Comportamento |
|---|---|
| `dados/politica.json` ausente ou ilegível | `PoliticaInvalida("<caminho>: <erro>")` |
| JSON malformado ou estrutura fora da seção 6 | `PoliticaInvalida` com o caminho e o motivo (seção ou chave) |
| Time ou nível sem bloco na política | `ForaDaPolitica(categoria, valor)`, com a mensagem `"<categoria> '<valor>' não existe na política"`; nenhuma lista parcial |
| Nome com menos de 2 partes depois da normalização | `NomeInvalido("<nome>")` |

## Rastreabilidade com o PRD (PRD Traceability)

| Bloco do PRD (F02) | Onde está nesta spec |
|---|---|
| Provides | Seção 1 (Escopo) e seção 5 (Interface pública) |
| Capabilities | Seção 3 (decisões de cálculo, sensível, e-mail) e seção 6 |
| Experience | Seção 5 (como a F06 e a F07 chamam) |
