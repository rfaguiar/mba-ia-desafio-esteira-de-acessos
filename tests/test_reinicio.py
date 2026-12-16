from fastapi.testclient import TestClient

from esteira.app import criar_api
from tests.conftest import CARLA_JSON, montar_workflow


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
