"""Sistema falso sobre `httpx.MockTransport` e espera falsa para os testes da F03."""

from collections import deque
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from esteira.sistemas.retentativa import PoliticaRetentativa

URL_BASE = "http://sistemas.teste"

# Item de resposta programada: status, (status, corpo JSON), exceção do httpx
# (classe ou instância) ou função que recebe a requisição e devolve a resposta.
Resposta = int | tuple[int, Any] | type[Exception] | Exception | Callable[..., httpx.Response]


class SistemaFalso:
    """Responde por rota (método + caminho) a partir de uma fila e guarda as requisições."""

    def __init__(self) -> None:
        self._filas: dict[tuple[str, str], deque[Resposta]] = {}
        self._padroes: dict[tuple[str, str], Resposta] = {}
        self.requisicoes: list[httpx.Request] = []

    def programar(
        self, metodo: str, caminho: str, *respostas: Resposta, padrao: Resposta | None = None
    ) -> None:
        chave = (metodo, caminho)
        self._filas.setdefault(chave, deque()).extend(respostas)
        if padrao is not None:
            self._padroes[chave] = padrao

    def chamadas(
        self, metodo: str | None = None, caminho: str | None = None
    ) -> list[httpx.Request]:
        return [
            r
            for r in self.requisicoes
            if (metodo is None or r.method == metodo) and (caminho is None or r.url.path == caminho)
        ]

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requisicoes.append(request)
        chave = (request.method, request.url.path)
        fila = self._filas.get(chave)
        if fila:
            item = fila.popleft()
        elif chave in self._padroes:
            item = self._padroes[chave]
        else:
            raise AssertionError(f"rota não programada: {request.method} {request.url.path}")
        return _responder(item, request)


def _responder(item: Resposta, request: httpx.Request) -> httpx.Response:
    if isinstance(item, int):
        return httpx.Response(item)
    if isinstance(item, tuple):
        status, corpo = item
        return httpx.Response(status, json=corpo)
    if isinstance(item, type) and issubclass(item, Exception):
        raise item("falha simulada", request=request)
    if isinstance(item, Exception):
        raise item
    return item(request)


class DormirFalso:
    """Substitui `asyncio.sleep`: registra as esperas sem dormir."""

    def __init__(self) -> None:
        self.esperas: list[float] = []

    async def __call__(self, segundos: float) -> None:
        self.esperas.append(segundos)


@pytest.fixture
def falso() -> SistemaFalso:
    return SistemaFalso()


@pytest.fixture
def dormir_falso() -> DormirFalso:
    return DormirFalso()


@pytest.fixture
async def http(falso):
    async with httpx.AsyncClient(
        base_url=URL_BASE, transport=httpx.MockTransport(falso)
    ) as cliente:
        yield cliente


@pytest.fixture
def politica(dormir_falso) -> PoliticaRetentativa:
    return PoliticaRetentativa(dormir=dormir_falso)
