"""Grafo ADK da esteira.

Na F01 o grafo tem um único nó provisório que encerra o pedido em `falhou`.
A F05/F06 trocam `criar_workflow` pelo grafo real; o `App` retomável continua
o mesmo.
"""

from collections.abc import Sequence
from typing import Any

from google.adk import Workflow
from google.adk.apps import App, ResumabilityConfig
from google.adk.plugins.base_plugin import BasePlugin

NOME_APP = "esteira"
MOTIVO_PROVISORIO = "processamento ainda não implementado"


def no_provisorio(node_input: Any) -> dict[str, str]:
    """Saída final provisória: o pedido termina em `falhou` com o motivo."""
    return {"situacao": "falhou", "motivo": MOTIVO_PROVISORIO}


def criar_workflow() -> Workflow:
    return Workflow(name=NOME_APP, edges=[("START", no_provisorio)])


def criar_app_adk(workflow: Workflow | None = None, plugins: Sequence[BasePlugin] = ()) -> App:
    """`App` retomável: os checkpoints permitem retomar pausas depois de reinício."""
    return App(
        name=NOME_APP,
        root_agent=workflow or criar_workflow(),
        plugins=list(plugins),
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
