"""Regras puras do roteiro do avaliador: objeto do contrato, registro, estado e trilha."""

from scripts.avaliador.conferencias import (
    duplicados,
    escritas,
    problemas_da_trilha,
    problemas_do_objeto,
    sem_acessos,
    sobreposicoes_entre_sistemas,
    tem_sensiveis,
    um_por_recurso,
)


def _objeto(**mudancas):
    corpo = {
        "pedido_id": "p1",
        "situacao": "concluido",
        "pendencia": None,
        "pedido": {"tipo": "admissao", "pessoa": "Carla Mendes"},
        "acessos": {"criados": [{"sistema": "email", "recurso": "x"}], "revogados": []},
    }
    corpo.update(mudancas)
    return corpo


def _chamada(sistema, inicio, fim, operacao="criar", efeito="criado"):
    return {
        "sistema": sistema,
        "operacao": operacao,
        "alvo": "x",
        "status": 201,
        "efeito": efeito,
        "inicio": f"2026-12-16T10:00:{inicio:06.3f}+00:00",
        "fim": f"2026-12-16T10:00:{fim:06.3f}+00:00",
    }


def test_objeto_completo_sem_problemas():
    assert problemas_do_objeto(_objeto()) == []


def test_objeto_sem_campo_aponta_o_campo():
    corpo = _objeto()
    del corpo["acessos"]
    problemas = problemas_do_objeto(corpo)
    assert len(problemas) == 1
    assert "acessos" in problemas[0]


def test_objeto_com_campo_extra_aponta_o_campo():
    problemas = problemas_do_objeto(_objeto(extra=1))
    assert any("extra" in p for p in problemas)


def test_objeto_situacao_fora_do_enum():
    problemas = problemas_do_objeto(_objeto(situacao="ok"))
    assert any("situacao" in p for p in problemas)


def test_pendencia_aprovacao_exige_id_tipo_mensagem():
    pendencia = {"id": "x", "tipo": "aprovacao", "gestor": "Sofia Arantes"}
    problemas = problemas_do_objeto(_objeto(situacao="aguardando_resposta", pendencia=pendencia))
    assert any("mensagem" in p for p in problemas)


def test_pendencia_tipo_fora_do_enum():
    pendencia = {"id": "x", "tipo": "outro", "mensagem": "?"}
    problemas = problemas_do_objeto(_objeto(pendencia=pendencia))
    assert any("tipo" in p for p in problemas)


def test_acesso_sem_sistema_ou_recurso():
    acessos = {"criados": [{"sistema": "email"}], "revogados": []}
    problemas = problemas_do_objeto(_objeto(acessos=acessos))
    assert any("recurso" in p for p in problemas)


def test_escritas_ignora_leituras():
    registro = [_chamada("email", 0, 1), _chamada("nuvem", 0, 1, operacao="listar_atribuicoes")]
    assert escritas(registro) == [registro[0]]


def test_sobreposicao_entre_sistemas_diferentes():
    registro = [_chamada("email", 0, 1), _chamada("chat", 0.5, 1.5)]
    assert len(sobreposicoes_entre_sistemas(registro)) == 1


def test_sem_sobreposicao_quando_em_fila():
    registro = [_chamada("email", 0, 1), _chamada("chat", 1.2, 2), _chamada("nuvem", 2.1, 3)]
    assert sobreposicoes_entre_sistemas(registro) == []


def test_mesmo_sistema_nao_conta_como_sobreposicao():
    registro = [_chamada("chat", 0, 1), _chamada("chat", 0.5, 1.5)]
    assert sobreposicoes_entre_sistemas(registro) == []


def test_leituras_sao_ignoradas():
    registro = [_chamada("email", 0, 1), _chamada("nuvem", 0.2, 0.8, operacao="listar_atribuicoes")]
    assert sobreposicoes_entre_sistemas(registro) == []


def test_duplicados_encontra_efeito_duplicado():
    registro = [_chamada("chat", 0, 1), _chamada("chat", 1, 2, efeito="duplicado")]
    assert duplicados(registro) == [registro[1]]


def test_um_por_recurso_rejeita_dois_registros():
    estado = {
        "email": True,
        "times_github": ["pagamentos"],
        "canais": [{"canal": "geral", "registros": 2}],
        "papeis_nuvem": [{"papel": "leitura-basica", "atribuicoes": 1}],
    }
    assert um_por_recurso(estado) is False


def test_um_por_recurso_aceita_um_de_cada():
    estado = {
        "email": True,
        "times_github": [],
        "canais": [{"canal": "geral", "registros": 1}],
        "papeis_nuvem": [{"papel": "leitura-basica", "atribuicoes": 1}],
    }
    assert um_por_recurso(estado) is True


def test_sem_acessos_estado_vazio():
    vazio = {"email": False, "times_github": [], "canais": [], "papeis_nuvem": []}
    assert sem_acessos(vazio) is True
    assert sem_acessos({**vazio, "email": True}) is False


def test_estado_sem_sensiveis():
    estado = {
        "email": True,
        "times_github": ["plataforma"],
        "canais": [],
        "papeis_nuvem": [{"papel": "deploy-homolog", "atribuicoes": 1}],
    }
    assert tem_sensiveis(estado) is False
    com_infra = {**estado, "times_github": ["infraestrutura"]}
    assert tem_sensiveis(com_infra) is True


def _item(horario, etapa="chamada_sistema"):
    return {"horario": f"2026-12-16T10:00:0{horario}+00:00", "etapa": etapa, "detalhe": {}}


def test_trilha_em_ordem_sem_problemas():
    itens = [_item(1, "pedido_extraido"), _item(2, "decisao_gestor"), _item(3)]
    assert problemas_da_trilha(itens, ["pedido_extraido", "decisao_gestor"]) == []


def test_trilha_fora_de_ordem():
    itens = [_item(3, "pedido_extraido"), _item(1)]
    problemas = problemas_da_trilha(itens, [])
    assert any("ordem" in p for p in problemas)


def test_trilha_sem_etapa_exigida():
    itens = [_item(1, "pedido_extraido"), _item(2)]
    problemas = problemas_da_trilha(itens, ["pedido_extraido", "decisao_gestor"])
    assert any("decisao_gestor" in p for p in problemas)


def test_trilha_item_sem_campo():
    problemas = problemas_da_trilha([{"horario": "x", "etapa": "y"}], [])
    assert any("detalhe" in p for p in problemas)


def test_trilha_vazia_ou_nao_lista():
    assert problemas_da_trilha([], [])
    assert problemas_da_trilha({"itens": []}, [])
