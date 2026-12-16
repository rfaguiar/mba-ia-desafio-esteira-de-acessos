"""Espera entre as tentativas do extrator quando o Gemini falha de passagem.

Falha passageira é a que tende a sumir sozinha em segundos: `5xx` do Gemini
(`503 UNAVAILABLE` "high demand", `500`, `504`), `429 RESOURCE_EXHAUSTED`
cuja dica de espera (`RetryInfo.retryDelay`) cabe no tempo que resta, e
timeout ou queda de conexão. Antes de repetir, o nó `extrair` espera um
backoff exponencial com jitter; o total é limitado em número de esperas e em
segundos, para nunca chamar o modelo sem fim. Qualquer outra falha (`4xx`,
cota diária esgotada, saída inválida) segue o caminho comum: conta como
tentativa e repete sem esperar.
"""

import asyncio
import random
import re
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx
from google.genai import errors

CODIGOS_PASSAGEIROS = frozenset({429, 500, 502, 503, 504})
_ATRASO = re.compile(r"^\s*(\d+(?:\.\d+)?)s\s*$")


def dica_de_espera(erro: BaseException) -> float | None:
    """Segundos sugeridos pelo Gemini (`RetryInfo.retryDelay`), se houver."""
    corpo = getattr(erro, "details", None)
    if not isinstance(corpo, dict):
        return None
    detalhes = (corpo.get("error") or corpo).get("details") or []
    for detalhe in detalhes:
        if isinstance(detalhe, dict) and detalhe.get("@type", "").endswith("RetryInfo"):
            casou = _ATRASO.match(str(detalhe.get("retryDelay", "")))
            if casou:
                return float(casou.group(1))
    return None


def transitoria(erro: BaseException) -> bool:
    """Diz se a falha tende a passar sozinha (sem olhar a dica de espera)."""
    if isinstance(erro, errors.APIError):
        return erro.code in CODIGOS_PASSAGEIROS
    return isinstance(erro, (TimeoutError, httpx.TimeoutException, httpx.NetworkError))


@dataclass(frozen=True)
class PoliticaModelo:
    """Até `max_esperas` esperas e `espera_total_s` segundos por rodada de extração."""

    max_esperas: int = 6
    base_s: float = 2.0
    teto_s: float = 30.0
    espera_total_s: float = 120.0
    dormir: Callable[[float], Awaitable[None]] = field(default=asyncio.sleep, repr=False)
    sortear: Callable[[], float] = field(default=random.random, repr=False)

    def espera(self, erro: BaseException, falha: int, ja_esperado: float) -> float | None:
        """Segundos até a próxima tentativa, ou `None` se não vale esperar.

        `falha` é o número desta falha passageira (1, 2, ...); `ja_esperado`, a
        soma das esperas anteriores da mesma rodada.
        """
        restante = self.espera_total_s - ja_esperado
        if not transitoria(erro) or falha > self.max_esperas or restante <= 0:
            return None
        dica = dica_de_espera(erro)
        if dica is not None and dica > restante:
            return None
        exponencial = min(self.base_s * 2 ** (falha - 1), self.teto_s)
        com_jitter = exponencial * (0.5 + self.sortear() / 2)
        return min(max(com_jitter, dica or 0.0), restante)
