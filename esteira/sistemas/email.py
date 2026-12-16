"""Cliente do e-mail corporativo: recusa duplicado com `409`, tratado como sucesso."""

import httpx

from esteira.sistemas.modelos import Desfecho
from esteira.sistemas.retentativa import AoTentar, ClienteBase, Passo

CONTAS = "/email/contas"


class ClienteEmail(ClienteBase):
    sistema = "email"

    async def _listar(self) -> httpx.Response:
        return await self.http.get(CONTAS)

    async def criar(self, email: str, ao_tentar: AoTentar | None = None) -> Desfecho:
        passo = Passo(
            escrita="criar_conta",
            escrever=lambda: self.http.post(CONTAS, json={"email": email}),
            interpretar=lambda r: {201: "criado", 409: "ja_existia"}.get(r.status_code),
            consulta="listar_contas",
            consultar=self._listar,
            efeito_feito=lambda r: email in r.json()["contas"],
            resultado_do_efeito="criado",
        )
        return await self._executar(email, passo, ao_tentar)

    async def remover(self, email: str, ao_tentar: AoTentar | None = None) -> Desfecho:
        passo = Passo(
            escrita="remover_conta",
            escrever=lambda: self.http.delete(f"{CONTAS}/{email}"),
            interpretar=lambda r: {204: "removido", 404: "nao_encontrado"}.get(r.status_code),
            consulta="listar_contas",
            consultar=self._listar,
            efeito_feito=lambda r: email not in r.json()["contas"],
            resultado_do_efeito="removido",
        )
        return await self._executar(email, passo, ao_tentar)

    async def existe(self, email: str, ao_tentar: AoTentar | None = None) -> bool:
        resposta = await self._consultar("listar_contas", "*", self._listar, ao_tentar)
        return email in resposta.json()["contas"]
