"""Plugin do ADK que grava na trilha o caminho percorrido no grafo.

Registrado no `App`, observa o Runner: a saída de cada nó (`no_executado`),
cada chamada de ferramenta (`ferramenta_chamada`) e os erros da execução
(`erro_execucao`). Só observa: todo callback devolve `None` e nenhuma exceção
dele chega ao Runner. As etapas de negócio continuam gravadas explicitamente
pelos nós, porque a saída do agente não chega aqui como saída de nó.
"""

import json
import logging
from collections.abc import Callable
from typing import Any

from google.adk.agents.invocation_context import InvocationContext
from google.adk.events import Event
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.tools.base_tool import BaseTool
from google.adk.tools.tool_context import ToolContext

from esteira.auditoria.etapas import Etapa
from esteira.auditoria.gravador import GravadorTrilha

logger = logging.getLogger("esteira.auditoria")

LIMITE_RESUMO = 2_000


def resumir(valor: Any, limite: int = LIMITE_RESUMO) -> str:
    """Texto do valor (JSON quando não é texto), cortado em `limite` caracteres com `…`."""
    texto = valor if isinstance(valor, str) else json.dumps(valor, ensure_ascii=False, default=str)
    return texto if len(texto) <= limite else texto[:limite] + "…"


class PluginTrilha(BasePlugin):
    def __init__(self, gravador: GravadorTrilha):
        super().__init__(name="trilha")
        self.gravador = gravador

    def _gravar(
        self, contexto: InvocationContext | ToolContext, etapa: Etapa, detalhe: Callable[[], dict]
    ) -> None:
        """Grava a etapa do pedido da sessão; qualquer falha só vai para o log."""
        try:
            self.gravador.registrar(contexto.session.id, etapa, detalhe())
        except Exception:
            logger.exception("falha no plugin da trilha ao gravar %s", str(etapa))

    async def on_event_callback(
        self, *, invocation_context: InvocationContext, event: Event
    ) -> None:
        if event.output is not None:
            self._gravar(
                invocation_context,
                Etapa.NO_EXECUTADO,
                lambda: {
                    "no": event.node_info.path or event.author,
                    "saida": resumir(event.output),
                },
            )

    async def after_tool_callback(
        self,
        *,
        tool: BaseTool,
        tool_args: dict[str, Any],
        tool_context: ToolContext,
        result: dict[str, Any],
    ) -> None:
        self._gravar(
            tool_context,
            Etapa.FERRAMENTA_CHAMADA,
            lambda: {
                "ferramenta": tool.name,
                "argumentos": resumir(tool_args),
                "resultado": resumir(result),
            },
        )

    async def on_run_error_callback(
        self, *, invocation_context: InvocationContext, error: Exception
    ) -> None:
        self._gravar(
            invocation_context,
            Etapa.ERRO_EXECUCAO,
            lambda: {"erro": f"{type(error).__name__}: {error}"},
        )
