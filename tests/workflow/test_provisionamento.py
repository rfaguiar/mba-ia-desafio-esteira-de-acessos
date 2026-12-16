"""Provisionamento da admissão com Runner real, `LlmFalso`, `DiretorioFalso` e `NimbusFalso`."""

import json
from itertools import combinations

import pytest

from esteira.app import criar_runner
from esteira.auditoria import GravadorTrilha, PluginTrilha
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.executor import ServicoPedidos
from tests.conftest import LlmFalso, NimbusFalso, montar_workflow


def _pedido(pessoa, time, cargo, nivel, tipo="admissao"):
    return {"tipo": tipo, "pessoa": pessoa, "time": time, "cargo": cargo, "nivel": nivel}


CARLA = _pedido("Carla Mendes", "risco", "engenheiro-de-software", "pleno")
BEATRIZ = _pedido("Beatriz Nunes", "plataforma", "engenheiro-de-software", "senior")
RENATA = _pedido("Renata Duarte", "pagamentos", "analista-de-produto", "junior")
EMAIL_BEATRIZ = "beatriz.nunes@nimbus.dev"
SENSIVEIS = [
    {"sistema": "github", "recurso": "infraestrutura"},
    {"sistema": "nuvem", "recurso": "deploy-producao"},
]
CRIADOS_CARLA = [
    {"sistema": "email", "recurso": "carla.mendes@nimbus.dev"},
    {"sistema": "github", "recurso": "risco"},
    {"sistema": "chat", "recurso": "geral"},
    {"sistema": "chat", "recurso": "avisos"},
    {"sistema": "chat", "recurso": "risco"},
    {"sistema": "nuvem", "recurso": "leitura-basica"},
    {"sistema": "nuvem", "recurso": "risco-leitura"},
    {"sistema": "nuvem", "recurso": "deploy-homolog"},
]


@pytest.fixture
def gravador(config_teste):
    preparar_banco(config_teste.caminho_banco)
    return GravadorTrilha(config_teste.caminho_banco)


@pytest.fixture
async def montar(config_teste, gravador):
    """`montar(pedido, nimbus)` devolve o `ServicoPedidos` com o grafo completo."""
    runners = []

    def montar_servico(pedido, nimbus: NimbusFalso):
        llm = LlmFalso([json.dumps(pedido, ensure_ascii=False)])
        workflow = montar_workflow(config_teste, llm=llm, nimbus=nimbus)
        runner = criar_runner(config_teste, workflow, plugins=[PluginTrilha(gravador)])
        runners.append(runner)
        return ServicoPedidos(runner, RepositorioPedidos(config_teste.caminho_banco), gravador)

    yield montar_servico
    for runner in runners:
        await runner.close()


def _etapas(gravador, etapa, pedido_id="p1"):
    return [i["detalhe"] for i in gravador.listar(pedido_id) if i["etapa"] == etapa]


def _sem_duplicado(nimbus):
    return all(c["efeito"] != "duplicado" for c in nimbus.registro)


async def test_carla_conclui_com_8_criados_sem_pendencia(montar, nimbus):
    registro = await montar(CARLA, nimbus).executar_pedido("p1", "Admissão da Carla")

    assert registro.situacao == "concluido"
    assert registro.pendencia is None
    assert registro.pedido == CARLA
    assert registro.acessos == {"criados": CRIADOS_CARLA, "revogados": []}
    assert nimbus.estado("carla.mendes@nimbus.dev") == {
        "email": True,
        "github": ["risco"],
        "chat": {"geral": 1, "avisos": 1, "risco": 1},
        "nuvem": {"leitura-basica": 1, "risco-leitura": 1, "deploy-homolog": 1},
    }
    assert _sem_duplicado(nimbus)


async def test_quatro_sistemas_rodam_com_intervalos_sobrepostos(montar):
    nimbus = NimbusFalso(latencia=0.2)

    await montar(CARLA, nimbus).executar_pedido("p1", "Admissão da Carla")

    sobrepostos = {
        frozenset((a["sistema"], b["sistema"]))
        for a, b in combinations(nimbus.escritas(), 2)
        if a["sistema"] != b["sistema"] and a["inicio"] < b["fim"] and b["inicio"] < a["fim"]
    }
    assert len(sobrepostos) >= 3


async def test_beatriz_pausa_com_aprovacao_e_nao_sensiveis_ja_criados(montar, nimbus):
    registro = await montar(BEATRIZ, nimbus).executar_pedido("p1", "Admissão da Beatriz")

    assert registro.situacao == "aguardando_resposta"
    assert registro.pedido == BEATRIZ
    pendencia = registro.pendencia
    assert pendencia["id"] == "p1-aprovacao"
    assert pendencia["tipo"] == "aprovacao"
    assert pendencia["gestor"] == {
        "nome": "Bruno Reis",
        "email": "bruno.reis@nimbus.dev",
        "time": "plataforma",
    }
    assert pendencia["acessos"] == SENSIVEIS
    assert "github/infraestrutura, nuvem/deploy-producao" in pendencia["mensagem"]
    assert nimbus.estado(EMAIL_BEATRIZ) == {
        "email": True,
        "github": ["plataforma"],
        "chat": {"geral": 1, "avisos": 1, "plataforma": 1},
        "nuvem": {"leitura-basica": 1, "infra-leitura": 1, "deploy-homolog": 1},
    }


async def test_nenhuma_escrita_sensivel_antes_da_decisao(montar, nimbus):
    await montar(BEATRIZ, nimbus).executar_pedido("p1", "Admissão da Beatriz")

    caminhos = [c["caminho"] for c in nimbus.escritas()]
    assert not any("infraestrutura" in caminho for caminho in caminhos)
    assert "deploy-producao" not in nimbus.estado(EMAIL_BEATRIZ)["nuvem"]
    assert len(nimbus.escritas("nuvem")) == 3


async def test_recusa_conclui_sem_sensiveis_e_sem_erro(montar, nimbus, gravador):
    servico = montar(BEATRIZ, nimbus)
    await servico.executar_pedido("p1", "Admissão da Beatriz")
    escritas = len(nimbus.escritas())

    registro = await servico.responder("p1", "p1-aprovacao", {"aprovado": False})

    assert registro.situacao == "concluido"
    assert registro.pendencia is None
    assert len(registro.acessos["criados"]) == 8
    assert not any(a in registro.acessos["criados"] for a in SENSIVEIS)
    assert len(nimbus.escritas()) == escritas
    assert _etapas(gravador, "decisao_gestor") == [
        {"pendencia_id": "p1-aprovacao", "aprovado": False}
    ]


async def test_aprovacao_cria_os_dois_sensiveis_uma_vez(montar, nimbus):
    servico = montar(BEATRIZ, nimbus)
    await servico.executar_pedido("p1", "Admissão da Beatriz")

    registro = await servico.responder("p1", "p1-aprovacao", {"aprovado": True})

    assert registro.situacao == "concluido"
    assert len(registro.acessos["criados"]) == 10
    assert registro.acessos["criados"][-2:] == SENSIVEIS
    estado = nimbus.estado(EMAIL_BEATRIZ)
    assert "infraestrutura" in estado["github"]
    assert estado["nuvem"]["deploy-producao"] == 1
    assert _sem_duplicado(nimbus)


async def test_retomada_apos_reinicio_cria_sensiveis_e_nao_repete_nao_sensiveis(montar, nimbus):
    primeiro = montar(BEATRIZ, nimbus)
    await primeiro.executar_pedido("p1", "Admissão da Beatriz")
    await primeiro.runner.close()
    antes = len(nimbus.escritas())

    segundo = montar(BEATRIZ, nimbus)
    registro = await segundo.responder("p1", "p1-aprovacao", {"aprovado": True})

    assert registro.situacao == "concluido"
    assert len(registro.acessos["criados"]) == 10
    novas = nimbus.escritas()[antes:]
    assert sorted(c["sistema"] for c in novas) == ["github", "nuvem"]
    assert _sem_duplicado(nimbus)


async def test_chat_indisponivel_e_nuvem_grava_e_falha_concluem_sem_duplicado(montar, nimbus):
    nimbus.programar_falha("chat", "indisponivel", 3)
    nimbus.programar_falha("nuvem", "grava_e_falha", 1)

    registro = await montar(RENATA, nimbus).executar_pedido("p1", "Admissão da Renata")

    assert registro.situacao == "concluido"
    assert len(registro.acessos["criados"]) == 7
    estado = nimbus.estado("renata.duarte@nimbus.dev")
    assert estado["chat"] == {"geral": 1, "avisos": 1, "pagamentos": 1}
    assert estado["nuvem"] == {"leitura-basica": 1, "pagamentos-leitura": 1}
    assert {c["status"] for c in nimbus.escritas("chat")} >= {503}
    assert {c["status"] for c in nimbus.escritas("nuvem")} >= {504}
    assert _sem_duplicado(nimbus)


async def test_sistema_esgotado_termina_em_falhou_com_garantidos(montar, nimbus, gravador):
    nimbus.programar_falha("chat", "indisponivel", 1000)

    registro = await montar(CARLA, nimbus).executar_pedido("p1", "Admissão da Carla")

    assert registro.situacao == "falhou"
    criados = registro.acessos["criados"]
    assert len(criados) == 5
    assert all(a["sistema"] != "chat" for a in criados)
    motivo = _etapas(gravador, "pedido_falhou")[0]["motivo"]
    assert "chat/geral" in motivo
    assert "limite de tentativas" in motivo


async def test_trilha_tem_calculo_aprovacao_decisao_e_chamadas(montar, nimbus, gravador):
    servico = montar(BEATRIZ, nimbus)
    await servico.executar_pedido("p1", "Admissão da Beatriz")
    await servico.responder("p1", "p1-aprovacao", {"aprovado": True})

    calculo = _etapas(gravador, "acessos_calculados")
    assert calculo[0]["email"] == EMAIL_BEATRIZ
    assert calculo[0]["sensiveis"] == SENSIVEIS
    assert len(calculo[0]["nao_sensiveis"]) == 8
    solicitada = _etapas(gravador, "aprovacao_solicitada")
    assert solicitada == [
        {
            "pendencia_id": "p1-aprovacao",
            "gestor": {
                "nome": "Bruno Reis",
                "email": "bruno.reis@nimbus.dev",
                "time": "plataforma",
            },
            "acessos": SENSIVEIS,
        }
    ]
    assert _etapas(gravador, "decisao_gestor") == [
        {"pendencia_id": "p1-aprovacao", "aprovado": True}
    ]
    chamadas = _etapas(gravador, "chamada_sistema")
    assert {c["sistema"] for c in chamadas} == {"email", "github", "chat", "nuvem"}
    assert all({"sistema", "recurso", "status", "decisao"} <= set(c) for c in chamadas)
    concluidos = _etapas(gravador, "acesso_concluido")
    assert len(concluidos) == 10
    assert all(c["resultado"] for c in concluidos)


async def test_desligamento_segue_para_a_revogacao(montar, nimbus, gravador):
    marcos = _pedido("Marcos Vieira", None, None, None, tipo="desligamento")
    nimbus.semear("marcos.vieira@nimbus.dev", ["pagamentos"], ["geral"], ["leitura-basica"])

    registro = await montar(marcos, nimbus).executar_pedido("p1", "Desligar o Marcos Vieira")

    assert registro.situacao == "concluido"
    assert registro.acessos["criados"] == []
    assert len(registro.acessos["revogados"]) == 4
    assert all(c["metodo"] == "DELETE" for c in nimbus.escritas())
