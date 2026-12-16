"""A guarda de rede automática impede que algum teste alcance serviços reais."""

import asyncio
import socket

import httpx
import pytest

from tests.conftest import ConexaoBloqueada


def _contem_bloqueio(erro: BaseException) -> bool:
    """O httpx/anyio pode embrulhar o bloqueio em grupos e causas encadeadas."""
    if isinstance(erro, ConexaoBloqueada):
        return True
    if isinstance(erro, BaseExceptionGroup):
        return any(_contem_bloqueio(e) for e in erro.exceptions)
    causa = erro.__cause__ or erro.__context__
    return causa is not None and _contem_bloqueio(causa)


@pytest.mark.parametrize("porta", [8000, 8100, 8765])
def test_recusa_portas_dos_servicos_no_socket(porta):
    with socket.socket() as sock, pytest.raises(ConexaoBloqueada):
        sock.connect(("127.0.0.1", porta))


@pytest.mark.parametrize("porta", [8000, 8100, 8765])
async def test_recusa_portas_dos_servicos_no_asyncio(porta):
    with pytest.raises(ConexaoBloqueada):
        await asyncio.open_connection("127.0.0.1", porta)


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost:8765/mcp",
        "http://localhost:8100/admin/registro",
        "http://localhost:8000/pedidos",
    ],
)
async def test_recusa_servicos_no_httpx(url):
    async with httpx.AsyncClient() as cliente:
        with pytest.raises(BaseException) as erro:
            await cliente.get(url)
    assert _contem_bloqueio(erro.value)


def test_recusa_host_externo():
    with socket.socket() as sock, pytest.raises(ConexaoBloqueada):
        sock.connect(("8.8.8.8", 443))


async def test_recusa_host_externo_no_asyncio():
    with pytest.raises(ConexaoBloqueada):
        await asyncio.open_connection("8.8.8.8", 443)


def test_aceita_socketpair():
    a, b = socket.socketpair()
    with a, b:
        a.sendall(b"ok")
        assert b.recv(2) == b"ok"


async def test_loop_asyncio_continua_funcionando():
    await asyncio.sleep(0)
    assert await asyncio.to_thread(lambda: 42) == 42
