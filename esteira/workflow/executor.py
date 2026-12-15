"""Execução de um pedido: registro, sessão ADK, workflow e mapeamento do resultado.

Um pedido = uma sessão ADK (`session_id = pedido_id`). Pausa (`RequestInput`)
vira `aguardando_resposta`; a saída final do workflow define a situação;
qualquer exceção durante a execução vira `falhou`, com o motivo na trilha.
"""

from pathlib import Path
from typing import Any

from google.adk import Runner
from google.adk.events import Event
from google.genai import types

from esteira.persistencia import (
    RegistroPedido,
    RepositorioPedidos,
    listar_trilha,
    registrar_etapa,
)

USUARIO_RH = "rh"
NOME_PAUSA = "adk_request_input"
SITUACOES_FINAIS = ("concluido", "falhou")


class PedidoNaoEncontrado(Exception):
    """Não existe pedido com o id informado."""


class PendenciaInexistente(Exception):
    """O id informado não é a pendência aberta do pedido."""


def _pendencia_da_pausa(evento: Event) -> dict[str, Any] | None:
    """Converte a chamada `adk_request_input` do evento na pendência do contrato."""
    for chamada in evento.get_function_calls():
        if chamada.name != NOME_PAUSA:
            continue
        argumentos = chamada.args or {}
        payload = argumentos.get("payload")
        extras = payload if isinstance(payload, dict) else {}
        return {
            "tipo": "dado_faltante",
            **extras,
            "id": chamada.id,
            "mensagem": argumentos.get("message") or "",
        }
    return None


class ServicoPedidos:
    def __init__(self, runner: Runner, repositorio: RepositorioPedidos, caminho_banco: Path):
        self.runner = runner
        self.repositorio = repositorio
        self.caminho_banco = caminho_banco

    async def executar_pedido(self, pedido_id: str, texto: str) -> RegistroPedido:
        self.repositorio.criar(pedido_id, texto)
        registrar_etapa(self.caminho_banco, pedido_id, "pedido_recebido", {"texto": texto})
        try:
            await self.runner.session_service.create_session(
                app_name=self.runner.app_name, user_id=USUARIO_RH, session_id=pedido_id
            )
            mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
            pendencia, saida = await self._rodar(pedido_id, mensagem)
        except Exception as erro:
            return self._falhar(pedido_id, f"{type(erro).__name__}: {erro}")
        if pendencia is not None:
            self.repositorio.atualizar(
                pedido_id, situacao="aguardando_resposta", pendencia=pendencia
            )
            return self.consultar(pedido_id)
        return self._concluir(pedido_id, saida)

    async def _rodar(
        self, pedido_id: str, mensagem: types.Content
    ) -> tuple[dict[str, Any] | None, Any]:
        """Roda o workflow e devolve a pendência aberta (se pausou) e a última saída."""
        pendencia = None
        saida = None
        async for evento in self.runner.run_async(
            user_id=USUARIO_RH, session_id=pedido_id, new_message=mensagem
        ):
            pendencia = _pendencia_da_pausa(evento) or pendencia
            if evento.output is not None:
                saida = evento.output
        return pendencia, saida

    def _concluir(self, pedido_id: str, saida: Any) -> RegistroPedido:
        if not isinstance(saida, dict) or saida.get("situacao") not in SITUACOES_FINAIS:
            return self._falhar(pedido_id, f"workflow terminou sem saída final válida: {saida!r}")
        if saida["situacao"] == "falhou":
            return self._falhar(pedido_id, saida.get("motivo") or "motivo não informado", saida)
        self.repositorio.atualizar(
            pedido_id,
            situacao="concluido",
            pendencia=None,
            pedido=saida.get("pedido"),
            acessos=saida.get("acessos"),
        )
        registrar_etapa(self.caminho_banco, pedido_id, "pedido_concluido", {})
        return self.consultar(pedido_id)

    def _falhar(
        self, pedido_id: str, motivo: str, saida: dict[str, Any] | None = None
    ) -> RegistroPedido:
        saida = saida or {}
        self.repositorio.atualizar(
            pedido_id,
            situacao="falhou",
            pendencia=None,
            pedido=saida.get("pedido"),
            acessos=saida.get("acessos"),
        )
        registrar_etapa(self.caminho_banco, pedido_id, "pedido_falhou", {"motivo": motivo})
        return self.consultar(pedido_id)

    def consultar(self, pedido_id: str) -> RegistroPedido:
        registro = self.repositorio.obter(pedido_id)
        if registro is None:
            raise PedidoNaoEncontrado(pedido_id)
        return registro

    async def responder(
        self, pedido_id: str, pendencia_id: str, resposta: dict[str, Any]
    ) -> RegistroPedido:
        """Na F01 nunca há pendência aberta pela API; a retomada chega na F05."""
        registro = self.consultar(pedido_id)
        if registro.pendencia is None or registro.pendencia.get("id") != pendencia_id:
            raise PendenciaInexistente(pendencia_id)
        raise NotImplementedError("retomada de pendência ainda não implementada (F05)")

    def trilha(self, pedido_id: str) -> list[dict[str, Any]]:
        self.consultar(pedido_id)
        return listar_trilha(self.caminho_banco, pedido_id)
