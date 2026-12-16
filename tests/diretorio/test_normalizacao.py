import pytest

from esteira.diretorio.normalizacao import (
    limpar_time,
    normalizar,
    pessoa_valida,
    resolver_cargo,
    resolver_nivel,
    resolver_tipo,
)

CARGOS = [
    {"id": "engenheiro-de-software", "nome": "Engenheiro de Software"},
    {"id": "engenheiro-de-dados", "nome": "Engenheiro de Dados"},
    {"id": "analista-de-produto", "nome": "Analista de Produto"},
]
NIVEIS = ["junior", "pleno", "senior"]


def test_normalizar_remove_acentos_e_caixa():
    assert normalizar("Jurídico ") == "juridico"
    assert normalizar("  Engenheiro-de--Software ") == "engenheiro de software"
    assert normalizar("SÊNIOR") == "senior"


@pytest.mark.parametrize(
    ("texto", "esperado"),
    [
        ("time de Risco", "Risco"),
        ("equipe de Dados", "Dados"),
        ("Time da Plataforma", "Plataforma"),
        ("time Pagamentos", "Pagamentos"),
        ("Risco", "Risco"),
        ("  risco  ", "risco"),
    ],
)
def test_limpar_time_remove_prefixos(texto, esperado):
    assert limpar_time(texto) == esperado


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("engenheira de software", "engenheiro-de-software"),
        ("Engenheira de Software plena", "engenheiro-de-software"),
        ("Analista de Produto", "analista-de-produto"),
        ("analista-de-produto", "analista-de-produto"),
        ("engenheiro-de-dados", "engenheiro-de-dados"),
        ("Engenheiro de Dados Sênior", "engenheiro-de-dados"),
    ],
)
def test_resolver_cargo_por_nome_e_flexao(valor, esperado):
    assert resolver_cargo(valor, CARGOS) == esperado


@pytest.mark.parametrize("valor", ["advogado", "", None, "pleno", "engenheiro"])
def test_resolver_cargo_inexistente(valor):
    assert resolver_cargo(valor, CARGOS) is None


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("plena", "pleno"),
        ("Pleno", "pleno"),
        ("Sênior", "senior"),
        ("sr", "senior"),
        ("jr", "junior"),
        ("Júnior", "junior"),
        ("engenheiro-de-software", None),
        ("estagiario", None),
        (None, None),
    ],
)
def test_resolver_nivel_variantes(valor, esperado):
    assert resolver_nivel(valor, NIVEIS) == esperado


def test_resolver_nivel_respeita_niveis_do_diretorio():
    assert resolver_nivel("senior", ["junior", "pleno"]) is None


@pytest.mark.parametrize(
    ("valor", "esperado"),
    [
        ("admissao", "admissao"),
        ("Admissão", "admissao"),
        ("demissão", "desligamento"),
        ("desligamento", "desligamento"),
        ("outro", None),
        (None, None),
    ],
)
def test_resolver_tipo(valor, esperado):
    assert resolver_tipo(valor) == esperado


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("Carla Mendes", True),
        ("Fulano Inexistente da Silva", True),
        ("Carla", False),
        ("", False),
        ("   ", False),
        (None, False),
    ],
)
def test_pessoa_valida_exige_nome_e_sobrenome(nome, esperado):
    assert pessoa_valida(nome) is esperado
