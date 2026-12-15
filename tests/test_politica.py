"""Testes da política de acessos calculada em código."""

import json
from pathlib import Path

import pytest

from esteira.politica import (
    CAMINHO_POLITICA,
    Politica,
    PoliticaInvalida,
    carregar_politica,
)

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "politica"


@pytest.fixture(scope="module")
def politica() -> Politica:
    return carregar_politica()


def test_carrega_politica_real(politica):
    assert CAMINHO_POLITICA.name == "politica.json"
    assert isinstance(politica, Politica)
    assert set(politica.por_time) == {"pagamentos", "risco", "plataforma", "dados"}
    assert set(politica.por_nivel) == {"junior", "pleno", "senior"}


def test_politica_sem_secao_e_invalida():
    with pytest.raises(PoliticaInvalida, match="por_nivel"):
        carregar_politica(FIXTURES / "invalida.json")


def test_politica_inexistente_e_invalida():
    with pytest.raises(PoliticaInvalida, match="nao-existe.json"):
        carregar_politica(FIXTURES / "nao-existe.json")


def test_json_malformado_e_invalido(tmp_path):
    arquivo = tmp_path / "quebrada.json"
    arquivo.write_text("{ isto não é json", encoding="utf-8")
    with pytest.raises(PoliticaInvalida, match="quebrada.json"):
        carregar_politica(arquivo)


def _politica_com(tmp_path, **alteracoes) -> Path:
    dados = {
        "todos": {"email": True, "canais": ["geral"]},
        "por_time": {"alfa": {"times_github": ["alfa"]}},
        "por_nivel": {"pleno": {}},
        "sensiveis": {},
    }
    dados.update(alteracoes)
    arquivo = tmp_path / "politica.json"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    return arquivo


def test_categoria_desconhecida_e_invalida(tmp_path):
    arquivo = _politica_com(tmp_path, todos={"slack": ["geral"]})
    with pytest.raises(PoliticaInvalida, match="slack"):
        carregar_politica(arquivo)


@pytest.mark.parametrize(
    "alteracao",
    [
        {"todos": {"email": "sim"}},
        {"todos": {"canais": ["geral", 1]}},
        {"todos": {"canais": "geral"}},
        {"por_time": ["alfa"]},
        {"por_nivel": {"pleno": []}},
        {"sensiveis": {"email": ["x"]}},
        {"sensiveis": {"canais": "geral"}},
    ],
)
def test_estrutura_invalida(tmp_path, alteracao):
    with pytest.raises(PoliticaInvalida):
        carregar_politica(_politica_com(tmp_path, **alteracao))
