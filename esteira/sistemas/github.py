"""Cliente do GitHub interno: `PUT` idempotente e `DELETE` sempre `204`."""

from collections.abc import Iterable

import httpx

from esteira.sistemas.modelos import Desfecho, Resultado
from esteira.sistemas.retentativa import AoTentar, ClienteBase, Passo


def _membros(time: str) -> str:
    return f"/github/times/{time}/membros"


def _resultado_do_put(resposta: httpx.Response) -> Resultado | None:
    if resposta.status_code != 200:
        return None
    return "ja_existia" if resposta.json().get("ja_era_membro") else "criado"


class ClienteGithub(ClienteBase):
    sistema = "github"

    async def _listar(self, time: str) -> httpx.Response:
        return await self.http.get(_membros(time))

    async def adicionar(self, time: str, email: str, ao_tentar: AoTentar | None = None) -> Desfecho:
        passo = Passo(
            escrita="adicionar_membro",
            escrever=lambda: self.http.put(f"{_membros(time)}/{email}"),
            interpretar=_resultado_do_put,
            consulta="listar_membros",
            consultar=lambda: self._listar(time),
            efeito_feito=lambda r: email in r.json()["membros"],
            resultado_do_efeito="criado",
        )
        return await self._executar(time, passo, ao_tentar)

    async def remover(self, time: str, email: str, ao_tentar: AoTentar | None = None) -> Desfecho:
        passo = Passo(
            escrita="remover_membro",
            escrever=lambda: self.http.delete(f"{_membros(time)}/{email}"),
            interpretar=lambda r: "removido" if r.status_code == 204 else None,
            consulta="listar_membros",
            consultar=lambda: self._listar(time),
            efeito_feito=lambda r: email not in r.json()["membros"],
            resultado_do_efeito="removido",
        )
        return await self._executar(time, passo, ao_tentar)

    async def times_da_pessoa(
        self, email: str, times: Iterable[str], ao_tentar: AoTentar | None = None
    ) -> list[str]:
        """Dos `times` informados, os que têm a pessoa como membro, na mesma ordem."""
        encontrados = []
        for time in times:
            resposta = await self._consultar(
                "listar_membros", time, lambda t=time: self._listar(t), ao_tentar
            )
            if email in resposta.json()["membros"]:
                encontrados.append(time)
        return encontrados
