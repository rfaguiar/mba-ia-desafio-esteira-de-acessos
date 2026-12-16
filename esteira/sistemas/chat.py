"""Cliente do chat: o sistema duplica, mas aceita `Idempotency-Key`.

Toda inclusão consulta o canal antes de escrever (quem já está não é incluído
de novo) e envia a mesma chave determinística em todas as tentativas.
"""

from collections.abc import Iterable

import httpx

from esteira.sistemas.modelos import Desfecho
from esteira.sistemas.retentativa import AoTentar, ClienteBase, Passo


def chave_idempotencia(pedido_id: str, canal: str, email: str) -> str:
    return f"{pedido_id}:{canal}:{email}"


def _membros(canal: str) -> str:
    return f"/chat/canais/{canal}/membros"


def _tem(email: str, resposta: httpx.Response) -> bool:
    return any(r["email"] == email for r in resposta.json()["registros"])


class ClienteChat(ClienteBase):
    sistema = "chat"

    async def _listar(self, canal: str) -> httpx.Response:
        return await self.http.get(_membros(canal))

    async def adicionar(
        self, canal: str, email: str, pedido_id: str, ao_tentar: AoTentar | None = None
    ) -> Desfecho:
        cabecalhos = {"Idempotency-Key": chave_idempotencia(pedido_id, canal, email)}
        passo = Passo(
            escrita="adicionar_membro",
            escrever=lambda: self.http.post(
                _membros(canal), json={"email": email}, headers=cabecalhos
            ),
            interpretar=lambda r: {201: "criado", 200: "ja_existia"}.get(r.status_code),
            consulta="listar_membros",
            consultar=lambda: self._listar(canal),
            efeito_feito=lambda r: _tem(email, r),
            resultado_do_efeito="criado",
            consultar_antes=True,
        )
        return await self._executar(canal, passo, ao_tentar)

    async def remover(self, canal: str, email: str, ao_tentar: AoTentar | None = None) -> Desfecho:
        passo = Passo(
            escrita="remover_membro",
            escrever=lambda: self.http.delete(f"{_membros(canal)}/{email}"),
            interpretar=lambda r: {204: "removido", 404: "nao_encontrado"}.get(r.status_code),
            consulta="listar_membros",
            consultar=lambda: self._listar(canal),
            efeito_feito=lambda r: not _tem(email, r),
            resultado_do_efeito="removido",
        )
        return await self._executar(canal, passo, ao_tentar)

    async def canais_da_pessoa(
        self, email: str, canais: Iterable[str], ao_tentar: AoTentar | None = None
    ) -> list[str]:
        """Dos `canais` informados, os que têm algum registro da pessoa, na mesma ordem."""
        encontrados = []
        for canal in canais:
            resposta = await self._consultar(
                "listar_membros", canal, lambda c=canal: self._listar(c), ao_tentar
            )
            if _tem(email, resposta):
                encontrados.append(canal)
        return encontrados
