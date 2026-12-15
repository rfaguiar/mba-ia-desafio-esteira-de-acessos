"""Registro persistente dos pedidos: os cinco campos do contrato e o texto original."""

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from esteira.persistencia.banco import agora_utc, transacao

_SEM_VALOR = object()


def pedido_vazio() -> dict[str, Any]:
    return {"tipo": None, "pessoa": None, "time": None, "cargo": None, "nivel": None}


def acessos_vazios() -> dict[str, list]:
    return {"criados": [], "revogados": []}


def _json(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False)


@dataclass
class RegistroPedido:
    pedido_id: str
    texto: str
    situacao: str
    pendencia: dict[str, Any] | None = None
    pedido: dict[str, Any] = field(default_factory=pedido_vazio)
    acessos: dict[str, list] = field(default_factory=acessos_vazios)


class RepositorioPedidos:
    def __init__(self, caminho: Path):
        self.caminho = Path(caminho)

    def criar(self, pedido_id: str, texto: str, situacao: str = "falhou") -> RegistroPedido:
        registro = RegistroPedido(pedido_id=pedido_id, texto=texto, situacao=situacao)
        agora = agora_utc()
        with transacao(self.caminho) as conexao:
            conexao.execute(
                "INSERT INTO pedidos (pedido_id, texto, situacao, pendencia, pedido, acessos,"
                " criado_em, atualizado_em) VALUES (?, ?, ?, NULL, ?, ?, ?, ?)",
                (
                    pedido_id,
                    texto,
                    situacao,
                    _json(registro.pedido),
                    _json(registro.acessos),
                    agora,
                    agora,
                ),
            )
        return registro

    def obter(self, pedido_id: str) -> RegistroPedido | None:
        with transacao(self.caminho) as conexao:
            linha = conexao.execute(
                "SELECT * FROM pedidos WHERE pedido_id = ?", (pedido_id,)
            ).fetchone()
        if linha is None:
            return None
        return RegistroPedido(
            pedido_id=linha["pedido_id"],
            texto=linha["texto"],
            situacao=linha["situacao"],
            pendencia=json.loads(linha["pendencia"]) if linha["pendencia"] else None,
            pedido=json.loads(linha["pedido"]),
            acessos=json.loads(linha["acessos"]),
        )

    def atualizar(
        self,
        pedido_id: str,
        *,
        situacao: str | None = None,
        pendencia: Any = _SEM_VALOR,
        pedido: dict[str, Any] | None = None,
        acessos: dict[str, list] | None = None,
    ) -> None:
        """Atualiza só os campos informados; `pendencia=None` limpa a pendência."""
        campos: dict[str, Any] = {}
        if situacao is not None:
            campos["situacao"] = situacao
        if pendencia is not _SEM_VALOR:
            campos["pendencia"] = None if pendencia is None else _json(pendencia)
        if pedido is not None:
            campos["pedido"] = _json(pedido)
        if acessos is not None:
            campos["acessos"] = _json(acessos)
        campos["atualizado_em"] = agora_utc()
        atribuicoes = ", ".join(f"{nome} = ?" for nome in campos)
        with transacao(self.caminho) as conexao:
            conexao.execute(
                f"UPDATE pedidos SET {atribuicoes} WHERE pedido_id = ?",
                (*campos.values(), pedido_id),
            )
