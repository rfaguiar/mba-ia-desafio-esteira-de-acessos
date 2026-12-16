"""Grafo ADK da esteira.

```
START → preparar_extracao → extrair → conferir ─perguntar→ perguntar_rh → preparar_extracao
                                         ├─desligamento→ planejar_revogacao
                                         └─admissao──→ calcular_acessos
calcular_acessos ─provisionar→ (ramo_email, ramo_github, ramo_chat, ramo_nuvem,
                                pedir_aprovacao → aplicar_decisao) → juntar → consolidar → encerrar
planejar_revogacao ─revogar→ (revogar_email, revogar_github, revogar_chat, revogar_nuvem)
                             → juntar_desligamento → consolidar_desligamento → encerrar
```

A rota `perguntar` só leva de volta à extração: nenhum nó de sistema é
alcançável com `dado_faltante` aberto. Na admissão, os quatro sistemas e a
aprovação são ramos de fan-out que convergem no `JoinNode` `juntar`; no
desligamento, os quatro ramos de revogação convergem numa junção própria,
`juntar_desligamento` (garantia 4). Cada `JoinNode` exige todos os
predecessores, por isso os dois subgrafos só se encontram em `encerrar`.
"""

from collections.abc import Sequence

from google.adk import Workflow
from google.adk.apps import App, ResumabilityConfig
from google.adk.plugins.base_plugin import BasePlugin

from esteira.workflow.desligamento import (
    ROTA_REVOGAR,
    DependenciasDesligamento,
    criar_nos_desligamento,
)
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
    entendimento: DependenciasEntendimento,
    provisionamento: DependenciasProvisionamento,
    desligamento: DependenciasDesligamento,
) -> Workflow:
    nos = criar_nos(entendimento)
    prov = criar_nos_provisionamento(provisionamento)
    desl = criar_nos_desligamento(desligamento)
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
                    ROTA_DESLIGAMENTO: desl.planejar_revogacao,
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
            (
                desl.planejar_revogacao,
                {ROTA_REVOGAR: desl.ramos, ROTA_ENCERRAR: nos.encerrar},
            ),
            (desl.ramos, desl.juntar),
            (desl.juntar, desl.consolidar),
            (desl.consolidar, nos.encerrar),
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
