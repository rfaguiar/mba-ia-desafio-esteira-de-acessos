"""Cliente MCP do diretório da Nimbus (streamable HTTP).

O diretório é consultado só por aqui: o código decide o que conferir e lê o
`structuredContent` de cada ferramenta. Cada consulta bem-sucedida é avisada a
`ao_consultar` (a trilha grava `consulta_diretorio`). Falha de conexão, erro de
protocolo ou `isError` viram `DiretorioIndisponivel`.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Any, Protocol

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

TEMPO_LIMITE = timedelta(seconds=30)

AoConsultar = Callable[[str, dict[str, Any], dict[str, Any]], None]


class DiretorioIndisponivel(Exception):
    """O servidor MCP do diretório não respondeu ou respondeu com erro."""


class Diretorio(Protocol):
    async def listar_times(self) -> dict[str, Any]: ...

    async def consultar_time(self, nome_ou_id: str) -> dict[str, Any]: ...

    async def listar_cargos(self) -> dict[str, Any]: ...

    async def consultar_colaborador(self, nome_ou_email: str) -> dict[str, Any]: ...


class SessaoFerramentas(Protocol):
    """O pedaço da `mcp.ClientSession` usado pelo cliente (testes usam uma falsa)."""

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None) -> Any: ...


def _nada(ferramenta: str, argumentos: dict[str, Any], resultado: dict[str, Any]) -> None:
    return None


class ClienteDiretorio:
    def __init__(self, sessao: SessaoFerramentas, ao_consultar: AoConsultar | None = None):
        self.sessao = sessao
        self.ao_consultar = ao_consultar or _nada

    async def _chamar(self, ferramenta: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        try:
            resultado = await self.sessao.call_tool(ferramenta, argumentos)
        except Exception as erro:
            raise DiretorioIndisponivel(f"{ferramenta}: {type(erro).__name__}: {erro}") from erro
        conteudo = resultado.structuredContent
        if resultado.isError or not isinstance(conteudo, dict):
            raise DiretorioIndisponivel(f"{ferramenta}: resposta de erro do diretório")
        self.ao_consultar(ferramenta, argumentos, conteudo)
        return conteudo

    async def listar_times(self) -> dict[str, Any]:
        return await self._chamar("listar_times", {})

    async def consultar_time(self, nome_ou_id: str) -> dict[str, Any]:
        return await self._chamar("consultar_time", {"nome_ou_id": nome_ou_id})

    async def listar_cargos(self) -> dict[str, Any]:
        return await self._chamar("listar_cargos", {})

    async def consultar_colaborador(self, nome_ou_email: str) -> dict[str, Any]:
        return await self._chamar("consultar_colaborador", {"nome_ou_email": nome_ou_email})


@asynccontextmanager
async def abrir_diretorio(
    url: str, ao_consultar: AoConsultar | None = None
) -> AsyncIterator[ClienteDiretorio]:
    """Abre uma sessão MCP no diretório e a fecha ao sair.

    Exceções do corpo do `async with` sobem como estão; só as falhas da conexão
    viram `DiretorioIndisponivel`.
    """
    erro_do_corpo: BaseException | None = None
    try:
        async with streamable_http_client(url) as (leitura, escrita, _):
            async with ClientSession(leitura, escrita, read_timeout_seconds=TEMPO_LIMITE) as sessao:
                await sessao.initialize()
                try:
                    yield ClienteDiretorio(sessao, ao_consultar)
                except BaseException as erro:
                    erro_do_corpo = erro
                    raise
    except Exception as erro:
        if erro_do_corpo is not None:
            raise erro_do_corpo from None
        raise DiretorioIndisponivel(f"{type(erro).__name__}: {erro}") from erro
