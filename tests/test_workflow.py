import pytest
from google.adk import Workflow
from google.adk.events import RequestInput

from esteira.app import criar_runner
from esteira.auditoria import Etapa, GravadorTrilha
from esteira.persistencia import RepositorioPedidos, listar_trilha, preparar_banco
from esteira.workflow.executor import PedidoNaoEncontrado, PendenciaInexistente, ServicoPedidos
from esteira.workflow.grafo import MOTIVO_PROVISORIO, criar_app_adk, no_provisorio


def test_no_provisorio_devolve_falhou():
    assert no_provisorio("qualquer") == {"situacao": "falhou", "motivo": MOTIVO_PROVISORIO}


def test_app_adk_e_retomavel():
    app = criar_app_adk()

    assert app.name == "esteira"
    assert app.resumability_config.is_resumable is True
    assert app.root_agent.name == "esteira"


# --- executor com Runner real e DatabaseSessionService em tmp_path ---


def _workflow_com(no):
    return Workflow(name="esteira", edges=[("START", no)])


def no_pausa(node_input):
    return RequestInput(
        message="Qual é o time?", payload={"tipo": "dado_faltante", "campo": "time"}
    )


def no_quebra(node_input):
    raise RuntimeError("falha simulada no nó")


@pytest.fixture
async def montar_servico(config_teste):
    runners = []

    def montar(workflow=None):
        preparar_banco(config_teste.caminho_banco)
        runner = criar_runner(config_teste, workflow)
        runners.append(runner)
        repositorio = RepositorioPedidos(config_teste.caminho_banco)
        return ServicoPedidos(runner, repositorio, GravadorTrilha(config_teste.caminho_banco))

    yield montar
    for runner in runners:
        await runner.close()


async def test_executor_marca_falhou_com_no_provisorio(montar_servico, config_teste):
    servico = montar_servico()

    registro = await servico.executar_pedido("p1", "Admissão da Carla")

    assert registro.situacao == "falhou"
    assert registro.pendencia is None
    assert servico.consultar("p1") == registro
    trilha = listar_trilha(config_teste.caminho_banco, "p1")
    assert [item["etapa"] for item in trilha] == ["pedido_recebido", "pedido_falhou"]
    assert trilha[0]["detalhe"] == {"texto": "Admissão da Carla"}
    assert trilha[1]["detalhe"] == {"motivo": MOTIVO_PROVISORIO}


async def test_executor_grava_pelo_gravador(montar_servico):
    servico = montar_servico()
    gravadas = []

    class GravadorEspiao(GravadorTrilha):
        def registrar(self, pedido_id, etapa, detalhe=None):
            gravadas.append((pedido_id, etapa))
            super().registrar(pedido_id, etapa, detalhe)

    servico.gravador = GravadorEspiao(servico.gravador.caminho_banco)

    await servico.executar_pedido("p1", "texto")

    assert gravadas == [("p1", Etapa.PEDIDO_RECEBIDO), ("p1", Etapa.PEDIDO_FALHOU)]


async def test_falha_na_trilha_nao_interrompe_o_pedido(montar_servico, tmp_path):
    servico = montar_servico()
    pasta = tmp_path / "pasta-no-lugar-do-banco"
    pasta.mkdir()
    servico.gravador = GravadorTrilha(pasta)

    registro = await servico.executar_pedido("p1", "texto")

    assert registro.situacao == "falhou"
    assert registro.pedido_id == "p1"


async def test_executor_cria_sessao_com_id_do_pedido(montar_servico):
    servico = montar_servico()

    await servico.executar_pedido("p1", "texto")

    sessao = await servico.runner.session_service.get_session(
        app_name="esteira", user_id="rh", session_id="p1"
    )
    assert sessao is not None
    assert sessao.events


async def test_executor_detecta_request_input(montar_servico):
    servico = montar_servico(_workflow_com(no_pausa))

    registro = await servico.executar_pedido("p1", "texto")

    assert registro.situacao == "aguardando_resposta"
    assert registro.pendencia["id"]
    assert registro.pendencia["tipo"] == "dado_faltante"
    assert registro.pendencia["mensagem"] == "Qual é o time?"
    assert registro.pendencia["campo"] == "time"


async def test_executor_converte_excecao_em_falhou(montar_servico, config_teste):
    servico = montar_servico(_workflow_com(no_quebra))

    registro = await servico.executar_pedido("p1", "texto")

    assert registro.situacao == "falhou"
    trilha = listar_trilha(config_teste.caminho_banco, "p1")
    assert trilha[-1]["etapa"] == "pedido_falhou"
    assert "falha simulada no nó" in trilha[-1]["detalhe"]["motivo"]


async def test_consultar_e_trilha_de_pedido_inexistente(montar_servico):
    servico = montar_servico()

    with pytest.raises(PedidoNaoEncontrado):
        servico.consultar("inexistente")
    with pytest.raises(PedidoNaoEncontrado):
        servico.trilha("inexistente")


async def test_responder_sem_pendencia_aberta(montar_servico):
    servico = montar_servico()
    await servico.executar_pedido("p1", "texto")

    with pytest.raises(PedidoNaoEncontrado):
        await servico.responder("inexistente", "x", {"texto": "y"})
    with pytest.raises(PendenciaInexistente):
        await servico.responder("p1", "nao-existe", {"aprovado": True})
