# Esteira de acessos da Nimbus

## 1. Resumo executivo (Executive Summary)

A Esteira de acessos da Nimbus é uma API em Python, construída com Google ADK 2, que transforma o pedido de admissão ou de desligamento escrito pelo RH em português livre em exatamente os acessos previstos na política da empresa, nos quatro sistemas corporativos: e-mail, GitHub, chat e nuvem. Ela substitui a maratona manual do time de plataforma, que hoje cria e remove contas uma a uma e deixa ex-funcionários com acesso ativo quando algo passa despercebido.

O produto atende o RH, que abre os pedidos e responde às dúvidas, os gestores de time, que aprovam ou recusam os acessos sensíveis, e a área de segurança, que precisa auditar cada mudança. O valor central é a separação de responsabilidades exigida pela segurança: **o modelo lê o pedido, a política decide o acesso e o código garante que ele aconteça uma vez só**, mesmo quando os sistemas caem, demoram ou gravam e respondem erro.

Funcionamento em alto nível: um agente Gemini extrai do texto um pedido estruturado (tipo, pessoa, time, cargo e nível). O código confere esses dados no diretório da empresa por um servidor MCP e pergunta ao RH quando falta algo ou quando o dado não existe. Um nó de código calcula a lista de acessos a partir de `dados/politica.json`. Um workflow ADK provisiona ou revoga os acessos nos quatro sistemas em ramos paralelos, com retentativa e idempotência próprias de cada sistema, e pausa com `RequestInput` só o ramo dos acessos sensíveis até o gestor responder. Cada passo fica numa trilha de auditoria persistente, consultável pela API e mantida depois de reinícios.

## 2. Problema e oportunidade (Problem and Opportunity)

### O problema

**Provisionamento manual e lento**
- Cada admissão exige ações em 4 sistemas diferentes, feitas à mão pelo time de plataforma.
- O RH avisa com cerca de uma semana de antecedência, e o trabalho entra na fila de outras demandas.
- Um perfil sênior de Plataforma soma 10 acessos (1 e-mail, 2 times do GitHub, 3 canais e 4 papéis de nuvem), todos digitados à mão.

**Acesso esquecido no desligamento**
- O desligamento é a mesma maratona ao contrário, e o item que passa despercebido vira um ex-funcionário com acesso ativo.
- Não há visão consolidada de quais times e canais a pessoa ocupa.

**Acesso errado ou duplicado**
- Quem provisiona decide de cabeça o que cada perfil recebe, sem aplicar a política de forma uniforme.
- Os sistemas falham: ficam indisponíveis por algumas chamadas ou aplicam o efeito e respondem erro. Repetir às cegas gera registros duplicados no chat e atribuições duplicadas na nuvem.

**Acesso sensível sem controle**
- Papéis como `deploy-producao` e o time `infraestrutura` são concedidos sem a aprovação formal do gestor.

**Falta de rastreabilidade**
- Não existe registro de quem pediu, o que foi decidido, quem aprovou e qual chamada a cada sistema gerou cada acesso.

### A oportunidade

- **Provisionamento manual → pedido em texto livre (F05, F06, F07):** o RH escreve como já escreve hoje, e a esteira entende, confere no diretório e executa.
- **Acesso esquecido → desligamento sem sobra (F07):** revoga em todos os times e canais que aparecem na política e em todas as atribuições de nuvem da pessoa, insistindo até concluir.
- **Acesso errado → política aplicada em código (F02):** a lista sai de `dados/politica.json`, sem participação do modelo.
- **Duplicidade → idempotência por sistema (F03):** cada sistema recebe a estratégia própria (conflito como sucesso, `PUT` idempotente, `Idempotency-Key` ou consulta antes de criar), e nenhuma chamada produz efeito `duplicado`.
- **Sensível sem controle → aprovação do gestor (F06):** os acessos sensíveis aguardam o gestor do time, enquanto os demais já são criados.
- **Sem rastreabilidade → trilha de auditoria (F04):** cada pedido tem a sua história completa, persistida e consultável.
- **Diferencial:** o paralelismo entre os sistemas (F06, F07) reduz o tempo de provisionamento ao tempo do sistema mais lento, em vez da soma dos quatro.

## 3. Público-alvo (Target Audience)

### Usuários principais

**Analista de RH**
- Abre os pedidos de admissão e de desligamento em português livre, sem formulário.
- Responde às perguntas da esteira quando o pedido vem incompleto ou cita time, cargo ou nível inexistente.
- Acompanha a situação do pedido até a conclusão.

**Gestor de time**
- É o dono da decisão sobre os acessos sensíveis do próprio time (por exemplo, Sofia Arantes em Plataforma).
- Responde à pendência de aprovação pela mesma API, com `{"aprovado": true}` ou `{"aprovado": false}`.
- Precisa saber exatamente quais acessos sensíveis está aprovando.

**Segurança e auditoria (inclui o time de plataforma)**
- Exige que o modelo não decida acesso e que nenhum acesso seja duplicado ou esquecido.
- Consulta a trilha de cada pedido para explicar qualquer mudança de acesso.
- Opera os sistemas e investiga incidentes pelo registro de chamadas.

### Perfil comportamental

Os três perfis interagem só pela API JSON, sem interface visual e sem autenticação. Atendem um pedido por vez e esperam que cada chamada devolva quando o pedido conclui ou quando para à espera de uma resposta humana. Confiam no estado observável (situação, pendência, acessos, trilha) mais do que no texto livre das mensagens.

## 4. Objetivos (Objectives)

### Objetivos do produto

1. **Aplicar a política com exatidão:** toda admissão termina com exatamente os acessos de `todos` + `por_time[time]` + `por_nivel[nivel]`, fora os sensíveis recusados.
2. **Garantir uma execução única:** nenhum acesso criado ou revogado duas vezes, independentemente de falhas e retentativas.
3. **Condicionar o sensível ao gestor:** nenhum acesso marcado em `sensiveis` é criado sem a aprovação explícita do gestor do time, e a espera sobrevive a reinícios da API.
4. **Revogar sem sobra:** todo desligamento deixa a pessoa sem nenhum acesso nos quatro sistemas, sem afetar outras pessoas.
5. **Tornar cada mudança auditável:** todo pedido tem trilha persistente com o pedido extraído, as perguntas e respostas, a decisão do gestor e cada chamada aos sistemas.

### Métricas de sucesso

| Objetivo | Métrica | Condição de medição |
|---|---|---|
| 1 | `uv run nimbus-verificar` sai com código 0 em 100% das admissões (4 de 4 no fluxo do avaliador) | Passos 2, 4, 7 e 8 do fluxo do avaliador; passo 6 com `--sem-sensiveis` |
| 2 | 0 chamadas com efeito `duplicado` em `GET /admin/registro`; 1 registro por canal e 1 atribuição por papel em `GET /admin/estado` | Passo 8, com o chat `indisponivel` por 3 chamadas e a nuvem `grava_e_falha` por 1 |
| 2 | Chamadas a sistemas diferentes com intervalos de início e fim sobrepostos em 100% das admissões | `GET /admin/registro` depois do passo 2 (cada escrita leva cerca de 800 ms) |
| 3 | 0 acessos sensíveis existentes enquanto a pendência de aprovação está aberta; a pendência continua após 1 reinício da API | Passos 5 e 7 |
| 4 | `nimbus-verificar --desligado` sai com código 0 em 2 de 2 desligamentos; os acessos da Priscila ficam inalterados depois do desligamento do Marcos | Passos 9 e 10, com o e-mail `indisponivel` por 2 chamadas no passo 10 |
| 5 | 100% dos pedidos com trilha contendo o pedido estruturado e cada chamada aos sistemas; trilha disponível após reinício | Passo 11, sobre o pedido do Tiago |

## 5. Histórias de usuário (User Stories)

### F01. Fundação da API e do runtime ADK
- Como avaliador, quero rodar `uv sync` e subir a API em `http://localhost:8000` com um comando documentado, para começar a correção num clone limpo.
- Como avaliador, quero copiar `.env.example` para `.env` e preencher só a chave e o modelo, sem nenhum segredo versionado.
- Como analista de RH, quero receber `404` ao consultar um pedido que não existe, para saber que o id está errado.
- Como sistema, quero persistir pedidos e sessões do ADK em SQLite sob `var/`, para que nada se perca quando a API reiniciar.

### F02. Política de acessos e regra de e-mail
- Como segurança, quero que a lista de acessos de cada pessoa saia de `dados/politica.json` por código, para que o modelo nunca escolha, acrescente ou remova acesso.
- Como sistema, quero separar os acessos sensíveis dos não sensíveis pela seção `sensiveis` da política, para encaminhar só os sensíveis à aprovação.
- Como sistema, quero gerar o e-mail com o primeiro nome e o último sobrenome, em minúsculas e sem acentos, para criar a conta no padrão da empresa.
- Como sistema, quero conhecer todos os times do GitHub e todos os canais que aparecem na política, para revogar tudo no desligamento.

### F03. Clientes idempotentes dos quatro sistemas
- Como sistema, quero tratar o `409` do e-mail como conta já existente, para repetir a criação sem erro.
- Como sistema, quero enviar sempre a mesma `Idempotency-Key` ao chat para o mesmo pedido, canal e pessoa, para que a repetição não crie um segundo registro.
- Como sistema, quero consultar as atribuições de nuvem antes de criar e depois de um `504` ou timeout, para nunca atribuir o mesmo papel duas vezes.
- Como sistema, quero repetir com backoff as chamadas que voltaram `503`, para concluir mesmo com o sistema indisponível por algumas chamadas.

### F04. Trilha de auditoria
- Como segurança, quero consultar `GET /pedidos/{id}/trilha` e ver, em ordem, cada etapa com horário e detalhe, para explicar qualquer mudança de acesso.
- Como segurança, quero que a trilha continue disponível depois de um reinício da API.
- Como sistema, quero registrar cada tentativa de chamada aos sistemas com o status e o efeito, inclusive as que falharam.

### F05. Agente extrator e conferência no diretório
- Como analista de RH, quero escrever o pedido em português livre e vê-lo virar `{tipo, pessoa, time, cargo, nivel}` sem preencher formulário.
- Como analista de RH, quero ser perguntado quando faltar time, cargo, nível ou pessoa, sem que nada seja criado antes da minha resposta.
- Como analista de RH, quero ser perguntado de novo quando eu citar um time, cargo ou nível que não existe no diretório, em vez de a esteira chutar um valor.
- Como segurança, quero que toda conferência passe pelo servidor MCP do diretório e fique registrada em `var/diretorio-consultas.log`.

### F06. Workflow de admissão com aprovação do gestor
- Como analista de RH, quero que uma admissão completa conclua sem pendência, com os quatro sistemas atendidos em paralelo.
- Como gestor de time, quero receber uma pendência de aprovação que diga quem sou eu e quais acessos sensíveis estão em jogo.
- Como analista de RH, quero que os acessos não sensíveis sejam criados enquanto o gestor não responde.
- Como gestor de time, quero recusar os acessos sensíveis e ver o pedido concluir sem eles e sem erro.
- Como gestor de time, quero aprovar depois de a API ter reiniciado e ver os sensíveis criados.
- Como gestor de time, quero receber `409` ao responder de novo uma pendência já respondida, sem nenhuma mudança.

### F07. Workflow de desligamento
- Como segurança, quero que o desligamento remova a pessoa de todos os quatro sistemas, inclusive dos acessos sensíveis.
- Como segurança, quero que o desligamento insista até concluir quando um sistema estiver fora do ar.
- Como colega da pessoa desligada, quero que meus acessos continuem intactos.

### F08. Documentação e verificação da entrega
- Como avaliador, quero um README com Arquitetura, Garantias e Como rodar, em que cada garantia aponte arquivo e trecho reais.
- Como avaliador, quero que os passos de 1 a 12 do fluxo funcionem num clone limpo, com `dados/`, `nimbus/` e `testes/` idênticos aos do repositório base.

## 6. Funcionalidades (Functionalities)

### F01. Fundação da API e do runtime ADK

**Provides:**
- Registro persistente do pedido: `pedido_id`, `situacao`, `pendencia`, `pedido` e `acessos` (`criados`, `revogados`), e o objeto de resposta de 5 campos montado a partir dele (usado por F04, F05).
- App, Runner e serviço de sessões do ADK persistidos em SQLite, para executar e retomar workflows (usado por F05).
- Configuração centralizada: chave do Gemini, nome do modelo, endereço dos sistemas (`NIMBUS_SISTEMAS_URL`) e endereço do diretório (`NIMBUS_DIRETORIO_URL`) (usado por F03, F05).

**Capabilities:**
- Python ≥ 3.12, projeto gerenciado por `uv`; `google-adk` com versão exata fixada no `pyproject.toml`, na série 2 e ≥ 2.2.0 (premissa: ≥ 2.14, sugestão 2.16.1, decidida na spec).
- Pacote da solução `esteira/`, que não importa nada de `nimbus/`; testes da solução em `tests/`.
- `esteira/config.py` é o único lugar que lê variáveis de ambiente. `.env.example` versionado com `GOOGLE_API_KEY`, `MODELO_AGENTE`, `NIMBUS_SISTEMAS_URL` (padrão `http://localhost:8100`) e `NIMBUS_DIRETORIO_URL` (padrão `http://localhost:8765/mcp`), sem valores secretos; `.env` no `.gitignore`.
- Persistência num arquivo SQLite sob `var/`, que já é ignorado pelo Git. Guarda pedidos, pendências, trilha e sessões do ADK (`DatabaseSessionService`).
- API FastAPI em `http://localhost:8000`, subindo com um único comando documentado. Rotas: `POST /pedidos`, `POST /pedidos/{pedido_id}/respostas`, `GET /pedidos/{pedido_id}` e `GET /pedidos/{pedido_id}/trilha`.
- Todas as rotas recebem e devolvem JSON. As rotas com `{pedido_id}` respondem `404` com corpo JSON quando o pedido não existe.
- Objeto de resposta com exatamente 5 campos:
  - `pedido_id`;
  - `situacao`: `aguardando_resposta`, `concluido` ou `falhou`;
  - `pendencia`: `null` ou `{id, tipo, mensagem, ...}`, com `tipo` `dado_faltante` ou `aprovacao`;
  - `pedido`: `{tipo, pessoa, time, cargo, nivel}`, com `null` nos campos desconhecidos;
  - `acessos`: `{criados: [], revogados: []}`, com itens no formato `{sistema, recurso}`.
- `POST /pedidos` responde `201`; as demais rotas respondem `200`.
- Até a F05 e a F06 entrarem, o processamento do pedido é um nó provisório do workflow que encerra o pedido em `falhou`. Isso mantém a rota testável de ponta a ponta. A F05 e a F06 substituem esse nó.

**Experience:**
1. O avaliador clona o fork, copia `.env.example` para `.env`, preenche `GOOGLE_API_KEY` e `MODELO_AGENTE` e roda `uv sync`.
2. Sobe `uv run nimbus-sistemas` e `uv run nimbus-diretorio` em terminais separados, a partir da raiz.
3. Sobe a API com o comando do README; o log mostra a escuta em `0.0.0.0:8000` ou `127.0.0.1:8000`.
4. `GET /pedidos/inexistente` devolve `404` com `{"detail": "..."}` em JSON.
5. Ao parar a API com Ctrl+C e subir de novo, os pedidos criados antes continuam consultáveis.

**Error Handling:**
- Falta `GOOGLE_API_KEY` ou `MODELO_AGENTE`: a API não sobe e mostra `Variável obrigatória ausente: <nome>`.
- O arquivo SQLite não pode ser criado em `var/`: a API não sobe e mostra o caminho e o erro.
- Corpo de requisição inválido (JSON malformado ou sem `texto`): `422` com a descrição do campo, sem criar pedido.
- Erro inesperado durante o processamento: o pedido termina em `falhou`, o motivo vai para a trilha e a API responde com o objeto de 5 campos, nunca com `500` sem corpo.

### F02. Política de acessos e regra de e-mail

**Provides:**
- Lista de acessos da admissão para um time e um nível, por categoria (`email`, `times_github`, `canais`, `papeis_nuvem`), separada em não sensíveis e sensíveis (usado por F06).
- Endereço de e-mail derivado do nome completo da pessoa (usado por F06).
- União de todos os times do GitHub e de todos os canais citados em qualquer bloco da política (usado por F07).

**Capabilities:**
- Lê `dados/politica.json` em código; nunca lê `dados/diretorio.json`; não importa `nimbus/`.
- Acessos da admissão = `todos` + `por_time[time]` + `por_nivel[nivel]`, somando as listas por categoria e sem repetir itens. O bloco de nível pode ser vazio (`junior`).
- Sensível = item listado em `sensiveis` na mesma categoria (hoje: `times_github: infraestrutura` e `papeis_nuvem: deploy-producao`).
- Exemplos de referência:
  - `risco` e `pleno`: e-mail; GitHub `risco`; canais `geral`, `avisos`, `risco`; nuvem `leitura-basica`, `risco-leitura`, `deploy-homolog`. Nenhum sensível.
  - `plataforma` e `senior`: GitHub `plataforma` e, como sensível, `infraestrutura`; canais `geral`, `avisos`, `plataforma`; nuvem `leitura-basica`, `infra-leitura`, `deploy-homolog` e, como sensível, `deploy-producao`.
  - `pagamentos` e `junior`: GitHub `pagamentos`; canais `geral`, `avisos`, `pagamentos`; nuvem `leitura-basica`, `pagamentos-leitura`.
- Regra do e-mail: primeiro nome + `.` + último sobrenome, em minúsculas, sem acentos (normalização NFKD), seguidos de `@nimbus.dev`. Exemplos:
  - `Carla Mendes` → `carla.mendes@nimbus.dev`;
  - `José da Silva Souza` → `jose.souza@nimbus.dev`;
  - `Ana Côrtes` → `ana.cortes@nimbus.dev`.
- Funções puras, sem I/O além da leitura da política, cobertas por testes unitários.

**Experience:**
- Não há interação direta. O workflow de admissão chama o cálculo com o time e o nível validados e recebe duas listas, `nao_sensiveis` e `sensiveis`. O desligamento recebe a união de times e canais.

### F03. Clientes idempotentes dos quatro sistemas

**Consumes:**
- F01: configuração centralizada, com o endereço dos sistemas (`NIMBUS_SISTEMAS_URL`).

**Provides:**
- Operações de criar, revogar e listar acessos por sistema, com o desfecho de cada uma: sistema, recurso, resultado final (`criado`, `ja_existia`, `removido` ou `nao_encontrado`) e o número de tentativas (usado por F06, F07).
- Registro de cada tentativa de chamada: sistema, operação, recurso, status HTTP ou timeout, horário de início e de fim e decisão tomada (`sucesso`, `repetir` ou `reconciliar`) (usado por F06, F07).

**Capabilities:**
- Cliente HTTP assíncrono (`httpx`) contra `NIMBUS_SISTEMAS_URL`. O timeout por chamada é de pelo menos 10 s, para tolerar o modo `lento`.
- **E-mail:** `POST /email/contas`; `201` = criado; `409` = já existia, tratado como sucesso. `DELETE /email/contas/{email}`; `204` = removido; `404` = não encontrado, tratado como sucesso.
- **GitHub:** `PUT /github/times/{time}/membros/{email}` é idempotente; `200` = sucesso (`ja_era_membro` informa se já existia). `DELETE` sempre `204`.
- **Chat:** `POST /chat/canais/{canal}/membros` sempre com `Idempotency-Key` determinística `<pedido_id>:<canal>:<email>`, a mesma em todas as tentativas. `DELETE /chat/canais/{canal}/membros/{email}` remove todos os registros do e-mail no canal.
- **Nuvem:** sem chave de idempotência. Antes de cada `POST /nuvem/papeis`, consulta `GET /nuvem/papeis?email=` e só cria se o papel não estiver atribuído. A revogação lista as atribuições por e-mail e chama `DELETE /nuvem/papeis/{id}` para cada uma; `404` = já removida.
- **Política de retentativa, igual para todos:**
  - `503` = nenhum efeito, então repete;
  - `504` ou timeout = resultado desconhecido, então reconcilia (consulta o estado) antes de qualquer nova escrita;
  - backoff exponencial de 0,2 s até no máximo 2 s;
  - no máximo 30 tentativas por operação (premissa); depois disso, a operação falha com o motivo.
- As consultas (`GET`) não sofrem as falhas configuradas e são a fonte da reconciliação.
- Nenhuma estratégia cria o repetido para limpar depois: o efeito `duplicado` nunca aparece no registro.

**Experience:**
- Não há interação direta. Cada operação devolve o desfecho final e a lista de tentativas, que o workflow grava na trilha.

**Error Handling:**
- O chat responde `503` em 3 chamadas seguidas: a operação repete com backoff e conclui na 4ª, com 1 registro no canal.
- A nuvem grava e responde `504`: a reconciliação encontra o papel atribuído e encerra sem novo `POST`, com 1 atribuição.
- O e-mail responde `503` em 2 remoções: repete e conclui com `204` ou `404`.
- Mais de 30 tentativas sem sucesso: a operação falha com `limite de tentativas esgotado em <sistema>/<recurso>`, e o workflow decide a situação do pedido.
- Status inesperado (por exemplo, `422`): não repete; falha com o status e o corpo da resposta.

### F04. Trilha de auditoria

**Consumes:**
- F01: registro persistente do pedido (`pedido_id`), para associar cada entrada da trilha.

**Provides:**
- Gravação de eventos na trilha com horário, etapa e detalhe estruturado (usado por F05, F06, F07).

**Capabilities:**
- `GET /pedidos/{pedido_id}/trilha` responde `200` com uma lista em ordem cronológica. Cada item tem `horario` (ISO 8601 com fuso), `etapa` e `detalhe` (objeto JSON). Responde `404` se o pedido não existe.
- Etapas mínimas:
  - `pedido_recebido`, com o texto original;
  - `pedido_extraido`, com o pedido estruturado;
  - `consulta_diretorio`;
  - `pergunta_rh` e `resposta_rh`;
  - `acessos_calculados`;
  - `aprovacao_solicitada`, com o gestor e os acessos;
  - `decisao_gestor`, com `aprovado` true ou false;
  - `chamada_sistema`, uma por tentativa, com sistema, operação, recurso, status e decisão;
  - `acesso_concluido`;
  - `pedido_concluido` ou `pedido_falhou`.
- Persistida no mesmo SQLite; sobrevive a reinícios.
- Combina um plugin do ADK, para os eventos de nós e ferramentas, com gravação explícita. A saída do agente não chega ao plugin como saída de nó, então o pedido extraído é gravado explicitamente.
- A gravação na trilha nunca interrompe o pedido: se gravar falhar, o erro vai para o log da aplicação.

**Experience:**
1. O auditor chama `GET /pedidos/{id}/trilha` e recebe, por exemplo: `[{"horario": "2026-12-15T21:00:00.120-03:00", "etapa": "pedido_recebido", "detalhe": {"texto": "Admissão do Tiago Prado..."}}, ...]`.
2. Para um pedido com aprovação, encontra `aprovacao_solicitada` com Sofia Arantes e, depois do reinício, `decisao_gestor` com `{"aprovado": true}`, seguida das chamadas que criaram os sensíveis.

### F05. Agente extrator e conferência no diretório

**Consumes:**
- F01: registro persistente do pedido, o App, o Runner e o serviço de sessões do ADK, e a configuração centralizada (nome do modelo, chave do Gemini e endereço do diretório).
- F04: gravação de eventos na trilha (`pedido_extraido`, `consulta_diretorio`, `pergunta_rh`, `resposta_rh`).

**Provides:**
- Pedido estruturado e validado (usado por F06, F07):
  - `tipo` (`admissao` ou `desligamento`) e `pessoa` (nome completo);
  - na admissão: `time` (id do diretório), `cargo` (id), `nivel` (`junior`, `pleno` ou `senior`) e o gestor do time (`nome`, `email`), obtido por `consultar_time`;
  - no desligamento: o e-mail da pessoa, obtido por `consultar_colaborador`.

**Capabilities:**
- `LlmAgent` com `output_schema` (Pydantic) `{tipo, pessoa, time, cargo, nivel}`, com campos opcionais e `null` quando o texto não informa. O agente só extrai; não escolhe acessos.
- O modelo vem de `MODELO_AGENTE`. A spec inclui a medição de 2 modelos candidatos (latência e acerto nos 4 pedidos de admissão do avaliador), e o README registra o modelo de validação. O desenvolvimento usa outro modelo, para poupar cota.
- A conferência é feita por código, via cliente MCP em `NIMBUS_DIRETORIO_URL`, com as ferramentas:
  - `consultar_time`, `listar_times` e `listar_cargos`, para time, cargo e nível;
  - `consultar_colaborador`, para a pessoa no desligamento.
- Nunca lê `dados/diretorio.json`.
- Normalização: nomes como "Risco", "time de Risco" e "engenheira de software plena" são mapeados para os ids do diretório (`risco`, `engenheiro-de-software`, `pleno`) por código, a partir da extração. O que não casa com o diretório é tratado como inexistente.
- Pendência `dado_faltante` quando:
  - falta o tipo, a pessoa ou, na admissão, o time, o cargo ou o nível;
  - um valor citado não existe no diretório;
  - no desligamento, a pessoa não é encontrada.
- Uma única pendência pergunta todos os dados em falta (premissa).
- A resposta do RH (`{"texto": "..."}`) é reinterpretada pelo agente junto com o pedido original e validada de novo no MCP. Se continuar inválida, gera nova pendência com novo `id`, e a anterior deixa de ser aceita.
- Nada é criado em nenhum sistema enquanto houver pendência `dado_faltante`.
- Resposta vazia ou JSON inválido do modelo: até 3 tentativas; depois disso, o pedido termina em `falhou`, sem nenhum acesso criado (premissa).
- No máximo 3 chamadas ao modelo por interação do RH, em condições normais.

**Experience:**
1. O RH envia `POST /pedidos` com `{"texto": "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem"}`.
2. A esteira extrai `{tipo: admissao, pessoa: Rodrigo Salles, cargo: analista-de-produto, nivel: pleno, time: null}` e responde `201` com `situacao: aguardando_resposta` e `pendencia: {id, tipo: dado_faltante, mensagem: "Qual é o time do Rodrigo Salles?"}`.
3. O RH responde `É do time Jurídico`. `consultar_time("Jurídico")` não encontra o time, e a resposta `200` traz uma nova pendência `dado_faltante` (novo `id`), por exemplo `"O time Jurídico não existe no diretório. Times disponíveis: Pagamentos, Risco, Plataforma, Dados. Qual é o time do Rodrigo Salles?"`.
4. O RH responde `É do time de Dados`. A validação passa e o pedido segue para a F06.

**Error Handling:**
- Servidor MCP fora do ar: o pedido termina em `falhou`, com `diretório indisponível` na trilha, e nada é criado.
- O modelo devolve vazio depois de chamar ferramenta ou viola o schema: repete até 3 vezes; persistindo, `falhou`.
- O modelo troca cargo e nível (por exemplo, `nivel: engenheiro-de-software`): a validação por código rejeita o valor e gera `dado_faltante`, sem chute.
- Resposta com `pendencia_id` que não é a pendência atual do pedido: `409`, sem efeito.

### F06. Workflow de admissão com aprovação do gestor

**Consumes:**
- F02: listas de acessos não sensíveis e sensíveis por categoria para o time e o nível, e o endereço de e-mail derivado do nome.
- F03: operações idempotentes de criar acesso por sistema, com desfecho, e o registro de cada tentativa.
- F04: gravação de eventos na trilha.
- F05: pedido estruturado e validado da admissão, com time, cargo, nível, pessoa e o gestor do time.

**Capabilities:**
- Grafo do workflow ADK:
  1. extração e validação (F05);
  2. nó de código `calcular_acessos` (F02);
  3. fan-out em 4 ramos paralelos, um por sistema (`email`, `github`, `chat`, `nuvem`), para os acessos não sensíveis;
  4. ramo de aprovação, que só existe quando há sensíveis e pausa com `RequestInput`;
  5. nó de junção, que só conclui quando todos os ramos terminam.
- Dentro de cada ramo, as operações do mesmo sistema podem ser sequenciais. Os 4 sistemas executam ao mesmo tempo, com intervalos sobrepostos em `GET /admin/registro`.
- O nó que espera a resposta humana pausa só o próprio ramo; os ramos irmãos seguem até o fim.
- `POST /pedidos` só devolve depois que todos os ramos não sensíveis terminaram e o único item pendente é a aprovação. Assim, quando a pendência aparece, os não sensíveis já existem.
- Pendência de aprovação: `{id, tipo: "aprovacao", mensagem, gestor: {nome, email, time}, acessos: [{sistema, recurso}, ...]}`. O gestor vem do diretório via MCP (Plataforma: Sofia Arantes, `sofia.arantes@nimbus.dev`).
- `POST /pedidos/{id}/respostas` com `{"pendencia_id", "resposta": {"aprovado": true|false}}`:
  - aprovado: cria os sensíveis em paralelo, pelos mesmos clientes da F03, e conclui;
  - recusado: conclui sem os sensíveis, com `situacao: concluido` e sem erro;
  - `pendencia_id` inexistente, de outro pedido ou já respondido: `409`, sem efeito.
- Retomada: o estado do workflow e a pendência ficam persistidos (sessões do ADK e o registro do pedido). Depois de um reinício, `GET /pedidos/{id}` mostra a mesma pendência e a resposta retoma o workflow do ponto onde parou.
- `acessos.criados` lista cada acesso efetivamente garantido pelo pedido, no formato `{sistema, recurso}`; `revogados` fica `[]`.
- Perfis sem sensíveis (por exemplo, `risco` e `pleno`; `pagamentos` e `junior`) concluem sem nenhuma pendência, na primeira chamada.

**Experience:**
1. `POST /pedidos` com a admissão da Carla Mendes (Risco, engenheira de software, plena). Em cerca de 3 a 5 s, mais a latência do modelo, chega `201` com `situacao: concluido`, `pendencia: null`, `pedido` completo e 8 itens em `criados`.
2. `POST /pedidos` com a admissão da Beatriz Nunes (Plataforma, sênior). Chega `201` com `aguardando_resposta` e pendência `aprovacao` que traz Sofia Arantes e os acessos `github/infraestrutura` e `nuvem/deploy-producao`. Os 8 não sensíveis já existem.
3. A gestora responde `{"aprovado": false}`. Chega `200` com `concluido`, sem os sensíveis.
4. Para o Tiago Prado, a API é reiniciada durante a espera; `GET` ainda mostra a pendência; a resposta `{"aprovado": true}` cria os 2 sensíveis. Repetir a resposta devolve `409`.

**Error Handling:**
- Um sistema esgota as 30 tentativas: o pedido termina em `falhou`; os acessos já garantidos ficam em `criados`, e o motivo vai para a trilha.
- Reinício da API no meio da criação dos acessos: fora de escopo. O reinício só é garantido durante a espera humana.
- Resposta de aprovação com corpo inválido (sem `aprovado` booleano): `422`, e a pendência continua aberta.
- Resposta duplicada, enviada depois da conclusão: `409`, sem nenhuma chamada aos sistemas.

### F07. Workflow de desligamento

**Consumes:**
- F02: união de todos os times do GitHub e de todos os canais citados na política.
- F03: operações idempotentes de listar e revogar acesso por sistema, com desfecho, e o registro de cada tentativa.
- F04: gravação de eventos na trilha.
- F05: pedido estruturado e validado do desligamento, com a pessoa e o e-mail confirmados no diretório.

**Capabilities:**
- Roteamento no grafo: depois da extração e da validação, o tipo `desligamento` segue para o ramo de revogação, e o tipo `admissao` segue para a F06.
- Revogação em 4 ramos paralelos, com junção:
  - **e-mail:** `DELETE` da conta;
  - **GitHub:** `DELETE` em cada time da união da política;
  - **chat:** `DELETE` em cada canal da união da política;
  - **nuvem:** lista as atribuições do e-mail e remove cada id.
- Inclui os acessos sensíveis. Não há aprovação no desligamento.
- Antes de revogar, consulta (`GET`) o que a pessoa possui. `acessos.revogados` lista o que ela tinha, no formato `{sistema, recurso}`; `criados` fica `[]`.
- Só o e-mail da pessoa desligada é usado nas rotas. Nenhuma chamada atinge outra pessoa.
- Sistema indisponível: retentativa da F03, até concluir.

**Experience:**
1. Com as falhas desligadas, o RH envia `POST /pedidos` com `{"texto": "Desligamento do Marcos Vieira, último dia 30/04."}`. Chega `201` com `concluido`, e `revogados` traz e-mail, GitHub `pagamentos`, canais e papéis de nuvem do Marcos.
2. `nimbus-verificar --pessoa marcos.vieira@nimbus.dev --desligado` sai 0, e os acessos da Priscila Alencar continuam iguais.
3. Com o e-mail `indisponivel` por 2 chamadas, `Desligamento da Priscila Alencar.` conclui depois de 3 tentativas no e-mail.

**Error Handling:**
- Pessoa não encontrada no diretório: pendência `dado_faltante` pedindo o nome correto, sem nenhuma remoção.
- Um sistema esgota as 30 tentativas: `falhou`, com os acessos já revogados listados e o motivo na trilha.
- A atribuição de nuvem some entre a listagem e a remoção (`404`): é tratada como já revogada.

### F08. Documentação e verificação da entrega

**Consumes:**
- F06: arquivos e trechos que implementam as garantias 1 a 4 e o grafo da admissão.
- F07: arquivos e trechos que implementam a garantia 5 e o roteamento do desligamento.

**Capabilities:**
- `README.md` substitui o enunciado (que fica preservado em `DESAFIO.md`) e tem 3 seções:
  - **Arquitetura:** o grafo do workflow, cada nó e o agente, com o motivo de cada escolha;
  - **Garantias:** para cada uma das 5, o arquivo e o trecho do código e por que ela não depende do modelo;
  - **Como rodar:** pré-requisitos, as variáveis do `.env`, os comandos dos dois serviços da Nimbus e o comando da API.
- Registra as limitações do ADK encontradas e o contorno de cada uma, além do modelo Gemini de validação escolhido na F05.
- Verificação final num clone limpo: os passos de 1 a 12 do fluxo do avaliador executados e registrados.
- `git diff` dos diretórios `dados/`, `nimbus/` e `testes/` contra o repositório base vazio; nenhuma chave versionada.

**Experience:**
1. O avaliador lê o README, segue Como rodar e sobe tudo sem consultar outra fonte.
2. Cada referência da seção Garantias abre um arquivo existente, no trecho citado.

## 7. Fora de escopo (Out of Scope)

**Interface e acesso**
- Interface visual: a entrega é só a API.
- Autenticação: quem chama a API é o RH, e a resposta do gestor chega pela mesma rota.
- Notificação real para as pessoas envolvidas.

**Ciclo de vida do colaborador**
- Mudança de time, cargo ou nível de quem já está na empresa.
- Readmitir alguém que já foi desligado, ou admitir quem já está ativo no diretório.

**Operação**
- Reinício da API no meio da criação dos acessos. O reinício só é testado enquanto o pedido espera uma resposta humana.
- Dois pedidos processados ao mesmo tempo: o avaliador abre um pedido por vez.
- Deploy.

**Qualidade e redação**
- Tom e redação das mensagens, fora os pontos citados no fluxo do avaliador.
- Testes automatizados e avaliações (evals) não são cobrados pelo avaliador. Mesmo assim, o `AGENTS.md` exige TDD na lógica determinística (política, e-mail, idempotência e retentativa, mapeamento do contrato).

## 8. Grafo de dependências (Dependency Graph)

| # | Feature | Priority | Dependencies |
|---|---------|----------|--------------|
| F01 | Fundação da API e do runtime ADK | 1 | None |
| F02 | Política de acessos e regra de e-mail | 1 | F01 |
| F03 | Clientes idempotentes dos quatro sistemas | 1 | F01 |
| F04 | Trilha de auditoria | 1 | F01 |
| F05 | Agente extrator e conferência no diretório | 1 | F01, F04 |
| F06 | Workflow de admissão com aprovação do gestor | 1 | F02, F03, F04, F05 |
| F07 | Workflow de desligamento | 1 | F02, F03, F04, F05 |
| F08 | Documentação e verificação da entrega | 1 | F06, F07 |

### Foundation Features
Estas features montam a infraestrutura compartilhada do projeto. Num projeto novo, precisam ser implementadas em sequência, antes de qualquer feature que dependa delas:
- **F01 Fundação da API e do runtime ADK** — dependências com `uv` e `google-adk` fixado, configuração por `.env`, persistência SQLite em `var/`, esqueleto FastAPI do contrato e App, Runner e sessões persistentes do ADK.

### Execution Waves
As features de uma mesma onda poderiam ser construídas em paralelo. Uma onda só começa depois que todas as features das ondas anteriores estiverem concluídas.

**Note:** As features de fundação (veja "Foundation Features" acima) não podem rodar em paralelo num projeto novo, mesmo que apareçam juntas numa onda: compartilham arquivos de base e precisam ser implementadas em sequência até a base existir. Além disso, **neste projeto todas as features de uma mesma onda são implementadas em série**, uma por vez: o desafio é pequeno, as features compartilham arquivos (`esteira/app.py`, `pyproject.toml`) e o ambiente é Windows, sem o orquestrador de tmux.

- **Wave 1**: F01
- **Wave 2**: F02, F03, F04
- **Wave 3**: F05
- **Wave 4**: F06, F07
- **Wave 5**: F08

### Priority levels
- **1** = Essencial: o produto não funciona sem ela
- **2** = Importante: acrescenta valor significativo
- **3** = Desejável: melhoria incremental

```mermaid
graph TD
  F01[F01 Fundação] --> F02[F02 Política]
  F01 --> F03[F03 Sistemas]
  F01 --> F04[F04 Trilha]
  F01 --> F05[F05 Agente]
  F04 --> F05
  F02 --> F06[F06 Admissão]
  F03 --> F06
  F04 --> F06
  F05 --> F06
  F02 --> F07[F07 Desligamento]
  F03 --> F07
  F04 --> F07
  F05 --> F07
  F06 --> F08[F08 Entrega]
  F07 --> F08
```

## 9. Critérios de aceite (Acceptance Criteria)

Os itens marcados com **[DESAFIO]** reproduzem literalmente os critérios de aceite do `DESAFIO.md`; o passo de origem está no próprio texto. Os demais detalham o comportamento de cada feature, com o passo do fluxo do avaliador entre parênteses quando houver.

### F01. Fundação da API e do runtime ADK
- [x] **[DESAFIO]** `uv sync` instala o projeto sem erro, com a versão exata do ADK fixada, na série 2 e igual ou superior à 2.2.0 (passos 1 e 12).
- [x] **[DESAFIO]** Nenhuma chave de API está versionada, o `.env` não está no repositório e o `.env.example` lista as variáveis (passo 12).
- [x] A API responde em `http://localhost:8000` depois do comando de subida, com os serviços da Nimbus no ar (passo 1).
- [x] `GET /pedidos/{id}`, `GET /pedidos/{id}/trilha` e `POST /pedidos/{id}/respostas` com um id inexistente respondem `404` com corpo JSON.
- [x] `POST /pedidos` responde `201` com exatamente os campos `pedido_id`, `situacao`, `pendencia`, `pedido` e `acessos`; `acessos` tem `criados` e `revogados`.
- [x] `POST /pedidos` sem o campo `texto` responde `422` e não cria pedido.
- [x] Um pedido criado antes de parar a API com Ctrl+C continua consultável por `GET /pedidos/{id}` depois de subir de novo.
- [x] Nenhum arquivo do pacote da solução importa `nimbus` (busca por `import nimbus` e `from nimbus` vazia) (passo 12).
- [x] Subir a API sem `GOOGLE_API_KEY` falha com mensagem que cita a variável ausente.

### F02. Política de acessos e regra de e-mail
- [x] **[DESAFIO]** A lista de acessos é calculada em código a partir de `dados/politica.json`, sem importar nada de `nimbus/` (passo 12).
- [x] Para `risco` e `pleno`, o cálculo devolve: GitHub `risco`; canais `geral`, `avisos`, `risco`; nuvem `leitura-basica`, `risco-leitura`, `deploy-homolog`; nenhum sensível.
- [x] Para `plataforma` e `senior`, os sensíveis são exatamente GitHub `infraestrutura` e nuvem `deploy-producao`, e os não sensíveis incluem `deploy-homolog` e `infra-leitura`.
- [x] Para `pagamentos` e `junior`, a nuvem traz só `leitura-basica` e `pagamentos-leitura`.
- [x] Nenhuma lista calculada contém itens repetidos.
- [x] `Carla Mendes` → `carla.mendes@nimbus.dev`; `José da Silva Souza` → `jose.souza@nimbus.dev`; `Ana Côrtes` → `ana.cortes@nimbus.dev`.
- [x] A união da política para o desligamento contém os times do GitHub `pagamentos`, `risco`, `plataforma`, `infraestrutura`, `dados` e os canais `geral`, `avisos`, `pagamentos`, `risco`, `plataforma`, `dados`.
- [x] O código da feature não lê `dados/diretorio.json` (busca no código vazia).

### F03. Clientes idempotentes dos quatro sistemas
- [x] Com o chat `indisponivel` por 3 chamadas, adicionar a pessoa a um canal conclui, e `GET /admin/estado` mostra 1 registro nesse canal.
- [x] Com a nuvem `grava_e_falha` por 1 chamada, atribuir um papel conclui, `GET /admin/estado` mostra 1 atribuição desse papel e nenhuma chamada do registro tem efeito `duplicado`.
- [x] Criar a mesma conta de e-mail 2 vezes conclui as duas com sucesso, e a segunda aparece no registro como `ja_existia`.
- [x] Repetir a mesma inclusão no chat com a mesma `Idempotency-Key` não gera efeito `duplicado`.
- [x] Com o e-mail `indisponivel` por 2 chamadas, remover a conta conclui, e a conta não aparece mais em `GET /email/contas`.
- [x] Revogar uma atribuição de nuvem que já não existe conclui com sucesso (`404` tratado como revogado).
- [x] Cada tentativa, inclusive `503` e `504`, aparece no registro de tentativas devolvido pela operação, com status e horários.

### F04. Trilha de auditoria
- [x] **[DESAFIO]** A trilha continua disponível depois do reinício da API (passos 7 e 11).
- [x] `GET /pedidos/{id}/trilha` responde `200` com uma lista em ordem cronológica, em que cada item tem `horario`, `etapa` e `detalhe`.
- [x] O primeiro item da trilha de qualquer pedido é `pedido_recebido`, com o texto original.
- [x] `GET /pedidos/{id}/trilha` de um pedido inexistente responde `404`.

### F05. Agente extrator e conferência no diretório
- [x] **[DESAFIO]** Um pedido sem o time gera pendência ao RH e nada é criado até a resposta (passo 3).
- [x] **[DESAFIO]** Um time que não existe no diretório gera nova pergunta em vez de chute (passo 4).
- [x] **[DESAFIO]** As consultas ao diretório aparecem em `var/diretorio-consultas.log` (passo 11).
- [x] **[DESAFIO]** O diretório é consultado pelo MCP, e não pela leitura direta do arquivo (passo 12).
- [x] `Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem.` resulta em `situacao: aguardando_resposta` e pendência `dado_faltante`, com `pedido.cargo = analista-de-produto`, `pedido.nivel = pleno` e `pedido.time = null`; `GET /admin/estado?email=rodrigo.salles@nimbus.dev` não traz nenhum acesso (passo 3).
- [x] Responder `É do time Jurídico` mantém `aguardando_resposta`, com uma nova pendência `dado_faltante` de `id` diferente, e nenhuma chamada de escrita no registro dos sistemas (passo 4).
- [x] Responder com o `id` da pendência anterior, já substituída, responde `409`.
- [x] `Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03.` resulta em `pedido = {tipo: admissao, pessoa: Carla Mendes, time: risco, cargo: engenheiro-de-software, nivel: pleno}` (passo 2).
- [x] A trilha de um pedido tem `pedido_extraido` com o pedido estruturado e, quando houve, `pergunta_rh` e `resposta_rh` com o texto recebido.

### F06. Workflow de admissão com aprovação do gestor
- [x] **[DESAFIO]** Um pedido completo vira pedido estruturado e conclui sem pendência (passo 2).
- [x] **[DESAFIO]** O verificador sai com código 0 ao final de cada admissão (passos 2, 4, 7 e 8).
- [x] **[DESAFIO]** Perfil com acesso sensível fica aguardando o gestor, com os não sensíveis criados e os sensíveis ausentes (passo 5).
- [x] **[DESAFIO]** A pendência de aprovação identifica o gestor do time (passo 5).
- [x] **[DESAFIO]** Recusa conclui o pedido sem os sensíveis, e o verificador com `--sem-sensiveis` sai com código 0 (passo 6).
- [x] **[DESAFIO]** A pendência sobrevive ao reinício da API, e a aprovação depois dele cria os sensíveis (passo 7).
- [x] **[DESAFIO]** Responder de novo a mesma pendência recebe `409` e não muda nada (passo 7).
- [x] **[DESAFIO]** Com o chat indisponível e a nuvem gravando antes de falhar, a admissão conclui (passo 8).
- [x] **[DESAFIO]** O consolidado mostra um registro por canal e uma atribuição por papel, sem duplicados (passo 8).
- [x] **[DESAFIO]** Nenhuma chamada do registro tem efeito `duplicado`, nem durante o processo (passo 8).
- [x] **[DESAFIO]** No registro, chamadas a sistemas diferentes têm intervalos sobrepostos (passo 2).
- [x] **[DESAFIO]** A trilha traz o pedido estruturado, a decisão do gestor e cada chamada aos sistemas com o resultado (passo 11).
- [x] Depois de responder `É do time de Dados`, o pedido do Rodrigo conclui, e `nimbus-verificar --pessoa rodrigo.salles@nimbus.dev --time dados --cargo analista-de-produto --nivel pleno` sai 0 (passo 4).
- [x] A pendência de aprovação da Beatriz traz `gestor.nome = Sofia Arantes` e `acessos` com exatamente `{github, infraestrutura}` e `{nuvem, deploy-producao}` (passo 5).
- [x] Quando a pendência de aprovação é devolvida, o GitHub `infraestrutura` e a nuvem `deploy-producao` da pessoa não existem em `GET /admin/estado` (passo 5).
- [x] `acessos.criados` da Carla lista 8 itens no formato `{sistema, recurso}`, e `revogados` é `[]`.

### F07. Workflow de desligamento
- [x] **[DESAFIO]** O desligamento deixa a pessoa sem nenhum acesso e o verificador com `--desligado` sai com código 0 (passo 9).
- [x] **[DESAFIO]** Os acessos de outras pessoas continuam intactos (passo 9).
- [x] **[DESAFIO]** Com um sistema fora do ar, o desligamento ainda conclui sem sobra (passo 10).
- [x] `Desligamento do Marcos Vieira, último dia 30/04.` conclui sem pendência, com `pedido.tipo = desligamento` e `acessos.revogados` não vazio (passo 9).
- [x] O estado da Priscila Alencar em `GET /admin/estado` é idêntico antes e depois do desligamento do Marcos (passo 9).
- [x] `GET /admin/registro` do desligamento mostra chamadas de remoção a sistemas diferentes com intervalos sobrepostos.
- [x] Desligamento de uma pessoa que não existe no diretório gera pendência `dado_faltante` e nenhuma chamada de remoção.

### F08. Documentação e verificação da entrega
- [ ] **[DESAFIO]** Os comandos do README sobem a API em `http://localhost:8000` com os serviços da Nimbus no ar (passo 1).
- [ ] **[DESAFIO]** As pastas `dados/`, `nimbus/` e `testes/` estão idênticas às do repositório base (passo 12).
- [ ] **[DESAFIO]** Todas as rotas seguem o contrato: caminhos, campos, formatos e códigos de status (passos 2 a 11).
- [ ] **[DESAFIO]** O README tem as seções Arquitetura, Garantias e Como rodar, e a seção Garantias aponta arquivos e trechos que existem no repositório (passo 12).
- [ ] Depois de `POST /admin/reset`, `GET /admin/estado?email=marcos.vieira@nimbus.dev` traz os acessos iniciais do Marcos (passo 1).
- [ ] Os passos de 1 a 12 do fluxo do avaliador, executados em sequência num clone limpo, passam todos.

### Cross-Feature Integration
- [ ] A configuração da F01 é a usada pelos clientes da F03 e pelo agente da F05: alterar `NIMBUS_SISTEMAS_URL`, `NIMBUS_DIRETORIO_URL` ou `MODELO_AGENTE` no `.env` muda o destino das chamadas e o modelo, sem alterar código.
- [ ] O pedido é executado pelo Runner do ADK com sessões persistentes da F01: depois de um reinício da API, a sessão do pedido pendente da F05 continua no SQLite de `var/`.
- [x] O registro persistente do pedido (F01) recebe as entradas da trilha (F04): cada item de `GET /pedidos/{id}/trilha` pertence ao `pedido_id` consultado.
- [ ] O pedido extraído pela F05 é gravado no registro do pedido (F01) e aparece em `GET /pedidos/{id}` no campo `pedido`, inclusive depois de um reinício.
- [ ] As perguntas e respostas da F05 aparecem na trilha (F04) como `pergunta_rh` e `resposta_rh`.
- [ ] O time e o nível validados pela F05 são os usados pela F02 no cálculo da F06: a etapa `acessos_calculados` da trilha corresponde exatamente à política para o time e o nível de `pedido`.
- [ ] O e-mail gerado pela F02 é o usado pelos clientes da F03 na admissão: todas as chamadas do registro da Carla usam `carla.mendes@nimbus.dev`.
- [ ] Os sensíveis devolvidos pela F02 são exatamente os `acessos` da pendência de aprovação da F06.
- [ ] O gestor devolvido pela F05 (via `consultar_time`) é o `gestor` da pendência de aprovação da F06.
- [ ] Cada tentativa registrada pelos clientes da F03 na admissão (F06) e no desligamento (F07) aparece na trilha (F04) como `chamada_sistema`, com status e decisão.
- [x] A união de times e canais da F02 é a lista revogada pela F07: o registro do desligamento contém `DELETE` para cada time e canal da união.
- [x] O e-mail confirmado pela F05 via `consultar_colaborador` é o único e-mail usado nas chamadas de remoção da F07.
- [ ] A seção Garantias do README (F08) referencia arquivos e funções que existem na F06 e na F07.
