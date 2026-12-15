"""Modelos do contrato HTTP (DESAFIO.md). Não renomear campos."""

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from esteira.persistencia import RegistroPedido

Situacao = Literal["aguardando_resposta", "concluido", "falhou"]


class NovoPedido(BaseModel):
    texto: str


class NovaResposta(BaseModel):
    pendencia_id: str
    resposta: dict[str, Any]


class PedidoEstruturado(BaseModel):
    model_config = ConfigDict(extra="forbid")

    tipo: str | None = None
    pessoa: str | None = None
    time: str | None = None
    cargo: str | None = None
    nivel: str | None = None


class Pendencia(BaseModel):
    """Pendência aberta; a de aprovação traz campos extras (gestor, acessos sensíveis)."""

    model_config = ConfigDict(extra="allow")

    id: str
    tipo: Literal["dado_faltante", "aprovacao"]
    mensagem: str


class ItemAcesso(BaseModel):
    sistema: str
    recurso: str


class Acessos(BaseModel):
    model_config = ConfigDict(extra="forbid")

    criados: list[ItemAcesso] = Field(default_factory=list)
    revogados: list[ItemAcesso] = Field(default_factory=list)


class RespostaPedido(BaseModel):
    """O objeto de cinco campos devolvido por POST /pedidos, respostas e GET /pedidos/{id}."""

    model_config = ConfigDict(extra="forbid")

    pedido_id: str
    situacao: Situacao
    pendencia: Pendencia | None
    pedido: PedidoEstruturado
    acessos: Acessos

    @classmethod
    def do_registro(cls, registro: RegistroPedido) -> "RespostaPedido":
        return cls(
            pedido_id=registro.pedido_id,
            situacao=registro.situacao,
            pendencia=registro.pendencia,
            pedido=registro.pedido,
            acessos=registro.acessos,
        )


class ItemTrilha(BaseModel):
    horario: str
    etapa: str
    detalhe: dict[str, Any]
