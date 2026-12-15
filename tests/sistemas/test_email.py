import json

import httpx
import pytest

from esteira.sistemas.email import ClienteEmail

EMAIL = "carla.mendes@nimbus.dev"
CONTAS = "/email/contas"
CONTA = f"/email/contas/{EMAIL}"


@pytest.fixture
def email(http, politica):
    return ClienteEmail(http, politica)


def _contas(*contas):
    return (200, {"contas": list(contas)})


async def test_criar_201_criado(falso, email):
    falso.programar("POST", CONTAS, (201, {"email": EMAIL}))

    desfecho = await email.criar(EMAIL)

    assert (desfecho.sistema, desfecho.recurso, desfecho.resultado) == ("email", EMAIL, "criado")
    [tentativa] = desfecho.tentativas
    assert (tentativa.operacao, tentativa.status, tentativa.decisao) == (
        "criar_conta",
        201,
        "sucesso",
    )
    [post] = falso.chamadas("POST", CONTAS)
    assert json.loads(post.content) == {"email": EMAIL}


async def test_criar_409_ja_existia(falso, email):
    falso.programar("POST", CONTAS, (409, {"erro": "conta já existe"}))

    desfecho = await email.criar(EMAIL)

    assert desfecho.resultado == "ja_existia"
    assert desfecho.sucesso


async def test_criar_503_repete_e_conclui(falso, email):
    falso.programar("POST", CONTAS, 503, 503, (201, {"email": EMAIL}))

    desfecho = await email.criar(EMAIL)

    assert desfecho.resultado == "criado"
    assert [t.status for t in desfecho.tentativas] == [503, 503, 201]
    assert falso.chamadas("GET") == []


async def test_criar_504_reconcilia_e_nao_repete_post(falso, email):
    falso.programar("POST", CONTAS, 504)
    falso.programar("GET", CONTAS, _contas(EMAIL))

    desfecho = await email.criar(EMAIL)

    assert desfecho.resultado == "criado"
    assert len(falso.chamadas("POST")) == 1
    assert [t.operacao for t in desfecho.tentativas] == ["criar_conta", "listar_contas"]


async def test_criar_504_reconcilia_e_repete_quando_ausente(falso, email):
    falso.programar("POST", CONTAS, 504, (201, {"email": EMAIL}))
    falso.programar("GET", CONTAS, _contas())

    desfecho = await email.criar(EMAIL)

    assert desfecho.resultado == "criado"
    assert [r.method for r in falso.requisicoes] == ["POST", "GET", "POST"]


async def test_criar_timeout_reconcilia(falso, email):
    falso.programar("POST", CONTAS, httpx.ReadTimeout)
    falso.programar("GET", CONTAS, _contas(EMAIL))

    desfecho = await email.criar(EMAIL)

    assert desfecho.resultado == "criado"
    assert desfecho.tentativas[0].erro == "timeout"


async def test_criar_422_falha_sem_repetir(falso, email):
    falso.programar("POST", CONTAS, (422, {"erro": "requisição inválida"}))

    desfecho = await email.criar("nao-e-email")

    assert desfecho.resultado == "falhou"
    assert len(desfecho.tentativas) == 1
    assert "422" in desfecho.motivo


async def test_remover_204(falso, email):
    falso.programar("DELETE", CONTA, 204)

    desfecho = await email.remover(EMAIL)

    assert desfecho.resultado == "removido"
    assert desfecho.tentativas[0].operacao == "remover_conta"


async def test_remover_404_nao_encontrado(falso, email):
    falso.programar("DELETE", CONTA, (404, {"erro": "conta não encontrada"}))

    desfecho = await email.remover(EMAIL)

    assert desfecho.resultado == "nao_encontrado"
    assert desfecho.sucesso


async def test_remover_503_duas_vezes_conclui(falso, email):
    falso.programar("DELETE", CONTA, 503, 503, 204)

    desfecho = await email.remover(EMAIL)

    assert desfecho.resultado == "removido"
    assert [t.status for t in desfecho.tentativas] == [503, 503, 204]
    assert [t.decisao for t in desfecho.tentativas] == ["repetir", "repetir", "sucesso"]


async def test_remover_504_reconcilia_conta_ausente(falso, email):
    falso.programar("DELETE", CONTA, 504)
    falso.programar("GET", CONTAS, _contas())

    desfecho = await email.remover(EMAIL)

    assert desfecho.resultado == "removido"
    assert len(falso.chamadas("DELETE")) == 1


async def test_existe(falso, email):
    falso.programar("GET", CONTAS, _contas(EMAIL), _contas())

    assert await email.existe(EMAIL) is True
    assert await email.existe(EMAIL) is False
