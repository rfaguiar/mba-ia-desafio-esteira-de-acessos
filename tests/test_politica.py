"""Testes da política de acessos calculada em código."""

import json
from pathlib import Path

import pytest

from esteira.politica import (
    CAMINHO_POLITICA,
    Acesso,
    ForaDaPolitica,
    Politica,
    PoliticaInvalida,
    calcular_acessos,
    carregar_politica,
    uniao_desligamento,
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


def _pares(acessos) -> list[tuple[str, str]]:
    return [(acesso.sistema, acesso.recurso) for acesso in acessos]


def _recursos(acessos, sistema: str) -> list[str]:
    return [acesso.recurso for acesso in acessos if acesso.sistema == sistema]


def test_risco_pleno(politica):
    resultado = calcular_acessos(politica, "risco", "pleno", "carla.mendes@nimbus.dev")

    assert _pares(resultado.nao_sensiveis) == [
        ("email", "carla.mendes@nimbus.dev"),
        ("github", "risco"),
        ("chat", "geral"),
        ("chat", "avisos"),
        ("chat", "risco"),
        ("nuvem", "leitura-basica"),
        ("nuvem", "risco-leitura"),
        ("nuvem", "deploy-homolog"),
    ]
    assert resultado.sensiveis == ()


def test_plataforma_senior_separa_sensiveis(politica):
    resultado = calcular_acessos(politica, "plataforma", "senior", "beatriz.nunes@nimbus.dev")
    nao_sensiveis = _pares(resultado.nao_sensiveis)

    assert _pares(resultado.sensiveis) == [
        ("github", "infraestrutura"),
        ("nuvem", "deploy-producao"),
    ]
    assert ("nuvem", "deploy-homolog") in nao_sensiveis
    assert ("nuvem", "infra-leitura") in nao_sensiveis
    assert ("github", "plataforma") in nao_sensiveis
    assert ("github", "infraestrutura") not in nao_sensiveis
    assert ("nuvem", "deploy-producao") not in nao_sensiveis
    assert _recursos(resultado.nao_sensiveis, "chat") == ["geral", "avisos", "plataforma"]


def test_pagamentos_junior_bloco_de_nivel_vazio(politica):
    resultado = calcular_acessos(politica, "pagamentos", "junior", "renata.duarte@nimbus.dev")

    assert _recursos(resultado.nao_sensiveis, "nuvem") == ["leitura-basica", "pagamentos-leitura"]
    assert resultado.sensiveis == ()
    assert Acesso("email", "renata.duarte@nimbus.dev") in resultado.nao_sensiveis


def test_email_e_o_primeiro_item(politica):
    resultado = calcular_acessos(politica, "dados", "pleno", "ana.cortes@nimbus.dev")
    assert resultado.nao_sensiveis[0] == Acesso("email", "ana.cortes@nimbus.dev")


def test_sem_repeticao_em_todos_os_perfis(politica):
    for time in politica.por_time:
        for nivel in politica.por_nivel:
            resultado = calcular_acessos(politica, time, nivel, "x.y@nimbus.dev")
            todos = resultado.nao_sensiveis + resultado.sensiveis
            assert len(todos) == len(set(todos)), (time, nivel)


def test_remove_repeticao_entre_blocos():
    politica = carregar_politica(FIXTURES / "com-repeticao.json")
    resultado = calcular_acessos(politica, "alfa", "pleno", "ana.cortes@nimbus.dev")

    assert _recursos(resultado.nao_sensiveis, "chat") == ["geral", "avisos", "alfa"]
    assert _recursos(resultado.nao_sensiveis, "nuvem") == [
        "leitura-basica",
        "alfa-leitura",
        "deploy-homolog",
    ]
    assert _recursos(resultado.nao_sensiveis, "github") == ["alfa"]


def test_time_fora_da_politica(politica):
    with pytest.raises(ForaDaPolitica) as erro:
        calcular_acessos(politica, "juridico", "pleno", "rodrigo.salles@nimbus.dev")
    assert erro.value.categoria == "time"
    assert erro.value.valor == "juridico"
    assert "juridico" in str(erro.value)


def test_nivel_fora_da_politica(politica):
    with pytest.raises(ForaDaPolitica) as erro:
        calcular_acessos(politica, "risco", "estagiario", "carla.mendes@nimbus.dev")
    assert erro.value.categoria == "nivel"
    assert erro.value.valor == "estagiario"


def test_sem_email_na_politica_nao_gera_item(tmp_path):
    arquivo = _politica_com(tmp_path, todos={"canais": ["geral"]})
    resultado = calcular_acessos(carregar_politica(arquivo), "alfa", "pleno", "a.b@nimbus.dev")
    assert _pares(resultado.nao_sensiveis) == [("github", "alfa"), ("chat", "geral")]


def test_as_dict():
    assert Acesso("nuvem", "deploy-homolog").as_dict() == {
        "sistema": "nuvem",
        "recurso": "deploy-homolog",
    }


def test_uniao_desligamento(politica):
    uniao = uniao_desligamento(politica)

    assert uniao.times_github == ("pagamentos", "risco", "plataforma", "infraestrutura", "dados")
    assert uniao.canais == ("geral", "avisos", "pagamentos", "risco", "plataforma", "dados")


def test_uniao_inclui_niveis_e_sensiveis(tmp_path):
    arquivo = _politica_com(
        tmp_path,
        por_nivel={"pleno": {"canais": ["plantao"]}},
        sensiveis={"times_github": ["segredos"], "canais": ["geral"]},
    )
    uniao = uniao_desligamento(carregar_politica(arquivo))

    assert uniao.times_github == ("alfa", "segredos")
    assert uniao.canais == ("geral", "plantao")
