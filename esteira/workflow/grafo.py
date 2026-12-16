"""Grafo ADK da esteira.

```
START → preparar_extracao → extrair → conferir ─perguntar→ perguntar_rh → preparar_extracao
                                         ├─desligamento→ encerrar   (provisório até a F07)
                                         └─admissao──→ calcular_acessos
calcular_acessos ─provisionar→ (ramo_email, ramo_github, ramo_chat, ramo_nuvem,
                                pedir_aprovacao → aplicar_decisao) → juntar → consolidar → encerrar
```

A rota `perguntar` só leva de volta à extração: nenhum nó de sistema é
alcançável com `dado_faltante` aberto. Os quatro sistemas e a aprovação são
ramos de fan-out que convergem no `JoinNode` `juntar` (garantia 4).
"""

from collections.abc import Sequence

from google.adk import Workflow
from google.adk.apps import App, ResumabilityConfig
from google.adk.plugins.base_plugin import BasePlugin

from esteira.workflow.entendimento import (
    ROTA_ADMISSAO,
    ROTA_CONFERIR,
    ROTA_DESLIGAMENTO,
    ROTA_ENCERRAR,
    ROTA_EXTRAIR,
    ROTA_PERGUNTAR,
    DependenciasEntendimento,
    criar_nos,
)
from esteira.workflow.provisionamento import (
    ROTA_PROVISIONAR,
    DependenciasProvisionamento,
    criar_nos_provisionamento,
)

NOME_APP = "esteira"


def criar_workflow(
    entendimento: DependenciasEntendimento, provisionamento: DependenciasProvisionamento
) -> Workflow:
    nos = criar_nos(entendimento)
    prov = criar_nos_provisionamento(provisionamento)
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
                    ROTA_ADMISSAO: prov.calcular_acessos,
                    ROTA_DESLIGAMENTO: nos.encerrar,
                    ROTA_ENCERRAR: nos.encerrar,
                },
            ),
            (nos.perguntar_rh, nos.preparar_extracao),
            (
                prov.calcular_acessos,
                {
                    ROTA_PROVISIONAR: (*prov.ramos, prov.pedir_aprovacao),
                    ROTA_ENCERRAR: nos.encerrar,
                },
            ),
            (prov.pedir_aprovacao, prov.aplicar_decisao),
            ((*prov.ramos, prov.aplicar_decisao), prov.juntar),
            (prov.juntar, prov.consolidar),
            (prov.consolidar, nos.encerrar),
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
