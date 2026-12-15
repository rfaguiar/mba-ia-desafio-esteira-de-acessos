import json

import httpx
import pytest

from esteira.sistemas.nuvem import ClienteNuvem

EMAIL = "carla.mendes@nimbus.dev"
PAPEIS = "/nuvem/papeis"


@pytest.fixture
def nuvem(http, politica):
    return ClienteNuvem(http, politica)


def _atribuicoes(*itens):
    lista = [{"id": i, "email": EMAIL, "papel": p} for i, p in itens]
    return (200, {"atribuicoes": lista})


def _criada(papel="leitura-basica"):
    return (201, {"id": "atr-1", "email": EMAIL, "papel": papel})


async def test_consulta_antes_de_cada_post(falso, nuvem):
    falso.programar("GET", PAPEIS, padrao=_atribuicoes())
    falso.programar("POST", PAPEIS, 503, _criada())

    desfecho = await nuvem.atribuir(EMAIL, "leitura-basica")

    assert (desfecho.sistema, desfecho.recurso, desfecho.resultado) == (
        "nuvem",
        "leitura-basica",
        "criado",
    )
    assert [r.method for r in falso.requisicoes] == ["GET", "POST", "GET", "POST"]
    consulta = falso.requisicoes[0]
    assert consulta.url.params["email"] == EMAIL
    assert json.loads(falso.chamadas("POST")[0].content) == {
        "email": EMAIL,
        "papel": "leitura-basica",
    }
    assert [t.operacao for t in desfecho.tentativas[:2]] == ["listar_atribuicoes", "atribuir_papel"]


async def test_papel_existente_nao_escreve(falso, nuvem):
    falso.programar("GET", PAPEIS, _atribuicoes(("atr-1", "leitura-basica")))

    desfecho = await nuvem.atribuir(EMAIL, "leitura-basica")

    assert desfecho.resultado == "ja_existia"
    assert falso.chamadas("POST") == []


async def test_outro_papel_nao_conta_como_existente(falso, nuvem):
    falso.programar("GET", PAPEIS, _atribuicoes(("atr-1", "risco-leitura")))
    falso.programar("POST", PAPEIS, _criada())

    desfecho = await nuvem.atribuir(EMAIL, "leitura-basica")

    assert desfecho.resultado == "criado"


async def test_grava_e_falha_reconcilia_sem_novo_post(falso, nuvem):
    falso.programar("GET", PAPEIS, _atribuicoes(), _atribuicoes(("atr-1", "leitura-basica")))
    falso.programar("POST", PAPEIS, 504)

    desfecho = await nuvem.atribuir(EMAIL, "leitura-basica")

    assert desfecho.resultado == "criado"
    assert len(falso.chamadas("POST")) == 1
    assert [(t.operacao, t.status, t.decisao) for t in desfecho.tentativas] == [
        ("listar_atribuicoes", 200, "consulta"),
        ("atribuir_papel", 504, "reconciliar"),
        ("listar_atribuicoes", 200, "consulta"),
    ]


async def test_timeout_reconcilia(falso, nuvem):
    falso.programar("GET", PAPEIS, _atribuicoes(), _atribuicoes(("atr-1", "leitura-basica")))
    falso.programar("POST", PAPEIS, httpx.ReadTimeout)

    desfecho = await nuvem.atribuir(EMAIL, "leitura-basica")

    assert desfecho.resultado == "criado"
    assert desfecho.tentativas[1].erro == "timeout"
    assert desfecho.tentativas[1].decisao == "reconciliar"
    assert len(falso.chamadas("POST")) == 1


async def test_revogar_204(falso, nuvem):
    falso.programar("DELETE", f"{PAPEIS}/atr-1", 204)

    desfecho = await nuvem.revogar("atr-1", EMAIL)

    assert (desfecho.recurso, desfecho.resultado) == ("atr-1", "removido")
    assert desfecho.tentativas[0].operacao == "remover_atribuicao"


async def test_revogar_404_nao_encontrado(falso, nuvem):
    falso.programar("DELETE", f"{PAPEIS}/atr-inexistente", (404, {"erro": "não encontrada"}))

    desfecho = await nuvem.revogar("atr-inexistente", EMAIL)

    assert desfecho.resultado == "nao_encontrado"
    assert desfecho.sucesso
    assert (desfecho.tentativas[0].status, desfecho.tentativas[0].decisao) == (404, "sucesso")


async def test_revogar_504_reconcilia_id_ausente(falso, nuvem):
    falso.programar("DELETE", f"{PAPEIS}/atr-1", 504)
    falso.programar("GET", PAPEIS, _atribuicoes(("atr-2", "risco-leitura")))

    desfecho = await nuvem.revogar("atr-1", EMAIL)

    assert desfecho.resultado == "removido"
    assert len(falso.chamadas("DELETE")) == 1


async def test_revogar_504_com_id_presente_repete(falso, nuvem):
    falso.programar("DELETE", f"{PAPEIS}/atr-1", 504, 204)
    falso.programar("GET", PAPEIS, _atribuicoes(("atr-1", "leitura-basica")))

    desfecho = await nuvem.revogar("atr-1", EMAIL)

    assert desfecho.resultado == "removido"
    assert len(falso.chamadas("DELETE")) == 2


async def test_listar(falso, nuvem):
    falso.programar(
        "GET", PAPEIS, _atribuicoes(("atr-1", "leitura-basica"), ("atr-2", "risco-leitura"))
    )

    itens = await nuvem.listar(EMAIL)

    assert itens == [
        {"id": "atr-1", "email": EMAIL, "papel": "leitura-basica"},
        {"id": "atr-2", "email": EMAIL, "papel": "risco-leitura"},
    ]
    assert falso.requisicoes[0].url.params["email"] == EMAIL
