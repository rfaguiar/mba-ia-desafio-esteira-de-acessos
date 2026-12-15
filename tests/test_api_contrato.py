import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from esteira.api.erros import registrar_handlers
from esteira.api.schemas import RespostaPedido
from esteira.persistencia import RegistroPedido
from esteira.workflow.executor import PedidoNaoEncontrado, PendenciaInexistente

CINCO_CAMPOS = {"pedido_id", "situacao", "pendencia", "pedido", "acessos"}


# --- schemas e mapeamento de erros ---


def test_resposta_pedido_tem_exatamente_cinco_campos():
    registro = RegistroPedido(pedido_id="p1", texto="não sai na resposta", situacao="falhou")

    corpo = RespostaPedido.do_registro(registro).model_dump(mode="json")

    assert set(corpo) == CINCO_CAMPOS
    assert corpo["pendencia"] is None
    assert corpo["pedido"] == {
        "tipo": None,
        "pessoa": None,
        "time": None,
        "cargo": None,
        "nivel": None,
    }
    assert corpo["acessos"] == {"criados": [], "revogados": []}


def test_pendencia_de_aprovacao_preserva_campos_extras():
    pendencia = {
        "id": "x1",
        "tipo": "aprovacao",
        "mensagem": "Aprova?",
        "gestor": "gestor@nimbus.dev",
        "acessos": [{"sistema": "github", "recurso": "infraestrutura"}],
    }
    registro = RegistroPedido("p1", "t", "aguardando_resposta", pendencia=pendencia)

    corpo = RespostaPedido.do_registro(registro).model_dump(mode="json")

    assert corpo["pendencia"] == pendencia


def _app_que_lanca(erro):
    app = FastAPI()
    registrar_handlers(app)

    @app.get("/x")
    async def lancar():
        raise erro

    return TestClient(app, raise_server_exceptions=False)


@pytest.mark.parametrize(
    ("erro", "status", "detalhe"),
    [
        (PedidoNaoEncontrado("p"), 404, "pedido não encontrado"),
        (PendenciaInexistente("x"), 409, "não existe pendência com esse id nesse pedido"),
        (RuntimeError("inesperado"), 500, "erro interno"),
    ],
)
def test_handlers_devolvem_json_com_detail(erro, status, detalhe):
    resposta = _app_que_lanca(erro).get("/x")

    assert resposta.status_code == status
    assert resposta.headers["content-type"].startswith("application/json")
    assert resposta.json() == {"detail": detalhe}
