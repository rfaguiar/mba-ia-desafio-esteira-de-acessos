"""Funções puras da revogação do desligamento (F07)."""

from esteira.sistemas import Desfecho
from esteira.workflow.revogacao import (
    ORDEM_RAMOS_DESLIGAMENTO,
    consolidar_revogacao,
    papeis_revogados,
    revogados_do_ramo,
)

UNIAO_TIMES = ["pagamentos", "risco", "plataforma", "infraestrutura", "dados"]


def _d(sistema, recurso, resultado="removido", motivo=None):
    return Desfecho(sistema, recurso, resultado, (), motivo)


def _a(sistema, recurso):
    return {"sistema": sistema, "recurso": recurso}


def test_revogados_do_ramo_lista_so_o_que_a_pessoa_tinha():
    desfechos = {t: _d("github", t) for t in UNIAO_TIMES}

    revogados, falhas = revogados_do_ramo("github", ["pagamentos"], desfechos)

    assert revogados == [_a("github", "pagamentos")]
    assert falhas == []


def test_revogados_do_ramo_nao_encontrado_conta_como_revogado():
    desfechos = {"b@nimbus.dev": _d("email", "b@nimbus.dev", "nao_encontrado")}

    revogados, falhas = revogados_do_ramo("email", ["b@nimbus.dev"], desfechos)

    assert revogados == [_a("email", "b@nimbus.dev")]
    assert falhas == []


def test_revogados_do_ramo_remocao_falha_vai_para_falhas_e_nao_para_revogados():
    desfechos = {
        "geral": _d("chat", "geral"),
        "avisos": _d("chat", "avisos", "falhou", "limite de tentativas"),
        "risco": _d("chat", "risco"),
    }

    revogados, falhas = revogados_do_ramo("chat", ["geral", "avisos"], desfechos)

    assert revogados == [_a("chat", "geral")]
    assert falhas == [{"sistema": "chat", "recurso": "avisos", "motivo": "limite de tentativas"}]


def test_revogados_do_ramo_segue_a_ordem_da_consulta():
    desfechos = {t: _d("github", t) for t in UNIAO_TIMES}

    revogados, _ = revogados_do_ramo("github", ["risco", "pagamentos"], desfechos)

    assert revogados == [_a("github", "risco"), _a("github", "pagamentos")]


def test_revogados_do_ramo_falha_em_item_que_a_pessoa_nao_tinha_ainda_e_falha():
    desfechos = {"pagamentos": _d("github", "pagamentos"), "risco": _d("github", "risco", "falhou")}

    revogados, falhas = revogados_do_ramo("github", ["pagamentos"], desfechos)

    assert revogados == [_a("github", "pagamentos")]
    assert falhas == [{"sistema": "github", "recurso": "risco", "motivo": "falhou"}]


def test_revogados_do_ramo_item_encontrado_sem_desfecho_e_falha():
    revogados, falhas = revogados_do_ramo("chat", ["geral"], {})

    assert revogados == []
    assert falhas == [{"sistema": "chat", "recurso": "geral", "motivo": "sem desfecho"}]


def _atr(id_, papel):
    return {"id": id_, "email": "m@nimbus.dev", "papel": papel}


def test_papeis_revogados_sem_repetir_quando_ha_duas_atribuicoes_do_mesmo_papel():
    atribuicoes = [_atr("n1", "leitura-basica"), _atr("n2", "deploy-homolog")]
    atribuicoes.append(_atr("n3", "leitura-basica"))
    desfechos = {a["id"]: _d("nuvem", a["id"]) for a in atribuicoes}

    revogados, falhas = papeis_revogados(atribuicoes, desfechos)

    assert revogados == [_a("nuvem", "leitura-basica"), _a("nuvem", "deploy-homolog")]
    assert falhas == []


def test_papeis_revogados_404_entre_listar_e_remover_e_revogado():
    atribuicoes = [_atr("n1", "deploy-producao")]

    revogados, falhas = papeis_revogados(atribuicoes, {"n1": _d("nuvem", "n1", "nao_encontrado")})

    assert revogados == [_a("nuvem", "deploy-producao")]
    assert falhas == []


def test_papeis_revogados_papel_com_uma_atribuicao_que_falhou_nao_e_revogado():
    atribuicoes = [_atr("n1", "leitura-basica"), _atr("n2", "leitura-basica")]
    desfechos = {
        "n1": _d("nuvem", "n1"),
        "n2": _d("nuvem", "n2", "falhou", "limite de tentativas"),
    }

    revogados, falhas = papeis_revogados(atribuicoes, desfechos)

    assert revogados == []
    assert falhas == [{"sistema": "nuvem", "recurso": "n2", "motivo": "limite de tentativas"}]


def _ramo(sistema, *revogados, falhas=()):
    return {"sistema": sistema, "revogados": list(revogados), "falhas": list(falhas)}


def _saidas(**trocas):
    saidas = {
        "revogar_nuvem": _ramo("nuvem", _a("nuvem", "leitura-basica")),
        "revogar_chat": _ramo("chat", _a("chat", "geral"), _a("chat", "avisos")),
        "revogar_github": _ramo("github", _a("github", "pagamentos")),
        "revogar_email": _ramo("email", _a("email", "m@nimbus.dev")),
    }
    saidas.update(trocas)
    return saidas


def test_ordem_dos_ramos_do_desligamento():
    assert ORDEM_RAMOS_DESLIGAMENTO == (
        "revogar_email",
        "revogar_github",
        "revogar_chat",
        "revogar_nuvem",
    )


def test_consolidar_revogacao_concluido_na_ordem_dos_sistemas_com_criados_vazio():
    resultado = consolidar_revogacao(_saidas())

    assert resultado == {
        "situacao": "concluido",
        "acessos": {
            "criados": [],
            "revogados": [
                _a("email", "m@nimbus.dev"),
                _a("github", "pagamentos"),
                _a("chat", "geral"),
                _a("chat", "avisos"),
                _a("nuvem", "leitura-basica"),
            ],
        },
    }


def test_consolidar_revogacao_falhou_com_revogados_parciais_e_motivo():
    falha = {"sistema": "email", "recurso": "m@nimbus.dev", "motivo": "limite de tentativas"}

    resultado = consolidar_revogacao(_saidas(revogar_email=_ramo("email", falhas=[falha])))

    assert resultado["situacao"] == "falhou"
    assert resultado["acessos"]["criados"] == []
    assert len(resultado["acessos"]["revogados"]) == 4
    assert resultado["motivo"] == "email/m@nimbus.dev: limite de tentativas"


def test_consolidar_revogacao_ramo_ausente_e_falha():
    resultado = consolidar_revogacao(_saidas(revogar_chat=None))

    assert resultado["situacao"] == "falhou"
    assert resultado["motivo"] == "revogar_chat: sem resultado"
    assert _a("chat", "geral") not in resultado["acessos"]["revogados"]
