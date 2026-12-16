"""Fixtures compartilhadas dos testes da solução."""

import asyncio.proactor_events
import asyncio.selector_events
import ipaddress
import socket

import pytest
from fastapi.testclient import TestClient

from esteira.app import criar_api
from esteira.config import Config

VARIAVEIS = (
    "GOOGLE_API_KEY",
    "MODELO_AGENTE",
    "NIMBUS_SISTEMAS_URL",
    "NIMBUS_DIRETORIO_URL",
    "ESTEIRA_DB",
    "ESTEIRA_ENV_FILE",
)

# --- guarda de rede: nenhum teste alcança o Gemini, o MCP, os sistemas ou a API ---

PORTAS_PROIBIDAS = frozenset({8000, 8100, 8765})
HOSTS_LOCAIS = frozenset({"localhost"})


class ConexaoBloqueada(RuntimeError):
    """Um teste tentou abrir conexão de rede proibida pela guarda."""


def _loopback(host: str) -> bool:
    if host in HOSTS_LOCAIS:
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def verificar_destino(endereco) -> None:
    """Recusa hosts fora do loopback e as portas dos serviços da Nimbus e da API."""
    if not isinstance(endereco, tuple) or len(endereco) < 2:
        return  # socket de arquivo (AF_UNIX) ou formato desconhecido: não é rede
    host, porta = str(endereco[0]), endereco[1]
    if not _loopback(host):
        raise ConexaoBloqueada(f"conexão externa bloqueada nos testes: {host}:{porta}")
    if porta in PORTAS_PROIBIDAS:
        raise ConexaoBloqueada(f"conexão a serviço real bloqueada nos testes: {host}:{porta}")


@pytest.fixture(autouse=True)
def guarda_de_rede(monkeypatch):
    """Troca `connect` (síncrono e do asyncio) por versões que passam pela guarda."""
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex

    def connect_vigiado(self, endereco):
        verificar_destino(endereco)
        return connect(self, endereco)

    def connect_ex_vigiado(self, endereco):
        verificar_destino(endereco)
        return connect_ex(self, endereco)

    monkeypatch.setattr(socket.socket, "connect", connect_vigiado)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex_vigiado)
    for classe in (
        asyncio.selector_events.BaseSelectorEventLoop,
        asyncio.proactor_events.BaseProactorEventLoop,
    ):
        original = classe.sock_connect

        async def sock_connect_vigiado(self, sock, endereco, _original=original):
            verificar_destino(endereco)
            return await _original(self, sock, endereco)

        monkeypatch.setattr(classe, "sock_connect", sock_connect_vigiado)


@pytest.fixture
def ambiente_limpo(monkeypatch, tmp_path):
    """Remove as variáveis da esteira e aponta o .env para um arquivo inexistente."""
    for nome in VARIAVEIS:
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("ESTEIRA_ENV_FILE", str(tmp_path / "nao-existe.env"))
    return monkeypatch


@pytest.fixture
def config_teste(tmp_path):
    """Configuração falsa com o banco em `tmp_path`; nada chama o Gemini na F01."""
    return Config(
        google_api_key="chave-falsa-de-teste",
        modelo_agente="modelo-falso",
        nimbus_sistemas_url="http://localhost:8100",
        nimbus_diretorio_url="http://localhost:8765/mcp",
        caminho_banco=tmp_path / "var" / "esteira.db",
    )


@pytest.fixture
def cliente(config_teste):
    """API completa (lifespan incluído) sobre o banco de `config_teste`."""
    with TestClient(criar_api(config_teste)) as cliente:
        yield cliente
