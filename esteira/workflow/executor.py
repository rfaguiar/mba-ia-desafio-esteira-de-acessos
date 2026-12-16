"""Execução de um pedido: registro, sessão ADK, workflow e mapeamento do resultado.

Um pedido = uma sessão ADK (`session_id = pedido_id`). Pausa (`RequestInput`)
vira `aguardando_resposta`, com os `criados` que os ramos de sistema já
garantiram; a saída final do workflow define a situação; qualquer exceção
durante a execução vira `falhou`, com o motivo na trilha.
"""

from typing import Any

from google.adk import Runner
from google.adk.events import Event
from google.genai import types

from esteira.auditoria import Etapa, GravadorTrilha
from esteira.persistencia import RegistroPedido, RepositorioPedidos
from esteira.workflow.consolidacao import SISTEMAS, criados_parciais

USUARIO_RH = "rh"
NOME_PAUSA = "adk_request_input"
SITUACOES_FINAIS = ("concluido", "falhou")


class PedidoNaoEncontrado(Exception):
    """Não existe pedido com o id informado."""


class PendenciaInexistente(Exception):
    """O id informado não é a pendência aberta do pedido."""


class RespostaInvalida(Exception):
    """A resposta não tem o formato pedido pela pendência.

    `dado_faltante` exige `{"texto": "..."}`; `aprovacao` exige `{"aprovado": bool}`.
    """


def _pendencia_da_pausa(evento: Event) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """Converte a chamada `adk_request_input` do evento na pendência do contrato.

    Devolve também o pedido parcial que o nó pôs no `payload["pedido"]`, que vai
    para o campo `pedido` do registro e não para a pendência.
    """
    for chamada in evento.get_function_calls():
        if chamada.name != NOME_PAUSA:
            continue
        argumentos = chamada.args or {}
        payload = argumentos.get("payload")
        extras = dict(payload) if isinstance(payload, dict) else {}
        pedido_parcial = extras.pop("pedido", None)
        pendencia = {
            "tipo": "dado_faltante",
            **extras,
            "id": chamada.id,
            "mensagem": argumentos.get("message") or "",
        }
        return pendencia, pedido_parcial
    return None, None


def _saida_de_ramo(saida: Any) -> bool:
    """Saída de um dos quatro ramos de sistema do provisionamento."""
    return isinstance(saida, dict) and saida.get("sistema") in SISTEMAS and "garantidos" in saida


class ServicoPedidos:
    def __init__(self, runner: Runner, repositorio: RepositorioPedidos, gravador: GravadorTrilha):
        self.runner = runner
        self.repositorio = repositorio
        self.gravador = gravador

    async def executar_pedido(self, pedido_id: str, texto: str) -> RegistroPedido:
        self.repositorio.criar(pedido_id, texto)
        self.gravador.registrar(pedido_id, Etapa.PEDIDO_RECEBIDO, {"texto": texto})
        try:
            await self.runner.session_service.create_session(
                app_name=self.runner.app_name, user_id=USUARIO_RH, session_id=pedido_id
            )
        except Exception as erro:
            return self._falhar(pedido_id, f"{type(erro).__name__}: {erro}")
        mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
        return await self._processar(pedido_id, mensagem)

    async def _processar(self, pedido_id: str, mensagem: types.Content) -> RegistroPedido:
        """Roda o workflow até pausar ou terminar e grava o resultado no registro."""
        try:
            pendencia, pedido_parcial, saida, ramos = await self._rodar(pedido_id, mensagem)
        except Exception as erro:
            return self._falhar(pedido_id, f"{type(erro).__name__}: {erro}")
        if pendencia is not None:
            acessos = {"criados": criados_parciais(ramos), "revogados": []} if ramos else None
            self.repositorio.atualizar(
                pedido_id,
                situacao="aguardando_resposta",
                pendencia=pendencia,
                pedido=pedido_parcial,
                acessos=acessos,
            )
            return self.consultar(pedido_id)
        return self._concluir(pedido_id, saida)

    async def _rodar(
        self, pedido_id: str, mensagem: types.Content
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, Any, list[dict[str, Any]]]:
        """Roda o workflow; devolve a pendência aberta e o pedido parcial (se pausou),
        a última saída e as saídas dos ramos de sistema vistas no caminho."""
        pendencia = pedido_parcial = saida = None
        ramos: list[dict[str, Any]] = []
        async for evento in self.runner.run_async(
            user_id=USUARIO_RH, session_id=pedido_id, new_message=mensagem
        ):
            nova, parcial = _pendencia_da_pausa(evento)
            if nova is not None:
                pendencia, pedido_parcial = nova, parcial
            if evento.output is not None:
                saida = evento.output
                if _saida_de_ramo(saida):
                    ramos.append(saida)
        return pendencia, pedido_parcial, saida, ramos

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
        self.gravador.registrar(pedido_id, Etapa.PEDIDO_CONCLUIDO)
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
        self.gravador.registrar(pedido_id, Etapa.PEDIDO_FALHOU, {"motivo": motivo})
        return self.consultar(pedido_id)

    def consultar(self, pedido_id: str) -> RegistroPedido:
        registro = self.repositorio.obter(pedido_id)
        if registro is None:
            raise PedidoNaoEncontrado(pedido_id)
        return registro

    async def responder(
        self, pedido_id: str, pendencia_id: str, resposta: dict[str, Any]
    ) -> RegistroPedido:
        """Retoma a sessão ADK com a resposta à pendência aberta.

        Pendência que não é a aberta → `PendenciaInexistente` (409); resposta de
        `dado_faltante` sem texto ou de `aprovacao` sem `aprovado` booleano →
        `RespostaInvalida` (422). Nos dois casos nada muda: nem a pendência, nem
        a trilha, nem a sessão.
        """
        registro = self.consultar(pedido_id)
        pendencia = registro.pendencia
        if (
            registro.situacao != "aguardando_resposta"
            or pendencia is None
            or pendencia.get("id") != pendencia_id
        ):
            raise PendenciaInexistente(pendencia_id)
        if pendencia.get("tipo") == "dado_faltante":
            texto = resposta.get("texto")
            if not isinstance(texto, str) or not texto.strip():
                raise RespostaInvalida(pendencia_id)
            resposta = {"texto": texto.strip()}
            self.gravador.registrar(
                pedido_id, Etapa.RESPOSTA_RH, {"pendencia_id": pendencia_id, "texto": texto}
            )
        elif pendencia.get("tipo") == "aprovacao":
            aprovado = resposta.get("aprovado")
            if not isinstance(aprovado, bool):
                raise RespostaInvalida(pendencia_id)
            resposta = {"aprovado": aprovado}
        mensagem = types.Content(
            role="user",
            parts=[
                types.Part(
                    function_response=types.FunctionResponse(
                        id=pendencia_id, name=NOME_PAUSA, response=resposta
                    )
                )
            ],
        )
        return await self._processar(pedido_id, mensagem)

    def trilha(self, pedido_id: str) -> list[dict[str, Any]]:
        self.consultar(pedido_id)
        return self.gravador.listar(pedido_id)
