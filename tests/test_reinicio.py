from fastapi.testclient import TestClient

from esteira.app import criar_api
from esteira.sistemas import Sistemas
from tests.conftest import CARLA_JSON, NimbusFalso, montar_workflow


def test_pedido_sobrevive_a_nova_instancia(config_teste):
    with TestClient(criar_api(config_teste, montar_workflow(config_teste, CARLA_JSON))) as primeira:
        criado = primeira.post("/pedidos", json={"texto": "Admissão da Carla Mendes"}).json()
        trilha = primeira.get(f"/pedidos/{criado['pedido_id']}/trilha").json()

    with TestClient(criar_api(config_teste, montar_workflow(config_teste))) as segunda:
        consultado = segunda.get(f"/pedidos/{criado['pedido_id']}")
        trilha_depois = segunda.get(f"/pedidos/{criado['pedido_id']}/trilha")

    assert consultado.status_code == 200
    assert consultado.json() == criado
    assert trilha_depois.status_code == 200
    assert trilha_depois.json() == trilha


BEATRIZ_JSON = (
    '{"tipo": "admissao", "pessoa": "Beatriz Nunes", "time": "plataforma",'
    ' "cargo": "engenheiro-de-software", "nivel": "senior"}'
)


def test_pendencia_de_aprovacao_sobrevive_a_nova_instancia_da_api(config_teste):
    nimbus = NimbusFalso()
    with TestClient(
        criar_api(config_teste, montar_workflow(config_teste, BEATRIZ_JSON, nimbus=nimbus))
    ) as primeira:
        criado = primeira.post("/pedidos", json={"texto": "Admissão da Beatriz Nunes"}).json()
    escritas = len(nimbus.escritas())

    with TestClient(
        criar_api(config_teste, montar_workflow(config_teste, nimbus=nimbus))
    ) as segunda:
        consultado = segunda.get(f"/pedidos/{criado['pedido_id']}").json()
        resposta = segunda.post(
            f"/pedidos/{criado['pedido_id']}/respostas",
            json={"pendencia_id": criado["pendencia"]["id"], "resposta": {"aprovado": True}},
        )
        repetida = segunda.post(
            f"/pedidos/{criado['pedido_id']}/respostas",
            json={"pendencia_id": criado["pendencia"]["id"], "resposta": {"aprovado": True}},
        )

    assert criado["situacao"] == "aguardando_resposta"
    assert consultado == criado
    assert consultado["pendencia"]["gestor"]["nome"] == "Bruno Reis"
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["situacao"] == "concluido"
    assert corpo["pendencia"] is None
    assert len(corpo["acessos"]["criados"]) == 10
    assert repetida.status_code == 409
    assert sorted(c["sistema"] for c in nimbus.escritas()[escritas:]) == ["github", "nuvem"]
    assert all(c["efeito"] != "duplicado" for c in nimbus.registro)


async def test_api_real_abre_e_fecha_os_sistemas(config_teste, monkeypatch):
    abertos = []
    original = Sistemas.de_config

    def de_config_espiao(config, **kwargs):
        sistemas = original(config, **kwargs)
        abertos.append(sistemas)
        return sistemas

    monkeypatch.setattr(Sistemas, "de_config", staticmethod(de_config_espiao))
    # A composição real expõe a chave ao SDK pelo ambiente; o monkeypatch restaura.
    monkeypatch.setenv("GOOGLE_API_KEY", config_teste.google_api_key)
    monkeypatch.setenv("GOOGLE_GENAI_USE_VERTEXAI", "FALSE")
    app = criar_api(config_teste)

    async with app.router.lifespan_context(app):
        assert len(abertos) == 1
        assert not abertos[0].http.is_closed
        assert abertos[0].http.base_url == "http://localhost:8100"

    assert abertos[0].http.is_closed
