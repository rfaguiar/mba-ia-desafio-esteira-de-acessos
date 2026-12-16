# Medição de modelos do agente extrator (F05)

Gerado por `scripts/medir_modelos.py` em 2026-12-16 09:05 -0300.
Uma rodada por pedido e modelo, com o diretório real pelo MCP e sem tocar nos sistemas.
O acerto compara o `pedido` obtido com o esperado e a situação desta feature
(`falhou` pelo fim provisório; `aguardando_resposta` no pedido sem time).

| Modelo | Pedido | Latência (s) | Situação | Acertou | Pedido obtido / motivo |
|---|---|---|---|---|---|
| `gemini-2.5-flash-lite` | Carla | 3.2 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash-lite is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash-lite` | Rodrigo | 3.3 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash-lite is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash-lite` | Beatriz | 2.6 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash-lite is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash-lite` | Renata | 2.8 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash-lite is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash` | Carla | 3.5 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash` | Rodrigo | 2.7 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash` | Beatriz | 2.8 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |
| `gemini-2.5-flash` | Renata | 2.8 | falhou | não | modelo não devolveu um pedido válido após 3 tentativas: ClientError: 404 NOT_FOUND. {'error': {'code': 404, 'message': 'This model models/gemini-2.5-flash is no longer available to new users. Please update your code to use models/gemini-3.5-flash-lite for the latest features and improvements. We recommend you to use the Interactions API (https://aistudio.google.com/docs/get-started).', 'status': 'NOT_FOUND'}} |

## Resumo

| Modelo | Acertos | Latência média (s) |
|---|---|---|
| `gemini-2.5-flash-lite` | 0/4 | 3.0 |
| `gemini-2.5-flash` | 0/4 | 3.0 |

## Conclusão

Os dois modelos escolhidos na entrevista (`gemini-2.5-flash-lite` para desenvolvimento e
`gemini-2.5-flash` para validação) respondem `404 NOT_FOUND` para a chave deste projeto:
"no longer available to new users". Nenhum pedido foi extraído, e a esteira tratou o erro
como previsto (3 tentativas e o pedido em `falhou`, com o motivo na trilha).

A listagem de modelos da chave mostra a família `gemini-3.5` disponível. Uma chamada mínima a
`gemini-3.5-flash-lite` respondeu, e a verificação manual da API com
`MODELO_AGENTE=gemini-3.5-flash-lite` acertou os pedidos da Carla, da Beatriz, do Marcos e do
Rodrigo (inclusive Jurídico → Dados). A medição formal de um par substituto
(`gemini-3.5-flash-lite` e `gemini-3.5-flash`) não foi rodada nesta etapa: trocar os modelos
da entrevista é decisão do usuário. Para medir:

```
uv run python scripts/medir_modelos.py gemini-3.5-flash-lite gemini-3.5-flash
```

**Ação necessária:** trocar `MODELO_AGENTE` no `.env` para um modelo disponível
(sugestão: `gemini-3.5-flash-lite` para desenvolvimento). Com `gemini-2.5-flash-lite`, todo
pedido termina em `falhou` com o 404 no motivo.
