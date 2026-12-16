import re
import sqlite3
from datetime import datetime

import pytest

from esteira.persistencia import (
    BancoIndisponivel,
    RegistroPedido,
    RepositorioPedidos,
    listar_trilha,
    preparar_banco,
    registrar_etapa,
)


def _tabelas(caminho):
    conexao = sqlite3.connect(caminho)
    try:
        linhas = conexao.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
        return {nome for (nome,) in linhas}
    finally:
        conexao.close()


def test_preparar_banco_cria_pasta_e_tabelas(tmp_path):
    caminho = tmp_path / "sub" / "pasta" / "esteira.db"

    preparar_banco(caminho)

    assert caminho.is_file()
    assert {"pedidos", "trilha"} <= _tabelas(caminho)


def test_preparar_banco_idempotente(tmp_path):
    caminho = tmp_path / "esteira.db"
    preparar_banco(caminho)
    RepositorioPedidos(caminho).criar("p1", "texto")

    preparar_banco(caminho)

    assert RepositorioPedidos(caminho).obter("p1") is not None


def test_caminho_invalido_lanca_banco_indisponivel(tmp_path):
    arquivo = tmp_path / "um-arquivo"
    arquivo.write_text("x", "utf-8")
    caminho = arquivo / "esteira.db"

    with pytest.raises(BancoIndisponivel) as erro:
        preparar_banco(caminho)

    assert str(caminho) in str(erro.value)
    assert erro.value.caminho == caminho


@pytest.fixture
def caminho_banco(tmp_path):
    caminho = tmp_path / "esteira.db"
    preparar_banco(caminho)
    return caminho


@pytest.fixture
def repositorio(caminho_banco):
    return RepositorioPedidos(caminho_banco)


def test_pedido_ida_e_volta(repositorio):
    criado = repositorio.criar("p1", "Admissão da Carla")

    assert criado == RegistroPedido(
        pedido_id="p1",
        texto="Admissão da Carla",
        situacao="falhou",
        pendencia=None,
        pedido={"tipo": None, "pessoa": None, "time": None, "cargo": None, "nivel": None},
        acessos={"criados": [], "revogados": []},
    )

    pendencia = {"id": "x1", "tipo": "aprovacao", "mensagem": "Aprova?", "gestor": "g@n.dev"}
    pedido = {"tipo": "admissao", "pessoa": "Carla", "time": "risco", "cargo": "c", "nivel": "n"}
    acessos = {"criados": [{"sistema": "email", "recurso": "carla@nimbus.dev"}], "revogados": []}
    repositorio.atualizar(
        "p1", situacao="aguardando_resposta", pendencia=pendencia, pedido=pedido, acessos=acessos
    )

    lido = repositorio.obter("p1")
    assert lido == RegistroPedido(
        "p1", "Admissão da Carla", "aguardando_resposta", pendencia, pedido, acessos
    )


def test_atualizar_parcial_preserva_demais_campos(repositorio):
    repositorio.criar("p1", "texto")
    repositorio.atualizar("p1", situacao="aguardando_resposta", pendencia={"id": "x"})

    repositorio.atualizar("p1", situacao="concluido", pendencia=None)

    lido = repositorio.obter("p1")
    assert lido.situacao == "concluido"
    assert lido.pendencia is None
    assert lido.pedido["tipo"] is None
    assert lido.acessos == {"criados": [], "revogados": []}


def test_obter_inexistente_devolve_none(repositorio):
    assert repositorio.obter("inexistente") is None


def test_trilha_em_ordem(repositorio, caminho_banco):
    repositorio.criar("p1", "texto")
    for etapa in ("a", "b", "c"):
        registrar_etapa(caminho_banco, "p1", etapa, {"n": etapa})

    trilha = listar_trilha(caminho_banco, "p1")

    assert [item["etapa"] for item in trilha] == ["a", "b", "c"]
    assert [item["detalhe"] for item in trilha] == [{"n": "a"}, {"n": "b"}, {"n": "c"}]
    horarios = [item["horario"] for item in trilha]
    assert horarios == sorted(horarios)
    assert listar_trilha(caminho_banco, "outro") == []


def test_situacao_fora_do_contrato_rejeitada(repositorio):
    repositorio.criar("p1", "texto")

    with pytest.raises(sqlite3.IntegrityError):
        repositorio.atualizar("p1", situacao="xyz")


HORARIO_COM_FUSO = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}[+-]\d{2}:\d{2}$")


def test_trilha_grava_horario_local_com_milissegundos(repositorio, caminho_banco):
    repositorio.criar("p1", "texto")

    registrar_etapa(caminho_banco, "p1", "a", {})

    horario = listar_trilha(caminho_banco, "p1")[0]["horario"]
    assert HORARIO_COM_FUSO.match(horario)
    deslocamento = datetime.fromisoformat(horario).utcoffset()
    assert deslocamento == datetime.now().astimezone().utcoffset()
