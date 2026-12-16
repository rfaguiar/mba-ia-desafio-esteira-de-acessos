"""Funções puras da consolidação do provisionamento (F06)."""

from esteira.workflow.consolidacao import (
    consolidar_resultados,
    criados_parciais,
    do_sistema,
    id_pendencia_aprovacao,
    montar_aprovacao,
)

GESTOR = {"nome": "Sofia Arantes", "email": "sofia.arantes@nimbus.dev"}
SENSIVEIS = [
    {"sistema": "github", "recurso": "infraestrutura"},
    {"sistema": "nuvem", "recurso": "deploy-producao"},
]
ORDEM = ["ramo_email", "ramo_github", "ramo_chat", "ramo_nuvem", "ramo_sensiveis"]


def _a(sistema, recurso):
    return {"sistema": sistema, "recurso": recurso}


def _ramo(sistema, *garantidos, falhas=(), **extra):
    return {"sistema": sistema, "garantidos": list(garantidos), "falhas": list(falhas), **extra}


def _saidas(sensiveis=None, **trocas):
    saidas = {
        "ramo_email": _ramo("email", _a("email", "b@nimbus.dev")),
        "ramo_github": _ramo("github", _a("github", "plataforma")),
        "ramo_chat": _ramo("chat", _a("chat", "geral"), _a("chat", "plataforma")),
        "ramo_nuvem": _ramo("nuvem", _a("nuvem", "leitura-basica")),
        "ramo_sensiveis": sensiveis or _ramo("sensiveis", aprovado=None),
    }
    saidas.update(trocas)
    return saidas


def test_id_pendencia_aprovacao_e_deterministico():
    assert id_pendencia_aprovacao("p1") == "p1-aprovacao"
    assert id_pendencia_aprovacao("p1") == id_pendencia_aprovacao("p1")


def test_montar_aprovacao_traz_gestor_time_e_sensiveis():
    _, payload = montar_aprovacao("Beatriz Nunes", "plataforma", GESTOR, SENSIVEIS)

    assert payload == {
        "tipo": "aprovacao",
        "gestor": {**GESTOR, "time": "plataforma"},
        "acessos": SENSIVEIS,
    }
    assert "pedido" not in payload


def test_mensagem_de_aprovacao_lista_sistema_e_recurso():
    mensagem, _ = montar_aprovacao("Beatriz Nunes", "plataforma", GESTOR, SENSIVEIS)

    assert mensagem == (
        "Aprovar os acessos sensíveis de Beatriz Nunes no time plataforma: "
        "github/infraestrutura, nuvem/deploy-producao?"
    )


def test_do_sistema_filtra_e_mantem_ordem():
    acessos = [_a("chat", "geral"), _a("nuvem", "x"), _a("chat", "avisos"), _a("chat", "risco")]

    assert do_sistema(acessos, "chat") == [
        _a("chat", "geral"),
        _a("chat", "avisos"),
        _a("chat", "risco"),
    ]
    assert do_sistema(acessos, "github") == []


def test_consolidar_sem_falhas_conclui_com_criados_na_ordem_do_calculo():
    aprovados = _ramo(
        "sensiveis", _a("github", "infraestrutura"), _a("nuvem", "deploy-producao"), aprovado=True
    )

    resultado = consolidar_resultados(ORDEM, _saidas(sensiveis=aprovados))

    assert resultado == {
        "situacao": "concluido",
        "acessos": {
            "criados": [
                _a("email", "b@nimbus.dev"),
                _a("github", "plataforma"),
                _a("chat", "geral"),
                _a("chat", "plataforma"),
                _a("nuvem", "leitura-basica"),
                _a("github", "infraestrutura"),
                _a("nuvem", "deploy-producao"),
            ],
            "revogados": [],
        },
    }


def test_consolidar_recusa_nao_inclui_sensiveis():
    resultado = consolidar_resultados(ORDEM, _saidas(sensiveis=_ramo("sensiveis", aprovado=False)))

    assert resultado["situacao"] == "concluido"
    assert len(resultado["acessos"]["criados"]) == 5
    assert _a("github", "infraestrutura") not in resultado["acessos"]["criados"]


def test_consolidar_com_falha_marca_falhou_com_garantidos_e_motivo():
    falha = {"sistema": "chat", "recurso": "plataforma", "motivo": "limite esgotado"}
    saidas = _saidas(ramo_chat=_ramo("chat", _a("chat", "geral"), falhas=[falha]))

    resultado = consolidar_resultados(ORDEM, saidas)

    assert resultado["situacao"] == "falhou"
    assert _a("chat", "geral") in resultado["acessos"]["criados"]
    assert _a("chat", "plataforma") not in resultado["acessos"]["criados"]
    assert "chat/plataforma" in resultado["motivo"]
    assert "limite esgotado" in resultado["motivo"]


def test_consolidar_sem_saida_de_um_ramo_falha():
    saidas = _saidas()
    del saidas["ramo_nuvem"]

    resultado = consolidar_resultados(ORDEM, saidas)

    assert resultado["situacao"] == "falhou"
    assert "ramo_nuvem" in resultado["motivo"]


def test_criados_parciais_ignora_ramo_de_sensiveis():
    aprovados = _ramo("sensiveis", _a("github", "infraestrutura"), aprovado=True)
    saidas = list(_saidas(sensiveis=aprovados).values())

    criados = criados_parciais(reversed(saidas))

    assert criados == [
        _a("email", "b@nimbus.dev"),
        _a("github", "plataforma"),
        _a("chat", "geral"),
        _a("chat", "plataforma"),
        _a("nuvem", "leitura-basica"),
    ]
