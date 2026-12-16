import logging
from types import SimpleNamespace

import pytest
from google.adk.events import Event
from google.adk.events.event import NodeInfo
from google.adk.plugins.base_plugin import BasePlugin

from esteira.app import criar_runner
from esteira.auditoria import GravadorTrilha, PluginTrilha
from esteira.auditoria.plugin import resumir
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.executor import ServicoPedidos
from esteira.workflow.grafo import criar_app_adk
from tests.conftest import CARLA_JSON, montar_workflow


@pytest.fixture
def gravador(tmp_path):
    caminho = tmp_path / "esteira.db"
    preparar_banco(caminho)
    RepositorioPedidos(caminho).criar("p1", "texto")
    return GravadorTrilha(caminho)


@pytest.fixture
def plugin(gravador):
    return PluginTrilha(gravador)


def _contexto(pedido_id="p1"):
    return SimpleNamespace(session=SimpleNamespace(id=pedido_id))


def test_plugin_e_um_base_plugin(plugin):
    assert isinstance(plugin, BasePlugin)
    assert plugin.name == "trilha"


async def test_evento_com_saida_grava_no_executado(plugin, gravador):
    evento = Event(
        author="esteira",
        output={"situacao": "falhou"},
        node_info=NodeInfo(path="esteira/no_provisorio"),
    )

    await plugin.on_event_callback(invocation_context=_contexto(), event=evento)

    item = gravador.listar("p1")[-1]
    assert item["etapa"] == "no_executado"
    assert item["detalhe"]["no"] == "esteira/no_provisorio"
    assert "falhou" in item["detalhe"]["saida"]


async def test_evento_sem_caminho_usa_autor(plugin, gravador):
    evento = Event(author="extrator", output="ok")

    await plugin.on_event_callback(invocation_context=_contexto(), event=evento)

    assert gravador.listar("p1")[-1]["detalhe"] == {"no": "extrator", "saida": "ok"}


async def test_evento_sem_saida_nao_grava(plugin, gravador):
    evento = Event(author="esteira", node_info=NodeInfo(path="esteira/no"))

    await plugin.on_event_callback(invocation_context=_contexto(), event=evento)

    assert gravador.listar("p1") == []


def test_saida_grande_e_cortada():
    resumo = resumir("x" * 10_000)

    assert len(resumo) == 2_001
    assert resumo.endswith("…")


def test_saida_pequena_fica_inteira():
    assert resumir({"a": "ção"}) == '{"a": "ção"}'
    assert resumir("texto") == "texto"


async def test_ferramenta_grava_ferramenta_chamada(plugin, gravador):
    await plugin.after_tool_callback(
        tool=SimpleNamespace(name="buscar_colaborador"),
        tool_args={"email": "carla.mendes@nimbus.dev"},
        tool_context=_contexto(),
        result={"encontrado": True},
    )

    item = gravador.listar("p1")[-1]
    assert item["etapa"] == "ferramenta_chamada"
    assert item["detalhe"]["ferramenta"] == "buscar_colaborador"
    assert "carla.mendes@nimbus.dev" in item["detalhe"]["argumentos"]
    assert "encontrado" in item["detalhe"]["resultado"]


async def test_erro_de_execucao_grava(plugin, gravador):
    await plugin.on_run_error_callback(
        invocation_context=_contexto(), error=RuntimeError("quebrou")
    )

    item = gravador.listar("p1")[-1]
    assert item["etapa"] == "erro_execucao"
    assert item["detalhe"] == {"erro": "RuntimeError: quebrou"}


async def test_callbacks_devolvem_none(plugin):
    contexto = _contexto()
    evento = Event(author="esteira", output="x")

    assert await plugin.on_event_callback(invocation_context=contexto, event=evento) is None
    assert (
        await plugin.after_tool_callback(
            tool=SimpleNamespace(name="t"), tool_args={}, tool_context=contexto, result={}
        )
        is None
    )
    assert (
        await plugin.on_run_error_callback(invocation_context=contexto, error=ValueError()) is None
    )


async def test_erro_dentro_do_callback_nao_propaga(plugin, caplog):
    sem_sessao = SimpleNamespace()

    with caplog.at_level(logging.ERROR, logger="esteira.auditoria"):
        resultado = await plugin.on_event_callback(
            invocation_context=sem_sessao, event=Event(author="a", output="x")
        )

    assert resultado is None
    assert any(r.name == "esteira.auditoria" for r in caplog.records)


# --- plugin registrado no App, com Runner real e o grafo completo ---


def test_app_adk_registra_plugins(plugin, config_teste):
    app = criar_app_adk(montar_workflow(config_teste), plugins=[plugin])

    assert app.plugins == [plugin]


async def test_plugin_com_runner_real_registra_os_nos(config_teste):
    preparar_banco(config_teste.caminho_banco)
    gravador = GravadorTrilha(config_teste.caminho_banco)
    workflow = montar_workflow(config_teste, CARLA_JSON)
    runner = criar_runner(config_teste, workflow, plugins=[PluginTrilha(gravador)])
    servico = ServicoPedidos(runner, RepositorioPedidos(config_teste.caminho_banco), gravador)
    try:
        await servico.executar_pedido("p1", "Admissão da Carla")
    finally:
        await runner.close()

    trilha = gravador.listar("p1")
    etapas = [item["etapa"] for item in trilha]
    assert etapas[0] == "pedido_recebido"
    assert etapas[-1] == "pedido_concluido"
    nos = [item["detalhe"]["no"] for item in trilha if item["etapa"] == "no_executado"]
    for nome in ("preparar_extracao", "extrair", "conferir", "calcular_acessos", "encerrar"):
        assert any(nome in no for no in nos), nome
