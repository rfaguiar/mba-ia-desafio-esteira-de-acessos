"""Testes da regra do endereço de e-mail."""

import pytest

from esteira.email import NomeInvalido, gerar_email


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("Carla Mendes", "carla.mendes@nimbus.dev"),
        ("José da Silva Souza", "jose.souza@nimbus.dev"),
        ("Ana Côrtes", "ana.cortes@nimbus.dev"),
    ],
)
def test_exemplos_do_prd(nome, esperado):
    assert gerar_email(nome) == esperado


def test_espacos_extras():
    assert gerar_email("  Beatriz   Nunes ") == "beatriz.nunes@nimbus.dev"


def test_maiusculas_e_cedilha():
    assert gerar_email("JOÃO Conceição") == "joao.conceicao@nimbus.dev"
    assert gerar_email("  JOÃO   Conceição ") == "joao.conceicao@nimbus.dev"


@pytest.mark.parametrize(
    ("nome", "esperado"),
    [
        ("João D'Ávila", "joao.davila@nimbus.dev"),
        ("Ana-Maria Lopes", "anamaria.lopes@nimbus.dev"),
    ],
)
def test_apostrofo_e_hifen(nome, esperado):
    assert gerar_email(nome) == esperado


@pytest.mark.parametrize("nome", ["Carla", "", "   ", "'", "Carla '"])
def test_nome_unico_invalido(nome):
    with pytest.raises(NomeInvalido):
        gerar_email(nome)
