import json

import httpx
import pytest

from esteira.sistemas.chat import ClienteChat, chave_idempotencia

EMAIL = "carla.mendes@nimbus.dev"
PEDIDO = "pedido-f03"
MEMBROS = "/chat/canais/geral/membros"
MEMBRO = f"{MEMBROS}/{EMAIL}"
CHAVE = f"{PEDIDO}:geral:{EMAIL}"


@pytest.fixture
def chat(http, politica):
    return ClienteChat(http, politica)


def _registros(canal, *emails):
    registros = [
        {"id": f"chat-{i}", "canal": canal, "email": e} for i, e in enumerate(emails, start=1)
    ]
    return (200, {"canal": canal, "registros": registros})


def _criado():
    return (201, {"id": "chat-1", "canal": "geral", "email": EMAIL})


def test_chave_deterministica():
    assert chave_idempotencia(PEDIDO, "geral", EMAIL) == CHAVE
    assert chave_idempotencia(PEDIDO, "geral", EMAIL) == chave_idempotencia(PEDIDO, "geral", EMAIL)


async def test_criado_com_corpo_e_chave(falso, chat):
    falso.programar("GET", MEMBROS, _registros("geral", "outra.pessoa@nimbus.dev"))
    falso.programar("POST", MEMBROS, _criado())

    desfecho = await chat.adicionar("geral", EMAIL, PEDIDO)

    assert (desfecho.sistema, desfecho.recurso, desfecho.resultado) == ("chat", "geral", "criado")
    [post] = falso.chamadas("POST")
    assert json.loads(post.content) == {"email": EMAIL}
    assert post.headers["Idempotency-Key"] == CHAVE


async def test_mesma_chave_em_todas_as_tentativas(falso, chat):
    falso.programar("GET", MEMBROS, padrao=_registros("geral"))
    falso.programar("POST", MEMBROS, 503, httpx.ConnectError, 504, _criado())

    desfecho = await chat.adicionar("geral", EMAIL, PEDIDO)

    assert desfecho.resultado == "criado"
    posts = falso.chamadas("POST")
    assert len(posts) == 4
    assert {p.headers["Idempotency-Key"] for p in posts} == {CHAVE}


async def test_consulta_antes_e_presente_nao_escreve(falso, chat):
    falso.programar("GET", MEMBROS, _registros("geral", EMAIL))

    desfecho = await chat.adicionar("geral", EMAIL, PEDIDO)

    assert desfecho.resultado == "ja_existia"
    assert falso.chamadas("POST") == []
    assert [t.decisao for t in desfecho.tentativas] == ["consulta"]


async def test_indisponivel_tres_vezes_conclui_com_um_post_efetivo(falso, chat):
    falso.programar("GET", MEMBROS, padrao=_registros("geral"))
    falso.programar("POST", MEMBROS, 503, 503, 503, _criado())

    desfecho = await chat.adicionar("geral", EMAIL, PEDIDO)

    assert desfecho.resultado == "criado"
    escritas = [t for t in desfecho.tentativas if t.operacao == "adicionar_membro"]
    assert [t.status for t in escritas] == [503, 503, 503, 201]
    assert [t.operacao for t in desfecho.tentativas] == [
        "listar_membros",
        "adicionar_membro",
    ] * 4
    assert [t.numero for t in desfecho.tentativas] == list(range(1, 9))


async def test_504_reconcilia_e_nao_reenvia(falso, chat):
    falso.programar("GET", MEMBROS, _registros("geral"), _registros("geral", EMAIL))
    falso.programar("POST", MEMBROS, 504)

    desfecho = await chat.adicionar("geral", EMAIL, PEDIDO)

    assert desfecho.resultado == "criado"
    assert len(falso.chamadas("POST")) == 1
    assert desfecho.tentativas[1].decisao == "reconciliar"


async def test_200_da_chave_e_ja_existia(falso, chat):
    falso.programar("GET", MEMBROS, _registros("geral"))
    falso.programar("POST", MEMBROS, (200, {"id": "chat-1", "canal": "geral", "email": EMAIL}))

    desfecho = await chat.adicionar("geral", EMAIL, PEDIDO)

    assert desfecho.resultado == "ja_existia"


async def test_remover_204(falso, chat):
    falso.programar("DELETE", MEMBRO, 204)

    desfecho = await chat.remover("geral", EMAIL)

    assert desfecho.resultado == "removido"
    assert desfecho.tentativas[0].operacao == "remover_membro"
    assert falso.chamadas("GET") == []


async def test_remover_504_reconcilia(falso, chat):
    falso.programar("DELETE", MEMBRO, 504)
    falso.programar("GET", MEMBROS, _registros("geral", "outra.pessoa@nimbus.dev"))

    desfecho = await chat.remover("geral", EMAIL)

    assert desfecho.resultado == "removido"
    assert len(falso.chamadas("DELETE")) == 1


async def test_canais_da_pessoa(falso, chat):
    falso.programar("GET", MEMBROS, _registros("geral", EMAIL))
    falso.programar("GET", "/chat/canais/risco/membros", _registros("risco"))
    falso.programar("GET", "/chat/canais/infra/membros", _registros("infra", EMAIL, EMAIL))

    canais = await chat.canais_da_pessoa(EMAIL, ["geral", "risco", "infra"])

    assert canais == ["geral", "infra"]
