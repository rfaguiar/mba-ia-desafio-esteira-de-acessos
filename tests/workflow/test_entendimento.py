"""Nós do entendimento com Runner real, `LlmFalso` e `DiretorioFalso` (sem rede)."""

import json

import pytest
from google.adk import Workflow
from google.genai import types

from esteira.agente import criar_extrator
from esteira.app import criar_runner
from esteira.auditoria import GravadorTrilha
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.entendimento import DependenciasEntendimento, criar_nos

CARLA = {
    "tipo": "admissao",
    "pessoa": "Carla Mendes",
    "time": "risco",
    "cargo": "engenheiro-de-software",
    "nivel": "pleno",
}
TEXTO_CARLA = (
    "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."
)


def _json(valor) -> str:
    return json.dumps(valor, ensure_ascii=False)


@pytest.fixture
def gravador(config_teste):
    preparar_banco(config_teste.caminho_banco)
    return GravadorTrilha(config_teste.caminho_banco)


@pytest.fixture
async def rodar_no(config_teste, gravador, diretorio_falso):
    """Roda um workflow `START → extrair` e devolve as saídas dos eventos."""
    runners = []

    async def rodar(llm, texto="PROMPT"):
        dependencias = DependenciasEntendimento(gravador, diretorio_falso, criar_extrator(llm))
        nos = criar_nos(dependencias)
        workflow = Workflow(name="esteira", edges=[("START", nos.extrair)])
        runner = criar_runner(config_teste, workflow)
        runners.append(runner)
        RepositorioPedidos(config_teste.caminho_banco).criar("p1", texto)
        await runner.session_service.create_session(
            app_name="esteira", user_id="rh", session_id="p1"
        )
        mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
        saidas = []
        async for evento in runner.run_async(user_id="rh", session_id="p1", new_message=mensagem):
            if evento.output is not None and evento.node_info.path.endswith("extrair@1"):
                saidas.append(evento.output)
        return saidas

    yield rodar
    for runner in runners:
        await runner.close()


def _etapas(gravador, etapa):
    return [item["detalhe"] for item in gravador.listar("p1") if item["etapa"] == etapa]


# --- extrair: repetição e gravação do pedido extraído ---


async def test_extrair_grava_pedido_extraido(rodar_no, llm_falso, gravador):
    llm = llm_falso(_json(CARLA))

    saidas = await rodar_no(llm, TEXTO_CARLA)

    assert saidas == [CARLA]
    assert llm.chamadas == 1
    assert llm.prompts == [TEXTO_CARLA]
    assert _etapas(gravador, "pedido_extraido") == [{"rodada": 1, **CARLA}]


async def test_extrair_completa_campos_ausentes_com_null(rodar_no, llm_falso):
    saidas = await rodar_no(llm_falso(_json({"tipo": "desligamento", "pessoa": "Marcos Vieira"})))

    assert saidas == [{**dict.fromkeys(CARLA), "tipo": "desligamento", "pessoa": "Marcos Vieira"}]


async def test_modelo_vazio_repete_ate_tres(rodar_no, llm_falso, gravador):
    llm = llm_falso("", "   ", _json(CARLA))

    saidas = await rodar_no(llm)

    assert saidas == [CARLA]
    assert llm.chamadas == 3
    assert len(_etapas(gravador, "pedido_extraido")) == 1


async def test_erro_da_api_conta_como_tentativa(rodar_no, llm_falso):
    llm = llm_falso(RuntimeError("429 RESOURCE_EXHAUSTED"), _json(CARLA))

    saidas = await rodar_no(llm)

    assert saidas == [CARLA]
    assert llm.chamadas == 2


async def test_modelo_invalido_tres_vezes_falha(rodar_no, llm_falso, gravador, diretorio_falso):
    llm = llm_falso("não é json", "{", '{"tipo": 1')

    saidas = await rodar_no(llm)

    assert len(saidas) == 1
    assert saidas[0]["situacao"] == "falhou"
    assert "após 3 tentativas" in saidas[0]["motivo"]
    assert llm.chamadas == 3
    assert _etapas(gravador, "pedido_extraido") == []
    assert diretorio_falso.chamadas == []
