"""Fachada dos quatro sistemas, montada a partir da `Config` da F01."""

from typing import Self

import httpx

from esteira.config import Config
from esteira.sistemas.chat import ClienteChat
from esteira.sistemas.email import ClienteEmail
from esteira.sistemas.github import ClienteGithub
from esteira.sistemas.nuvem import ClienteNuvem
from esteira.sistemas.retentativa import PoliticaRetentativa


class Sistemas:
    """Os quatro clientes sobre um único `httpx.AsyncClient` e a mesma política."""

    def __init__(self, http: httpx.AsyncClient, politica: PoliticaRetentativa) -> None:
        self.http = http
        self.politica = politica
        self.email = ClienteEmail(http, politica)
        self.github = ClienteGithub(http, politica)
        self.chat = ClienteChat(http, politica)
        self.nuvem = ClienteNuvem(http, politica)

    @classmethod
    def de_config(
        cls,
        config: Config,
        *,
        politica: PoliticaRetentativa | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> Self:
        politica = politica or PoliticaRetentativa()
        http = httpx.AsyncClient(
            base_url=config.nimbus_sistemas_url,
            timeout=politica.timeout_s,
            transport=transport,
        )
        return cls(http, politica)

    async def aclose(self) -> None:
        await self.http.aclose()

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.aclose()
