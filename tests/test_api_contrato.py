import re
import sqlite3

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from google.adk import Workflow

from esteira.api.erros import registrar_handlers
from esteira.api.schemas import RespostaPedido
from esteira.app import criar_api
from esteira.persistencia import RegistroPedido
from esteira.workflow.executor import PedidoNaoEncontrado, PendenciaInexistente, RespostaInvalida
from tests.conftest import montar_workflow

CINCO_CAMPOS = {"pedido_id", "situacao", "pendencia", "pedido", "acessos"}
HORARIO_COM_FUSO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2}$")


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
        (
            RespostaInvalida("x"),
            422,
            'resposta inválida: informe {"texto": "..."} ou {"aprovado": true|false}',
        ),
        (RuntimeError("inesperado"), 500, "erro interno"),
    ],
)
def test_handlers_devolvem_json_com_detail(erro, status, detalhe):
    resposta = _app_que_lanca(erro).get("/x")

    assert resposta.status_code == status
    assert resposta.headers["content-type"].startswith("application/json")
    assert resposta.json() == {"detail": detalhe}


# --- rotas ---

TEXTO = "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."


def _contar_pedidos(caminho):
    conexao = sqlite3.connect(caminho)
    try:
        return conexao.execute("SELECT COUNT(*) FROM pedidos").fetchone()[0]
    finally:
        conexao.close()


def test_post_pedidos_201_cinco_campos(cliente):
    resposta = cliente.post("/pedidos", json={"texto": TEXTO})

    assert resposta.status_code == 201
    assert resposta.headers["content-type"].startswith("application/json")
    corpo = resposta.json()
    assert set(corpo) == CINCO_CAMPOS
    assert corpo["situacao"] == "concluido"
    assert corpo["pendencia"] is None
    assert corpo["pedido"] == {
        "tipo": "admissao",
        "pessoa": "Carla Mendes",
        "time": "risco",
        "cargo": "engenheiro-de-software",
        "nivel": "pleno",
    }
    assert len(corpo["acessos"]["criados"]) == 8
    assert all(set(a) == {"sistema", "recurso"} for a in corpo["acessos"]["criados"])
    assert corpo["acessos"]["revogados"] == []


def test_post_sem_texto_422_nao_cria(cliente, config_teste):
    antes = _contar_pedidos(config_teste.caminho_banco)

    resposta = cliente.post("/pedidos", json={})

    assert resposta.status_code == 422
    assert any(erro["loc"][-1] == "texto" for erro in resposta.json()["detail"])
    assert _contar_pedidos(config_teste.caminho_banco) == antes


def test_post_json_malformado_422(cliente, config_teste):
    antes = _contar_pedidos(config_teste.caminho_banco)

    resposta = cliente.post(
        "/pedidos", content='{"texto":', headers={"Content-Type": "application/json"}
    )

    assert resposta.status_code == 422
    assert "detail" in resposta.json()
    assert _contar_pedidos(config_teste.caminho_banco) == antes


def test_post_texto_com_tipo_errado_422(cliente):
    resposta = cliente.post("/pedidos", json={"texto": 123})

    assert resposta.status_code == 422
    assert any(erro["loc"][-1] == "texto" for erro in resposta.json()["detail"])


@pytest.mark.parametrize(
    ("metodo", "caminho", "corpo"),
    [
        ("get", "/pedidos/inexistente", None),
        ("get", "/pedidos/inexistente/trilha", None),
        (
            "post",
            "/pedidos/inexistente/respostas",
            {"pendencia_id": "qualquer", "resposta": {"texto": "É do time de Dados"}},
        ),
    ],
)
def test_rotas_com_id_inexistente_404(cliente, metodo, caminho, corpo):
    resposta = cliente.request(metodo.upper(), caminho, json=corpo)

    assert resposta.status_code == 404
    assert resposta.headers["content-type"].startswith("application/json")
    assert resposta.json() == {"detail": "pedido não encontrado"}


def test_get_pedido_devolve_mesmo_objeto(cliente):
    criado = cliente.post("/pedidos", json={"texto": TEXTO}).json()

    resposta = cliente.get(f"/pedidos/{criado['pedido_id']}")

    assert resposta.status_code == 200
    assert resposta.json() == criado


def test_trilha_lista_etapas(cliente):
    criado = cliente.post("/pedidos", json={"texto": TEXTO}).json()

    resposta = cliente.get(f"/pedidos/{criado['pedido_id']}/trilha")

    assert resposta.status_code == 200
    trilha = resposta.json()
    assert trilha
    assert all(set(item) == {"horario", "etapa", "detalhe"} for item in trilha)
    assert trilha[0]["etapa"] == "pedido_recebido"
    assert [item["horario"] for item in trilha] == sorted(item["horario"] for item in trilha)
    assert trilha[-1]["etapa"] == "pedido_concluido"
    assert all(HORARIO_COM_FUSO.match(item["horario"]) for item in trilha)
    etapas = [item["etapa"] for item in trilha]
    no_executado = etapas.index("no_executado")
    assert no_executado > 0
    assert "preparar_extracao" in trilha[no_executado]["detalhe"]["no"]


def test_responder_sem_pendencia_409(cliente):
    criado = cliente.post("/pedidos", json={"texto": TEXTO}).json()
    url = f"/pedidos/{criado['pedido_id']}"

    resposta = cliente.post(
        f"{url}/respostas", json={"pendencia_id": "nao-existe", "resposta": {"aprovado": True}}
    )

    assert resposta.status_code == 409
    assert resposta.json() == {"detail": "não existe pendência com esse id nesse pedido"}
    assert cliente.get(url).json() == criado


def test_responder_sem_pendencia_id_422(cliente):
    criado = cliente.post("/pedidos", json={"texto": TEXTO}).json()

    resposta = cliente.post(
        f"/pedidos/{criado['pedido_id']}/respostas", json={"resposta": {"texto": "x"}}
    )

    assert resposta.status_code == 422
    assert any(erro["loc"][-1] == "pendencia_id" for erro in resposta.json()["detail"])


def _no_quebra(node_input):
    raise RuntimeError("falha simulada")


def test_erro_na_execucao_vira_falhou_201(config_teste):
    workflow = Workflow(name="esteira", edges=[("START", _no_quebra)])

    with TestClient(criar_api(config_teste, workflow)) as cliente:
        resposta = cliente.post("/pedidos", json={"texto": TEXTO})

    assert resposta.status_code == 201
    assert resposta.json()["situacao"] == "falhou"


# --- pergunta ao RH pela API (modelo e diretório falsos) ---

TEXTO_RODRIGO = "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."
RODRIGO = (
    '{"tipo": "admissao", "pessoa": "Rodrigo Salles", "time": %s,'
    ' "cargo": "analista-de-produto", "nivel": "pleno"}'
)


@pytest.fixture
def cliente_rodrigo(config_teste):
    respostas = [RODRIGO % "null", RODRIGO % '"Jurídico"', RODRIGO % '"dados"']
    with TestClient(criar_api(config_teste, montar_workflow(config_teste, *respostas))) as c:
        yield c


def test_fluxo_do_rodrigo_pela_api(cliente_rodrigo):
    aberto = cliente_rodrigo.post("/pedidos", json={"texto": TEXTO_RODRIGO})
    assert aberto.status_code == 201
    corpo = aberto.json()
    assert corpo["situacao"] == "aguardando_resposta"
    assert corpo["pendencia"]["tipo"] == "dado_faltante"
    assert corpo["pedido"]["cargo"] == "analista-de-produto"
    assert corpo["pedido"]["time"] is None
    url = f"/pedidos/{corpo['pedido_id']}"
    d1 = corpo["pendencia"]["id"]

    invalida = cliente_rodrigo.post(
        f"{url}/respostas", json={"pendencia_id": d1, "resposta": {"aprovado": True}}
    )
    assert invalida.status_code == 422
    assert "detail" in invalida.json()
    assert cliente_rodrigo.get(url).json() == corpo

    juridico = cliente_rodrigo.post(
        f"{url}/respostas", json={"pendencia_id": d1, "resposta": {"texto": "É do time Jurídico"}}
    )
    assert juridico.status_code == 200
    d2 = juridico.json()["pendencia"]["id"]
    assert d2 != d1
    assert juridico.json()["situacao"] == "aguardando_resposta"

    antiga = cliente_rodrigo.post(
        f"{url}/respostas", json={"pendencia_id": d1, "resposta": {"texto": "Dados"}}
    )
    assert antiga.status_code == 409
    assert cliente_rodrigo.get(url).json()["pendencia"]["id"] == d2

    dados = cliente_rodrigo.post(
        f"{url}/respostas", json={"pendencia_id": d2, "resposta": {"texto": "É do time de Dados"}}
    )
    assert dados.status_code == 200
    assert dados.json()["pendencia"] is None
    assert dados.json()["pedido"]["time"] == "dados"

    trilha = cliente_rodrigo.get(f"{url}/trilha").json()
    respostas = [i["detalhe"]["texto"] for i in trilha if i["etapa"] == "resposta_rh"]
    assert respostas == ["É do time Jurídico", "É do time de Dados"]
