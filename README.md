# Esteira de acessos da Nimbus

API em Python com Google ADK 2 (`google-adk==2.16.1`) que recebe pedidos de
**admissão** e **desligamento** em texto livre e os transforma exatamente nos
acessos da política, criados uma única vez nos quatro sistemas da Nimbus
(e-mail, GitHub, chat e nuvem), com aprovação do gestor para o que é sensível.
O enunciado original do desafio, com o contrato da API e o fluxo do avaliador,
está em [DESAFIO.md](DESAFIO.md).

> O modelo lê o pedido, a política decide o acesso e o código garante que ele
> aconteça uma vez só.

## Arquitetura

A API FastAPI (`esteira/api/`) recebe o pedido e o entrega ao `Runner` do ADK
(`esteira/app.py`), que executa um `Workflow` em grafo (`esteira/workflow/grafo.py`)
dentro de um `App` retomável. As sessões ficam no SQLite (`DatabaseSessionService`,
em `var/esteira.db`), junto com os pedidos e a trilha de auditoria. A chamada
HTTP só devolve quando o pedido conclui ou pausa esperando uma resposta humana.

```mermaid
graph TD
    START([START]) --> preparar_extracao
    preparar_extracao --> extrair["extrair (LlmAgent extrator)"]
    extrair --> conferir["conferir (diretório via MCP)"]
    conferir -- perguntar --> perguntar_rh["perguntar_rh (RequestInput dado_faltante)"]
    perguntar_rh --> preparar_extracao
    conferir -- admissao --> calcular_acessos
    conferir -- desligamento --> planejar_revogacao
    calcular_acessos -- provisionar --> ramo_email & ramo_github & ramo_chat & ramo_nuvem & pedir_aprovacao
    pedir_aprovacao["pedir_aprovacao (RequestInput aprovacao)"] --> aplicar_decisao
    ramo_email & ramo_github & ramo_chat & ramo_nuvem & aplicar_decisao --> juntar{{"juntar (JoinNode)"}}
    juntar --> consolidar --> encerrar
    planejar_revogacao -- revogar --> revogar_email & revogar_github & revogar_chat & revogar_nuvem
    revogar_email & revogar_github & revogar_chat & revogar_nuvem --> juntar_desligamento{{"juntar_desligamento (JoinNode)"}}
    juntar_desligamento --> consolidar_desligamento --> encerrar
    conferir -- encerrar --> encerrar([encerrar])
```

### Nós do grafo

| Nó | Arquivo | O que faz | Por que assim |
|---|---|---|---|
| `preparar_extracao` | `esteira/workflow/entendimento.py` | Monta o prompt com o texto do RH e as perguntas e respostas anteriores; lê o catálogo do diretório | O extrator roda sem histórico (`include_contents="none"`): o código decide exatamente o que ele vê |
| `extrair` | `esteira/workflow/entendimento.py` | Chama o agente extrator e valida a saída com `PedidoExtraido`; grava `pedido_extraido` na trilha | Saída vazia ou fora do schema conta como tentativa (até 3), em vez de ser aceita |
| `conferir` | `esteira/workflow/entendimento.py` | Confere tipo, pessoa, time, cargo e nível no diretório pelo MCP e escolhe a rota | Quem valida é o código, não o modelo. Dado faltante ou inexistente só leva a `perguntar_rh` |
| `perguntar_rh` | `esteira/workflow/entendimento.py` | Pausa com `RequestInput` (`dado_faltante`) e volta à extração com a resposta | Nenhum nó de sistema é alcançável com pergunta aberta: nada é criado antes da resposta |
| `calcular_acessos` | `esteira/workflow/provisionamento.py` | Gera o e-mail e calcula os acessos pela política, separando os sensíveis | Nó de código puro: o modelo não participa |
| `ramo_email`, `ramo_github`, `ramo_chat`, `ramo_nuvem` | `esteira/workflow/provisionamento.py` | Criam os acessos não sensíveis de cada sistema | Um ramo por sistema no fan-out: os quatro rodam em paralelo |
| `pedir_aprovacao` → `aplicar_decisao` | `esteira/workflow/provisionamento.py` | Pausa só o próprio ramo até o gestor responder; cria os sensíveis só com `aprovado is True` | O `RequestInput` pausa apenas este ramo, e os ramos irmãos seguem até o fim |
| `juntar` → `consolidar` | `esteira/workflow/provisionamento.py` | `JoinNode` que espera os cinco ramos; consolida `criados` e a situação | O pedido só conclui quando todos os ramos terminam |
| `planejar_revogacao` | `esteira/workflow/desligamento.py` | Monta o plano com o e-mail confirmado no diretório e a união da política | O desligamento revoga tudo o que a política pode ter dado, inclusive os sensíveis |
| `revogar_email`, `revogar_github`, `revogar_chat`, `revogar_nuvem` | `esteira/workflow/desligamento.py` | Removem os acessos de cada sistema (na nuvem, lista por e-mail e remove cada id) | Mesmo fan-out paralelo, com remoções idempotentes (`404` = já removido) |
| `juntar_desligamento` → `consolidar_desligamento` | `esteira/workflow/desligamento.py`, `esteira/workflow/revogacao.py` | Espera os quatro ramos e consolida `revogados`; qualquer remoção que esgota as tentativas vira `falhou` | Junção própria, porque um `JoinNode` exige todos os predecessores |
| `encerrar` | `esteira/workflow/entendimento.py` | Único nó terminal: repassa a saída final; qualquer outra entrada vira `falhou` | Todo caminho termina num ponto só, e o executor lê dali a situação do pedido |

### O agente

Só um agente chama o modelo: o `LlmAgent` `extrator` (`esteira/agente/extrator.py`).
Ele roda em turno único, sem ferramentas, com `temperature=0` e
`output_schema=PedidoExtraido`, que tem apenas `tipo`, `pessoa`, `time`, `cargo`
e `nivel`. A instrução traz o catálogo de times, cargos e níveis lido do
diretório pelo MCP, para o modelo devolver ids em vez de texto livre. O agente
não vê a política, não chama os sistemas e não decide nada: o que ele devolve
é conferido no diretório por código (`esteira/diretorio/`) antes de qualquer
acesso ser calculado.

### Demais componentes

- `esteira/diretorio/`: cliente MCP (`http://localhost:8765/mcp`, streamable
  HTTP) com as ferramentas `listar_times`, `consultar_time`, `listar_cargos` e
  `consultar_colaborador`. O `dados/diretorio.json` nunca é lido.
- `esteira/politica.py` e `esteira/email.py`: funções puras da política
  (`dados/politica.json`) e da regra do endereço de e-mail.
- `esteira/sistemas/`: um cliente `httpx` assíncrono por sistema e a política
  de retentativa comum.
- `esteira/auditoria/` e `esteira/persistencia/`: a trilha (`GET /pedidos/{id}/trilha`)
  é gravada explicitamente pelos nós, mais o `PluginTrilha` do ADK, que registra
  os nós executados e os erros. A saída do agente não chega ao plugin como
  saída de nó, por isso `pedido_extraido` é gravado pelo nó `extrair`.

## Garantias

### Garantia 1 — A política decide o acesso

**Onde:** [esteira/politica.py](esteira/politica.py), função `calcular_acessos`

```python
    blocos = (politica.todos, politica.por_time[time], politica.por_nivel[nivel])
    ...
    for categoria in CATEGORIAS_LISTA:
        recursos = dict.fromkeys(
            recurso for bloco in blocos for recurso in bloco.recursos.get(categoria, ())
        )
        sensiveis_da_categoria = politica.sensiveis.get(categoria, frozenset())
        for recurso in recursos:
            destino = sensiveis if recurso in sensiveis_da_categoria else nao_sensiveis
            destino.append(Acesso(SISTEMA_POR_CATEGORIA[categoria], recurso))
```

**Onde:** [esteira/workflow/provisionamento.py](esteira/workflow/provisionamento.py), função `calcular`

```python
            email = gerar_email(pedido["pessoa"])
            calculados = calcular_acessos(
                dependencias.politica, pedido["time"], pedido["nivel"], email
            )
```

**Onde:** [esteira/agente/extrator.py](esteira/agente/extrator.py), função `criar_extrator`

```python
        tools=[],
        output_schema=PedidoExtraido,
```

**Por que não depende do modelo:** o agente só devolve `{tipo, pessoa, time, cargo, nivel}`
pelo `output_schema` e não tem ferramentas. O nó de código `calcular_acessos`
soma `todos`, `por_time[time]` e `por_nivel[nivel]` de `dados/politica.json`
sem repetir. Time e nível chegam a esse nó só depois de conferidos no diretório
por código. Não há caminho em que o texto do modelo vire um item da lista.

### Garantia 2 — Nada sensível sem o gestor

**Onde:** [esteira/workflow/provisionamento.py](esteira/workflow/provisionamento.py), função `pedir_aprovacao`

```python
    async def pedir_aprovacao(ctx: Context, node_input: dict[str, Any]) -> Any:
        """Sem sensíveis passa direto; com sensíveis pausa só este ramo."""
        if not node_input["sensiveis"]:
            return {"aprovado": None}
        ...
        return RequestInput(
            interrupt_id=pendencia_id, message=mensagem, payload={**payload, "pedido": pedido}
        )
```

**Onde:** [esteira/workflow/provisionamento.py](esteira/workflow/provisionamento.py), função `aplicar_decisao`

```python
            if aprovado is True:
                por_sistema = [do_sistema(sensiveis, s) for s in SISTEMAS]
```

**Onde:** [esteira/workflow/grafo.py](esteira/workflow/grafo.py), função `criar_app_adk`

```python
        resumability_config=ResumabilityConfig(is_resumable=True),
```

**Onde:** [esteira/workflow/executor.py](esteira/workflow/executor.py), função `responder`

```python
        if (
            registro.situacao != "aguardando_resposta"
            or pendencia is None
            or pendencia.get("id") != pendencia_id
        ):
            raise PendenciaInexistente(pendencia_id)
```

**Por que não depende do modelo:** os sensíveis vêm da seção `sensiveis` da
política, separados em código por `calcular_acessos`. O único nó que os
escreve é `aplicar_decisao`, alcançado só depois da resposta ao `RequestInput`,
e ele só escreve com `aprovado is True` (booleano validado pela API). Os ramos
não sensíveis seguem em paralelo enquanto a pausa dura. O `App` é retomável e
as sessões ficam no SQLite, então a pausa sobrevive a um reinício da API. Uma
resposta a pendência que não é a aberta recebe `409` sem tocar na sessão.

### Garantia 3 — Cada acesso acontece uma vez só

**Onde:** [esteira/sistemas/retentativa.py](esteira/sistemas/retentativa.py), função `_classificar_escrita`

```python
    if chamada.erro == "conexao" or chamada.status == 503:
        return "repetir", None
    if chamada.erro is not None or chamada.status == 504:
        return "reconciliar", None
```

**Onde:** [esteira/sistemas/retentativa.py](esteira/sistemas/retentativa.py), função `executar_com_retentativa`

```python
            desconhecido = desconhecido or decisao == "reconciliar"
            consultar = passo.consultar_antes or decisao == "reconciliar"
```

**Onde:** [esteira/sistemas/chat.py](esteira/sistemas/chat.py), função `chave_idempotencia`

```python
def chave_idempotencia(pedido_id: str, canal: str, email: str) -> str:
    return f"{pedido_id}:{canal}:{email}"
```

**Onde:** [esteira/sistemas/nuvem.py](esteira/sistemas/nuvem.py), função `atribuir`

```python
            efeito_feito=lambda r: any(a["papel"] == papel for a in _atribuicoes(r)),
            resultado_do_efeito="criado",
            consultar_antes=True,
```

**Por que não depende do modelo:** a retentativa é código determinístico, sem
LLM no laço. `503` significa que nada foi feito e a escrita é repetida; `504`,
timeout ou erro de leitura significam resultado desconhecido, e a próxima
ação é uma consulta, nunca uma nova escrita às cegas. Cada sistema tem a sua
estratégia: no e-mail `409` é sucesso, no GitHub o `PUT` é idempotente, no chat
toda tentativa leva a mesma `Idempotency-Key` determinística e na nuvem, que
não tem chave, toda atribuição consulta `GET /nuvem/papeis?email=` antes de criar.

### Garantia 4 — Os quatro sistemas em paralelo

**Onde:** [esteira/workflow/grafo.py](esteira/workflow/grafo.py), função `criar_workflow`

```python
                    ROTA_PROVISIONAR: (*prov.ramos, prov.pedir_aprovacao),
                    ...
            ((*prov.ramos, prov.aplicar_decisao), prov.juntar),
            ...
                {ROTA_REVOGAR: desl.ramos, ROTA_ENCERRAR: nos.encerrar},
            ...
            (desl.ramos, desl.juntar),
```

**Onde:** [esteira/workflow/provisionamento.py](esteira/workflow/provisionamento.py), função `criar_nos_provisionamento`

```python
        ramos=tuple(FunctionNode(func=ramo(s), name=f"ramo_{s}") for s in SISTEMAS),
        ...
        juntar=JoinNode(name="juntar"),
```

**Por que não depende do modelo:** o paralelismo é a forma do grafo. A rota
`provisionar` é uma tupla de nós (fan-out), e o ADK dispara os quatro ramos de
sistema e o ramo de aprovação ao mesmo tempo. O `JoinNode` `juntar` só libera
`consolidar` quando todos terminam. O desligamento repete o padrão com
`juntar_desligamento`. No `/admin/registro`, escritas de sistemas diferentes
aparecem com intervalos sobrepostos.

### Garantia 5 — Desligamento não deixa sobra

**Onde:** [esteira/workflow/desligamento.py](esteira/workflow/desligamento.py), função `planejar`

```python
        uniao = uniao_desligamento(dependencias.politica)
        plano = {
            "pedido": pedido,
            "email": email,
            "times_github": list(uniao.times_github),
            "canais": list(uniao.canais),
        }
```

**Onde:** [esteira/workflow/desligamento.py](esteira/workflow/desligamento.py), função `revogar_nuvem`

```python
        atribuicoes = await sistemas.nuvem.listar(email, chamadas(pedido_id))
        encontrados = [{"id": a["id"], "papel": a["papel"]} for a in atribuicoes]
```

**Onde:** [esteira/politica.py](esteira/politica.py), função `uniao_desligamento`

```python
    blocos = (politica.todos, *politica.por_time.values(), *politica.por_nivel.values())
```

**Onde:** [esteira/workflow/revogacao.py](esteira/workflow/revogacao.py), função `consolidar_revogacao`

```python
        "situacao": "falhou" if motivos else "concluido",
```

**Por que não depende do modelo:** a lista do que revogar não sai do texto: é
a união de todos os times e canais da política (sensíveis incluídos) e, na
nuvem, cada atribuição listada pelo e-mail. O e-mail usado é o confirmado pelo
diretório (`consultar_colaborador`), então ninguém mais é tocado. As remoções
são idempotentes (`404` = já removido) e passam pela mesma retentativa da
garantia 3; um sistema fora do ar só atrasa o ramo. Se uma remoção esgotar as
tentativas, o pedido termina em `falhou`, nunca em `concluido` com sobra.

## Como rodar

### Pré-requisitos

- Python 3.12 ou superior.
- [`uv`](https://docs.astral.sh/uv/) (gerencia o Python, as dependências e os comandos).
- `git`.
- Uma chave do Google AI Studio com cota nos modelos Gemini abaixo.

### Variáveis do `.env`

Copie o `.env.example` para `.env` na raiz e preencha a chave. O modelo já vem
preenchido (`gemini-3.5-flash-lite`) e pode ser trocado. O `.env` não é versionado.

| Variável | Obrigatória | Papel |
|---|---|---|
| `GOOGLE_API_KEY` | sim | Chave do Google AI Studio usada pelo agente extrator |
| `MODELO_AGENTE` | sim (já preenchida: `gemini-3.5-flash-lite`) | Nome do modelo Gemini do agente extrator |
| `NIMBUS_SISTEMAS_URL` | não (`http://localhost:8100`) | Endereço dos sistemas simulados |
| `NIMBUS_DIRETORIO_URL` | não (`http://localhost:8765/mcp`) | Endereço do diretório MCP |
| `ESTEIRA_DB` | não (`var/esteira.db`) | Arquivo SQLite com sessões, pedidos e trilha |
| `ESTEIRA_ENV_FILE` | não | Arquivo de ambiente alternativo ao `.env` da raiz |

### Modelos

Dois modelos foram medidos com os pedidos do avaliador
(`docs/F05-agente-extrator-e-conferencia-no-diretorio/medicao-modelos.md`):

| Modelo | Acertos | Latência média | Papel |
|---|---|---|---|
| `gemini-3.5-flash-lite` | 4/4 | 4,9 s | Padrão do `.env.example`: validação e fluxo do avaliador |
| `gemini-3.8-flash` | 4/4 | 132 s (até 228 s) | Alternativa |

O padrão é o `gemini-3.5-flash-lite`: acerta tanto quanto o outro e responde
cada pedido em segundos. Com ele, o roteiro do avaliador passou os 12 passos num
clone limpo, cada pedido em cerca de 20 s. Com o `gemini-3.8-flash`, uma chamada
a `POST /pedidos` pode levar minutos e estourar o timeout de clientes HTTP
comuns.

A cota do plano gratuito é diária e por modelo. Para desenvolver, use um modelo
diferente do de validação, trocando `MODELO_AGENTE` no `.env`, e não fique sem
cota no meio do fluxo do avaliador.

### Subir os serviços e a API

Três terminais, sempre a partir da raiz do projeto:

```
uv sync
uv run nimbus-sistemas     # sistemas simulados em http://localhost:8100
uv run nimbus-diretorio    # diretório da empresa em http://localhost:8765/mcp
uv run esteira-api         # API da esteira em http://localhost:8000
```

A API responde em `http://localhost:8000` (`POST /pedidos`,
`POST /pedidos/{id}/respostas`, `GET /pedidos/{id}` e `GET /pedidos/{id}/trilha`).
Para parar, use Ctrl+C; pedidos aguardando resposta continuam de onde pararam
quando a API sobe de novo. Testes da solução: `uv run pytest tests`.

### Roteiro do avaliador

Com as portas 8000, 8100 e 8765 livres, o comando abaixo clona o repositório
(no `HEAD` commitado) num diretório temporário, monta o `.env` do clone a
partir do `.env.example` e da chave do `.env` da raiz, roda `uv sync`, sobe os
três serviços e executa os passos 1 a 12 do `DESAFIO.md`, inclusive o
reinício da API no passo 7. Como no passo 1 do enunciado, só a chave é
preenchida e o modelo é o do `.env.example`. O relatório vai para
`docs/F08-documentacao-e-verificacao-da-entrega/verificacao-<timestamp>.md`.

```
uv run python scripts/fluxo_avaliador.py
```

Opções: `--origem <caminho|URL>` e `--ref <branch|SHA>` para verificar outro
repositório (por exemplo, o fork no GitHub), `--env <arquivo>`, `--modelo <nome>`
(sem ele, vale o `MODELO_AGENTE` do `.env.example`), `--manter-clone` e
`--saida <pasta>`. Sai com 0 quando os 12 passos passam, 1 quando algum falha
e 2 quando uma pré-condição falta (porta ocupada, `.env` sem chave, clone falhou).

## Limitações do ADK

Limitações do `google-adk` 2.16.1 encontradas durante o desenvolvimento, com o
contorno adotado. Nenhuma garantia foi abandonada por causa delas.

- **Responder uma pausa fora do `adk web`.** A função que monta a resposta a um
  `RequestInput` (`create_request_input_response`) fica num módulo privado.
  **Contorno:** o executor (`esteira/workflow/executor.py`) monta a mensagem
  com `types.FunctionResponse` diretamente, com o id da pendência como `id` da
  chamada pausada, e retoma a sessão pelo `Runner`.
- **Falha do agente chamado por `ctx.run_node`.** Quando o extrator devolve JSON
  fora do `output_schema` ou a API do Gemini falha, o nó chamador recebe
  `DynamicNodeFailError`, com o erro original em `.error`. **Contorno:** o nó
  `extrair` captura a exceção e a conta como uma tentativa (até 3), gravando o
  motivo; esgotadas as tentativas, o pedido termina em `falhou` sem criar nada.
- **Sobrecarga passageira do Gemini.** Em horário de pico o Gemini responde
  `503 UNAVAILABLE` ("high demand"), e o ADK não repete a chamada por conta
  própria (o `Gemini` só repete com `retry_options`, desligado por padrão).
  Três chamadas seguidas sem espera caíam todas na mesma sobrecarga e o pedido
  terminava em `falhou`. **Contorno:** o `extrair` classifica a falha
  (`esteira/agente/retentativa.py`): `5xx`, `429` cuja dica `retryDelay` cabe
  no tempo restante e timeout ou queda de conexão são passageiros; antes de
  repetir, espera um backoff exponencial com jitter (2 s, 4 s, 8 s... teto de
  30 s, ao menos a dica do `429`), sem gastar uma das 3 tentativas. O total é
  limitado (6 esperas e 120 s por rodada), então o modelo nunca é chamado sem
  fim. Cota diária esgotada (`429` com dica de horas) e qualquer outro erro
  seguem o caminho comum, sem espera. Nada é criado antes da extração, então
  esperar não afeta as garantias.
- **Resposta vazia com `output_schema`.** Texto vazio do modelo vira saída `None`,
  sem exceção. **Contorno:** o `extrair` valida a saída com `PedidoExtraido` e
  trata `None` como tentativa falha, em vez de seguir com um pedido vazio.
- **A saída do agente não chega ao plugin como saída de nó.** **Contorno:** a
  trilha não depende só do `PluginTrilha`; o nó `extrair` grava
  `pedido_extraido` explicitamente, e os demais nós gravam as etapas de negócio.
- **`JoinNode` exige todos os predecessores concluídos.** Um ramo que nunca roda
  trava a junção. **Contorno:** o ramo de aprovação sempre existe; sem sensíveis,
  `pedir_aprovacao` devolve `{"aprovado": None}` sem pausar e `aplicar_decisao`
  devolve um resultado vazio. Pelo mesmo motivo, o desligamento tem a própria
  junção (`juntar_desligamento`), e os dois subgrafos só se encontram em `encerrar`.
- **Trilha síncrona no SQLite × `DatabaseSessionService` (aiosqlite) no mesmo
  arquivo.** Com os ramos paralelos gravando a trilha com `sqlite3` síncrono no
  loop do asyncio, o serviço de sessões segurava o bloqueio de escrita entre
  dois `await`; a escrita da trilha esperava até o `busy_timeout` e falhava
  (`database is locked`), e etapas `chamada_sistema` se perdiam. **Contorno:**
  os nós que rodam em paralelo (provisionamento e revogação) gravam com
  `GravadorTrilha.registrar_async` (`asyncio.to_thread`), e a gravação abre
  `BEGIN IMMEDIATE` e toma o `horario` já com o bloqueio de escrita, mantendo
  a trilha em ordem.
