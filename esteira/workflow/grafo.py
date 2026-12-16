"""Grafo ADK da esteira.

F05: o entendimento do pedido (extração e conferência no diretório). Enquanto a
F06/F07 não existem, a rota `completo` também cai em `encerrar`, que termina o
pedido em `falhou` sem criar nada. A rota `perguntar` só leva de volta à
extração: nenhum nó de sistema é alcançável com `dado_faltante` aberto.
"""

from collections.abc import Sequence

from google.adk import Workflow
from google.adk.apps import App, ResumabilityConfig
from google.adk.plugins.base_plugin import BasePlugin

from esteira.workflow.entendimento import (
    ROTA_COMPLETO,
    ROTA_CONFERIR,
    ROTA_ENCERRAR,
    ROTA_EXTRAIR,
    ROTA_PERGUNTAR,
    DependenciasEntendimento,
    criar_nos,
)

NOME_APP = "esteira"


def criar_workflow(dependencias: DependenciasEntendimento) -> Workflow:
    nos = criar_nos(dependencias)
    return Workflow(
        name=NOME_APP,
        edges=[
            ("START", nos.preparar_extracao),
            (
                nos.preparar_extracao,
                {ROTA_EXTRAIR: nos.extrair, ROTA_ENCERRAR: nos.encerrar},
            ),
            (nos.extrair, {ROTA_CONFERIR: nos.conferir, ROTA_ENCERRAR: nos.encerrar}),
            (
                nos.conferir,
                {
                    ROTA_PERGUNTAR: nos.perguntar_rh,
                    ROTA_COMPLETO: nos.encerrar,
                    ROTA_ENCERRAR: nos.encerrar,
                },
            ),
            (nos.perguntar_rh, nos.preparar_extracao),
        ],
    )


def criar_app_adk(workflow: Workflow, plugins: Sequence[BasePlugin] = ()) -> App:
    """`App` retomável: os checkpoints permitem retomar pausas depois de reinício."""
    return App(
        name=NOME_APP,
        root_agent=workflow,
        plugins=list(plugins),
        resumability_config=ResumabilityConfig(is_resumable=True),
    )
