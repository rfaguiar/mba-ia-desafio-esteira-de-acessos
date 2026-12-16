"""Nós do desligamento isolados num grafo mínimo, sobre o `NimbusFalso` (F07)."""

import pytest
from google.adk import Workflow
from google.adk.workflow import FunctionNode
from google.genai import types

from esteira.app import criar_runner
from esteira.auditoria import GravadorTrilha
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.politica import carregar_politica
from esteira.workflow.desligamento import (
    MOTIVO_SEM_EMAIL,
    ROTA_ENCERRAR,
    ROTA_REVOGAR,
    DependenciasDesligamento,
    criar_nos_desligamento,
)
from tests.conftest import sistemas_sobre

MARCOS = "marcos.vieira@nimbus.dev"
PEDIDO = {"tipo": "desligamento", "pessoa": "Marcos Vieira"}


@pytest.fixture
def gravador(config_teste):
    preparar_banco(config_teste.caminho_banco)
    RepositorioPedidos(config_teste.caminho_banco).criar("p1", "desligar")
    return GravadorTrilha(config_teste.caminho_banco)


def _grafo(gravador, nimbus, email) -> Workflow:
    nos = criar_nos_desligamento(
        DependenciasDesligamento(
            gravador=gravador, sistemas=sistemas_sobre(nimbus), politica=carregar_politica()
        )
    )

    def entrada(node_input):
        return {"pedido": PEDIDO, "gestor": None, "email": email}

    def fim(node_input):
        return node_input

    no_entrada = FunctionNode(func=entrada, name="entrada")
    no_fim = FunctionNode(func=fim, name="fim")
    return Workflow(
        name="esteira",
        edges=[
            ("START", no_entrada),
            (no_entrada, nos.planejar_revogacao),
            (nos.planejar_revogacao, {ROTA_REVOGAR: nos.ramos, ROTA_ENCERRAR: no_fim}),
            (nos.ramos, nos.juntar),
            (nos.juntar, nos.consolidar),
            (nos.consolidar, no_fim),
        ],
    )


async def _rodar(config, gravador, nimbus, email=MARCOS):
    runner = criar_runner(config, _grafo(gravador, nimbus, email))
    await runner.session_service.create_session(app_name="esteira", user_id="rh", session_id="p1")
    saidas = []
    texto = types.Content(role="user", parts=[types.Part(text="desligar")])
    async for evento in runner.run_async(user_id="rh", session_id="p1", new_message=texto):
        if evento.output is not None:
            saidas.append(evento.output)
    await runner.close()
    return saidas


async def test_nos_revogam_tudo_e_consolidam(config_teste, gravador, nimbus):
    nimbus.semear(MARCOS, ["pagamentos"], ["geral"], ["leitura-basica", "deploy-producao"])

    saidas = await _rodar(config_teste, gravador, nimbus)

    final = saidas[-1]
    assert final["situacao"] == "concluido"
    assert final["pedido"] == PEDIDO
    assert final["acessos"] == {
        "criados": [],
        "revogados": [
            {"sistema": "email", "recurso": MARCOS},
            {"sistema": "github", "recurso": "pagamentos"},
            {"sistema": "chat", "recurso": "geral"},
            {"sistema": "nuvem", "recurso": "leitura-basica"},
            {"sistema": "nuvem", "recurso": "deploy-producao"},
        ],
    }
    assert nimbus.estado(MARCOS) == {"email": False, "github": [], "chat": {}, "nuvem": {}}
    ramos = [s for s in saidas if isinstance(s, dict) and "revogados" in s and "sistema" in s]
    assert sorted(r["sistema"] for r in ramos) == ["chat", "email", "github", "nuvem"]


async def test_sem_email_encerra_sem_chamar_os_sistemas(config_teste, gravador, nimbus):
    saidas = await _rodar(config_teste, gravador, nimbus, email=None)

    assert saidas[-1] == {"situacao": "falhou", "motivo": MOTIVO_SEM_EMAIL, "pedido": PEDIDO}
    assert nimbus.registro == []


async def test_planejar_grava_o_plano_da_uniao(config_teste, gravador, nimbus):
    await _rodar(config_teste, gravador, nimbus)

    plano = [i["detalhe"] for i in gravador.listar("p1") if i["etapa"] == "acessos_calculados"]
    assert plano == [
        {
            "email": MARCOS,
            "times_github": ["pagamentos", "risco", "plataforma", "infraestrutura", "dados"],
            "canais": ["geral", "avisos", "pagamentos", "risco", "plataforma", "dados"],
        }
    ]
