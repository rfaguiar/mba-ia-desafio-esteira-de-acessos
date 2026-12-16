import httpx
import pytest

from esteira.sistemas.github import ClienteGithub

EMAIL = "carla.mendes@nimbus.dev"
MEMBRO = f"/github/times/risco/membros/{EMAIL}"
MEMBROS = "/github/times/risco/membros"


@pytest.fixture
def github(http, politica):
    return ClienteGithub(http, politica)


def _membro(ja_era_membro):
    return (200, {"time": "risco", "email": EMAIL, "ja_era_membro": ja_era_membro})


def _membros(time, *membros):
    return (200, {"time": time, "membros": list(membros)})


async def test_adicionar_novo_criado(falso, github):
    falso.programar("PUT", MEMBRO, _membro(False))

    desfecho = await github.adicionar("risco", EMAIL)

    assert (desfecho.sistema, desfecho.recurso, desfecho.resultado) == (
        "github",
        "risco",
        "criado",
    )
    assert desfecho.tentativas[0].operacao == "adicionar_membro"


async def test_adicionar_ja_membro_ja_existia(falso, github):
    falso.programar("PUT", MEMBRO, _membro(True))

    desfecho = await github.adicionar("risco", EMAIL)

    assert desfecho.resultado == "ja_existia"


async def test_adicionar_503_repete_o_put(falso, github):
    falso.programar("PUT", MEMBRO, 503, _membro(False))

    desfecho = await github.adicionar("risco", EMAIL)

    assert desfecho.resultado == "criado"
    assert [r.method for r in falso.requisicoes] == ["PUT", "PUT"]


async def test_adicionar_504_reconcilia(falso, github):
    falso.programar("PUT", MEMBRO, 504)
    falso.programar("GET", MEMBROS, _membros("risco", EMAIL))

    desfecho = await github.adicionar("risco", EMAIL)

    assert desfecho.resultado == "criado"
    assert len(falso.chamadas("PUT")) == 1


async def test_remover_204_removido(falso, github):
    falso.programar("DELETE", MEMBRO, 204)

    desfecho = await github.remover("risco", EMAIL)

    assert desfecho.resultado == "removido"
    assert desfecho.tentativas[0].operacao == "remover_membro"


async def test_remover_503_duas_vezes_conclui(falso, github):
    falso.programar("DELETE", MEMBRO, 503, 503, 204)

    desfecho = await github.remover("risco", EMAIL)

    assert [t.status for t in desfecho.tentativas] == [503, 503, 204]
    assert desfecho.resultado == "removido"


async def test_remover_timeout_reconcilia(falso, github):
    falso.programar("DELETE", MEMBRO, httpx.ReadTimeout)
    falso.programar("GET", MEMBROS, _membros("risco"))

    desfecho = await github.remover("risco", EMAIL)

    assert desfecho.resultado == "removido"
    assert desfecho.tentativas[0].erro == "timeout"
    assert len(falso.chamadas("DELETE")) == 1


async def test_times_da_pessoa_filtra_pelos_membros(falso, github):
    falso.programar("GET", "/github/times/risco/membros", _membros("risco", EMAIL))
    falso.programar("GET", "/github/times/infraestrutura/membros", _membros("infraestrutura"))
    falso.programar("GET", "/github/times/plataforma/membros", _membros("plataforma", EMAIL))

    times = await github.times_da_pessoa(EMAIL, ["risco", "infraestrutura", "plataforma"])

    assert times == ["risco", "plataforma"]
