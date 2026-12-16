# Medição de modelos do agente extrator (F05)

Gerado por `scripts/medir_modelos.py` em 2026-12-16 09:37 -0300.
Uma rodada por pedido e modelo, com o diretório real pelo MCP e sem tocar nos sistemas.
O acerto compara o `pedido` obtido com o esperado e a situação desta feature
(`falhou` pelo fim provisório; `aguardando_resposta` no pedido sem time).

| Modelo | Pedido | Latência (s) | Situação | Acertou | Pedido obtido / motivo |
|---|---|---|---|---|---|
| `gemini-3.5-flash-lite` | Carla | 4.7 | falhou | sim | tipo=admissao, pessoa=Carla Mendes, time=risco, cargo=engenheiro-de-software, nivel=pleno |
| `gemini-3.5-flash-lite` | Rodrigo | 6.4 | aguardando_resposta | sim | tipo=admissao, pessoa=Rodrigo Salles, time=None, cargo=analista-de-produto, nivel=pleno |
| `gemini-3.5-flash-lite` | Beatriz | 4.1 | falhou | sim | tipo=admissao, pessoa=Beatriz Nunes, time=plataforma, cargo=engenheiro-de-software, nivel=senior |
| `gemini-3.5-flash-lite` | Renata | 4.5 | falhou | sim | tipo=admissao, pessoa=Renata Duarte, time=pagamentos, cargo=analista-de-produto, nivel=junior |
| `gemini-3.8-flash` | Carla | 65.9 | falhou | sim | tipo=admissao, pessoa=Carla Mendes, time=risco, cargo=engenheiro-de-software, nivel=pleno |
| `gemini-3.8-flash` | Rodrigo | 137.9 | aguardando_resposta | sim | tipo=admissao, pessoa=Rodrigo Salles, time=None, cargo=analista-de-produto, nivel=pleno |
| `gemini-3.8-flash` | Beatriz | 97.3 | falhou | sim | tipo=admissao, pessoa=Beatriz Nunes, time=plataforma, cargo=engenheiro-de-software, nivel=senior |
| `gemini-3.8-flash` | Renata | 227.8 | falhou | sim | tipo=admissao, pessoa=Renata Duarte, time=pagamentos, cargo=analista-de-produto, nivel=junior |

## Resumo

| Modelo | Acertos | Latência média (s) |
|---|---|---|
| `gemini-3.5-flash-lite` | 4/4 | 4.9 |
| `gemini-3.8-flash` | 4/4 | 132.2 |

## Conclusão

Os modelos da série 2.5 (`gemini-2.5-flash-lite` e `gemini-2.5-flash`), escolhidos na entrevista,
foram descontinuados para chaves novas ("no longer available to new users") e foram trocados pelo
par acima por decisão do usuário.

- **Desenvolvimento:** `gemini-3.5-flash-lite` — 4/4 acertos, latência média de 4,9 s.
- **Validação final (fluxo do avaliador):** `gemini-3.8-flash` — 4/4 acertos, mas com latência
  média de 132 s por pedido (até 228 s). Cada admissão bem-sucedida exige uma chamada ao modelo,
  e o pedido com pergunta ao RH exige uma por rodada. O cliente HTTP do avaliador precisa
  tolerar respostas de vários minutos. Se isso for um risco, o `gemini-3.5-flash-lite` também
  acertou todos os pedidos e serve de alternativa para a validação. A cota é separada por
  modelo, então ele só pode ser usado se tiver sobrado cota depois do desenvolvimento.

O `.env` usa `MODELO_AGENTE=gemini-3.5-flash-lite`. Para validar, troque por `gemini-3.8-flash`.
