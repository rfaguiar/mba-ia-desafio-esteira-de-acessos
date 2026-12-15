"""Cliente da nuvem: o sistema duplica e não tem chave de idempotência.

Antes de cada `POST` (e, por isso, também depois de `504` ou timeout) a
atribuição é consultada por e-mail; só se cria o papel que não existe.
A revogação é por id, com `404` tratado como já revogado.
"""

from typing import Any

import httpx

from esteira.sistemas.modelos import Desfecho
from esteira.sistemas.retentativa import AoTentar, ClienteBase, Passo

PAPEIS = "/nuvem/papeis"


def _atribuicoes(resposta: httpx.Response) -> list[dict[str, Any]]:
    return resposta.json()["atribuicoes"]


class ClienteNuvem(ClienteBase):
    sistema = "nuvem"

    async def _listar(self, email: str) -> httpx.Response:
        return await self.http.get(PAPEIS, params={"email": email})

    async def atribuir(self, email: str, papel: str, ao_tentar: AoTentar | None = None) -> Desfecho:
        passo = Passo(
            escrita="atribuir_papel",
            escrever=lambda: self.http.post(PAPEIS, json={"email": email, "papel": papel}),
            interpretar=lambda r: "criado" if r.status_code == 201 else None,
            consulta="listar_atribuicoes",
            consultar=lambda: self._listar(email),
            efeito_feito=lambda r: any(a["papel"] == papel for a in _atribuicoes(r)),
            resultado_do_efeito="criado",
            consultar_antes=True,
        )
        return await self._executar(papel, passo, ao_tentar)

    async def listar(self, email: str, ao_tentar: AoTentar | None = None) -> list[dict[str, Any]]:
        """Atribuições da pessoa: `[{id, email, papel}]`."""
        resposta = await self._consultar(
            "listar_atribuicoes", email, lambda: self._listar(email), ao_tentar
        )
        return _atribuicoes(resposta)

    async def revogar(
        self, id_atribuicao: str, email: str, ao_tentar: AoTentar | None = None
    ) -> Desfecho:
        passo = Passo(
            escrita="remover_atribuicao",
            escrever=lambda: self.http.delete(f"{PAPEIS}/{id_atribuicao}"),
            interpretar=lambda r: {204: "removido", 404: "nao_encontrado"}.get(r.status_code),
            consulta="listar_atribuicoes",
            consultar=lambda: self._listar(email),
            efeito_feito=lambda r: all(a["id"] != id_atribuicao for a in _atribuicoes(r)),
            resultado_do_efeito="removido",
        )
        return await self._executar(id_atribuicao, passo, ao_tentar)
