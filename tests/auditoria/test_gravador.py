import asyncio
import logging
import re
import sqlite3
from datetime import UTC, datetime

import pytest

from esteira.auditoria import Etapa, GravadorTrilha
from esteira.persistencia import RepositorioPedidos, preparar_banco

HORARIO_COM_FUSO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2}$")


@pytest.fixture
def banco(tmp_path):
    caminho = tmp_path / "esteira.db"
    preparar_banco(caminho)
    RepositorioPedidos(caminho).criar("p1", "Admissão da Carla")
    return caminho


@pytest.fixture
def gravador(banco):
    return GravadorTrilha(banco)


def test_registrar_e_listar_em_ordem(gravador):
    gravador.registrar("p1", Etapa.PEDIDO_RECEBIDO, {"texto": "Admissão da Carla"})
    gravador.registrar("p1", Etapa.PEDIDO_EXTRAIDO, {"tipo": "admissao", "pessoa": "Carla"})
    gravador.registrar("p1", Etapa.PEDIDO_FALHOU, {"motivo": "x"})

    trilha = gravador.listar("p1")

    assert [item["etapa"] for item in trilha] == [
        "pedido_recebido",
        "pedido_extraido",
        "pedido_falhou",
    ]
    assert trilha[1]["detalhe"] == {"tipo": "admissao", "pessoa": "Carla"}


def test_horario_com_fuso_local(gravador):
    gravador.registrar("p1", Etapa.PEDIDO_EXTRAIDO, {"tipo": "admissao"})

    horario = gravador.listar("p1")[-1]["horario"]

    assert HORARIO_COM_FUSO.match(horario)
    assert datetime.fromisoformat(horario).utcoffset() == datetime.now().astimezone().utcoffset()


def test_detalhe_padrao_e_objeto_vazio(gravador):
    gravador.registrar("p1", Etapa.PEDIDO_CONCLUIDO)

    assert gravador.listar("p1")[-1]["detalhe"] == {}


def test_detalhe_nao_serializavel_vira_texto(gravador):
    instante = datetime(2026, 12, 15, 21, 0, tzinfo=UTC)

    gravador.registrar("p1", Etapa.CHAMADA_SISTEMA, {"inicio": instante})

    assert gravador.listar("p1")[-1]["detalhe"] == {"inicio": str(instante)}


def test_falha_ao_gravar_nao_lanca(tmp_path, caplog):
    pasta = tmp_path / "pasta-no-lugar-do-arquivo"
    pasta.mkdir()
    gravador = GravadorTrilha(pasta)

    with caplog.at_level(logging.ERROR, logger="esteira.auditoria"):
        gravador.registrar("p1", Etapa.CHAMADA_SISTEMA, {"sistema": "chat"})

    erros = [
        r for r in caplog.records if r.name == "esteira.auditoria" and r.levelno == logging.ERROR
    ]
    assert erros
    assert "p1" in erros[0].getMessage()
    assert "chamada_sistema" in erros[0].getMessage()


def test_pedido_inexistente_nao_lanca(gravador, caplog):
    with caplog.at_level(logging.ERROR, logger="esteira.auditoria"):
        gravador.registrar("nao-existe", Etapa.PEDIDO_RECEBIDO, {"texto": "x"})

    assert any("nao-existe" in r.getMessage() for r in caplog.records)
    assert gravador.listar("nao-existe") == []


async def test_gravacoes_concorrentes_preservam_todas(gravador):
    await asyncio.gather(
        *(
            asyncio.to_thread(gravador.registrar, "p1", Etapa.CHAMADA_SISTEMA, {"n": n})
            for n in range(50)
        )
    )

    trilha = gravador.listar("p1")
    assert len(trilha) == 50
    assert {item["detalhe"]["n"] for item in trilha} == set(range(50))


# --- gravação a partir de nós concorrentes (F06) ---


async def _segurar_escrita(banco, segundos: float):
    """Outra conexão segura o bloqueio de escrita e só solta quando o loop roda,
    como o `DatabaseSessionService` (aiosqlite) faz entre dois `await`."""
    ocupante = sqlite3.connect(banco)
    ocupante.execute("BEGIN IMMEDIATE")

    async def soltar():
        await asyncio.sleep(segundos)
        liberado = datetime.now().astimezone()
        ocupante.commit()
        ocupante.close()
        return liberado

    return asyncio.create_task(soltar())


async def test_registrar_async_nao_bloqueia_o_loop_com_o_banco_ocupado(banco, gravador):
    soltura = await _segurar_escrita(banco, 0.2)

    await gravador.registrar_async("p1", Etapa.CHAMADA_SISTEMA, {"sistema": "nuvem"})
    await soltura

    assert [item["detalhe"] for item in gravador.listar("p1")] == [{"sistema": "nuvem"}]


async def test_horario_e_tomado_depois_do_bloqueio_de_escrita(banco, gravador):
    soltura = await _segurar_escrita(banco, 0.2)

    await gravador.registrar_async("p1", Etapa.CHAMADA_SISTEMA, {})
    liberado = await soltura

    horario = datetime.fromisoformat(gravador.listar("p1")[0]["horario"])
    assert horario >= liberado.replace(microsecond=liberado.microsecond // 1000 * 1000)
