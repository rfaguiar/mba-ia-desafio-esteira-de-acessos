import logging
from dataclasses import replace
from datetime import datetime

import httpx
import pytest

from esteira.sistemas.retentativa import (
    ConsultaFalhou,
    Passo,
    PoliticaRetentativa,
    consultar_com_retentativa,
    executar_com_retentativa,
)

RECURSO = "carla.mendes@nimbus.dev"


@pytest.fixture
def politica(dormir_falso):
    return PoliticaRetentativa(dormir=dormir_falso)


def _passo(http, *, consultar_antes=False):
    """Passo genérico: escrita em POST /x (201) e consulta em GET /x (lista `itens`)."""
    return Passo(
        escrita="criar_conta",
        escrever=lambda: http.post("/x", json={"email": RECURSO}),
        interpretar=lambda r: "criado" if r.status_code == 201 else None,
        consulta="listar_contas",
        consultar=lambda: http.get("/x"),
        efeito_feito=lambda r: RECURSO in r.json()["itens"],
        consultar_antes=consultar_antes,
    )


async def _executar(http, politica, passo=None, ao_tentar=None):
    return await executar_com_retentativa(
        "email", RECURSO, passo or _passo(http), politica, ao_tentar
    )


async def test_sucesso_na_primeira(falso, http, politica):
    falso.programar("POST", "/x", 201)

    desfecho = await _executar(http, politica)

    assert desfecho.resultado == "criado"
    assert desfecho.sucesso
    assert desfecho.motivo is None
    [tentativa] = desfecho.tentativas
    assert (tentativa.numero, tentativa.status, tentativa.decisao) == (1, 201, "sucesso")
    assert (tentativa.sistema, tentativa.operacao, tentativa.recurso) == (
        "email",
        "criar_conta",
        RECURSO,
    )


async def test_backoff_exponencial_com_teto(falso, http, politica, dormir_falso):
    falso.programar("POST", "/x", *[503] * 6, 201)

    desfecho = await _executar(http, politica)

    assert desfecho.resultado == "criado"
    assert [t.decisao for t in desfecho.tentativas] == ["repetir"] * 6 + ["sucesso"]
    assert dormir_falso.esperas == pytest.approx([0.2, 0.4, 0.8, 1.6, 2.0, 2.0])


async def test_limite_de_tentativas(falso, http, politica):
    falso.programar("POST", "/x", padrao=503)

    desfecho = await _executar(http, politica)

    assert desfecho.resultado == "falhou"
    assert not desfecho.sucesso
    assert len(desfecho.tentativas) == 30
    assert [t.numero for t in desfecho.tentativas] == list(range(1, 31))
    assert desfecho.motivo == f"limite de tentativas esgotado em email/{RECURSO}"


async def test_limite_configuravel(falso, http, dormir_falso):
    falso.programar("POST", "/x", padrao=503)
    politica = PoliticaRetentativa(max_tentativas=3, dormir=dormir_falso)

    desfecho = await _executar(http, politica)

    assert len(desfecho.tentativas) == 3
    assert len(dormir_falso.esperas) == 2


async def test_status_inesperado_nao_repete(falso, http, politica, dormir_falso):
    falso.programar("POST", "/x", (422, {"erro": "requisição inválida"}))

    desfecho = await _executar(http, politica)

    assert desfecho.resultado == "falhou"
    assert len(falso.chamadas("POST")) == 1
    [tentativa] = desfecho.tentativas
    assert (tentativa.status, tentativa.decisao) == (422, "falhar")
    assert "422" in desfecho.motivo
    assert "requisição inválida" in desfecho.motivo
    assert desfecho.motivo.startswith(f"status inesperado 422 em email/{RECURSO}: ")
    assert dormir_falso.esperas == []


@pytest.mark.parametrize(
    ("falha", "erro"),
    [(504, None), (httpx.ReadTimeout, "timeout"), (httpx.ReadError, "leitura")],
)
async def test_resultado_desconhecido_vira_reconciliar(falso, http, politica, falha, erro):
    falso.programar("POST", "/x", falha, 201)
    falso.programar("GET", "/x", (200, {"itens": []}))

    desfecho = await _executar(http, politica)

    primeira, consulta, escrita = desfecho.tentativas
    assert (primeira.erro, primeira.decisao) == (erro, "reconciliar")
    assert primeira.status == (504 if falha == 504 else None)
    assert (consulta.operacao, consulta.decisao, consulta.status) == (
        "listar_contas",
        "consulta",
        200,
    )
    assert escrita.decisao == "sucesso"
    assert [r.method for r in falso.requisicoes] == ["POST", "GET", "POST"]


async def test_timeout_vira_reconciliar(falso, http, politica):
    falso.programar("POST", "/x", httpx.ReadTimeout)
    falso.programar("GET", "/x", (200, {"itens": [RECURSO]}))

    desfecho = await _executar(http, politica)

    assert desfecho.tentativas[0].erro == "timeout"
    assert desfecho.tentativas[0].decisao == "reconciliar"
    assert falso.requisicoes[1].method == "GET"
    assert desfecho.resultado == "criado"
    assert len(falso.chamadas("POST")) == 1


async def test_reconciliacao_encontra_efeito_de_remocao(falso, http, politica):
    passo = replace(
        _passo(http),
        resultado_do_efeito="removido",
        efeito_feito=lambda r: RECURSO not in r.json()["itens"],
    )
    falso.programar("POST", "/x", 504)
    falso.programar("GET", "/x", (200, {"itens": []}))

    desfecho = await _executar(http, politica, passo)

    assert desfecho.resultado == "removido"
    assert len(falso.chamadas("POST")) == 1


async def test_conexao_recusada_repete(falso, http, politica):
    falso.programar("POST", "/x", httpx.ConnectError, 201)

    desfecho = await _executar(http, politica)

    assert desfecho.tentativas[0].erro == "conexao"
    assert desfecho.tentativas[0].decisao == "repetir"
    assert [r.method for r in falso.requisicoes] == ["POST", "POST"]
    assert desfecho.resultado == "criado"


async def test_consulta_que_falha_conta_e_repete_a_consulta(falso, http, politica, dormir_falso):
    falso.programar("POST", "/x", 504, 201)
    falso.programar("GET", "/x", 503, (200, {"itens": []}))

    desfecho = await _executar(http, politica)

    assert [(t.operacao, t.decisao) for t in desfecho.tentativas] == [
        ("criar_conta", "reconciliar"),
        ("listar_contas", "repetir"),
        ("listar_contas", "consulta"),
        ("criar_conta", "sucesso"),
    ]
    assert dormir_falso.esperas == pytest.approx([0.2, 0.4])


async def test_consultar_antes_e_efeito_presente_e_ja_existia(falso, http, politica):
    falso.programar("GET", "/x", (200, {"itens": [RECURSO]}))

    desfecho = await _executar(http, politica, _passo(http, consultar_antes=True))

    assert desfecho.resultado == "ja_existia"
    assert falso.chamadas("POST") == []


async def test_consultar_antes_de_cada_escrita(falso, http, politica):
    falso.programar("GET", "/x", padrao=(200, {"itens": []}))
    falso.programar("POST", "/x", 503, 201)

    desfecho = await _executar(http, politica, _passo(http, consultar_antes=True))

    assert [r.method for r in falso.requisicoes] == ["GET", "POST", "GET", "POST"]
    assert [t.decisao for t in desfecho.tentativas] == [
        "consulta",
        "repetir",
        "consulta",
        "sucesso",
    ]
    assert desfecho.resultado == "criado"


async def test_callback_recebe_cada_tentativa_em_ordem(falso, http, politica):
    falso.programar("POST", "/x", 503, 201)
    recebidas = []

    async def ao_tentar(tentativa):
        recebidas.append(tentativa)

    desfecho = await _executar(http, politica, ao_tentar=ao_tentar)

    assert [t.numero for t in recebidas] == [1, 2]
    assert tuple(recebidas) == desfecho.tentativas


async def test_erro_no_callback_nao_interrompe(falso, http, politica, caplog):
    falso.programar("POST", "/x", 503, 201)

    async def ao_tentar(tentativa):
        raise RuntimeError("callback quebrado")

    with caplog.at_level(logging.ERROR):
        desfecho = await _executar(http, politica, ao_tentar=ao_tentar)

    assert desfecho.resultado == "criado"
    assert len(desfecho.tentativas) == 2
    assert "callback quebrado" in caplog.text


async def test_horarios_com_fuso(falso, http, politica):
    falso.programar("POST", "/x", 503, 201)

    desfecho = await _executar(http, politica)

    for tentativa in desfecho.tentativas:
        inicio = datetime.fromisoformat(tentativa.inicio)
        fim = datetime.fromisoformat(tentativa.fim)
        assert inicio.utcoffset() is not None
        assert fim.utcoffset() is not None
        assert inicio <= fim


async def test_consultar_com_retentativa_repete_ate_200(falso, http, politica):
    falso.programar("GET", "/x", 503, httpx.ConnectError, (200, {"itens": []}))
    recebidas = []

    async def ao_tentar(tentativa):
        recebidas.append(tentativa)

    resposta = await consultar_com_retentativa(
        "email", "listar_contas", "*", lambda: http.get("/x"), politica, ao_tentar
    )

    assert resposta.json() == {"itens": []}
    assert [t.decisao for t in recebidas] == ["repetir", "repetir", "consulta"]


async def test_consultar_com_retentativa_esgota_e_lanca(falso, http, dormir_falso):
    falso.programar("GET", "/x", padrao=503)
    politica = PoliticaRetentativa(max_tentativas=2, dormir=dormir_falso)

    with pytest.raises(ConsultaFalhou, match="email/\\*"):
        await consultar_com_retentativa(
            "email", "listar_contas", "*", lambda: http.get("/x"), politica
        )
