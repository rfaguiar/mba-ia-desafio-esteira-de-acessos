"""Desligamento pelo grafo inteiro: Runner real, `LlmFalso`, `DiretorioFalso` e `NimbusFalso`."""

import json
from itertools import combinations

import pytest

from esteira.app import criar_runner
from esteira.auditoria import GravadorTrilha, PluginTrilha
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.executor import ServicoPedidos
from tests.conftest import LlmFalso, NimbusFalso, montar_workflow

MARCOS = "marcos.vieira@nimbus.dev"
PRISCILA = "priscila.alencar@nimbus.dev"
PEDIDO_MARCOS = {
    "tipo": "desligamento",
    "pessoa": "Marcos Vieira",
    "time": None,
    "cargo": None,
    "nivel": None,
}
UNIAO_TIMES = ["pagamentos", "risco", "plataforma", "infraestrutura", "dados"]
UNIAO_CANAIS = ["geral", "avisos", "pagamentos", "risco", "plataforma", "dados"]
REVOGADOS_MARCOS = [
    {"sistema": "email", "recurso": MARCOS},
    {"sistema": "github", "recurso": "pagamentos"},
    {"sistema": "chat", "recurso": "geral"},
    {"sistema": "chat", "recurso": "avisos"},
    {"sistema": "chat", "recurso": "pagamentos"},
    {"sistema": "nuvem", "recurso": "leitura-basica"},
    {"sistema": "nuvem", "recurso": "pagamentos-leitura"},
    {"sistema": "nuvem", "recurso": "deploy-homolog"},
    {"sistema": "nuvem", "recurso": "deploy-producao"},
]
VAZIO = {"email": False, "github": [], "chat": {}, "nuvem": {}}


def _semear(nimbus: NimbusFalso) -> NimbusFalso:
    """Estado do `/admin/reset`: Marcos e Priscila com os acessos da política."""
    nimbus.semear(
        MARCOS,
        ["pagamentos"],
        ["geral", "avisos", "pagamentos"],
        ["leitura-basica", "pagamentos-leitura", "deploy-homolog", "deploy-producao"],
    )
    nimbus.semear(
        PRISCILA,
        ["dados"],
        ["geral", "avisos", "dados"],
        ["leitura-basica", "dados-leitura", "deploy-homolog"],
    )
    return nimbus


@pytest.fixture
def nimbus() -> NimbusFalso:
    return _semear(NimbusFalso())


@pytest.fixture
def gravador(config_teste):
    preparar_banco(config_teste.caminho_banco)
    return GravadorTrilha(config_teste.caminho_banco)


@pytest.fixture
async def montar(config_teste, gravador):
    """`montar(pedido, nimbus, max_tentativas=30)` devolve o `ServicoPedidos` do grafo."""
    runners = []

    def montar_servico(pedido, nimbus: NimbusFalso, max_tentativas: int = 30):
        llm = LlmFalso([json.dumps(pedido, ensure_ascii=False)])
        workflow = montar_workflow(
            config_teste, llm=llm, nimbus=nimbus, max_tentativas=max_tentativas
        )
        runner = criar_runner(config_teste, workflow, plugins=[PluginTrilha(gravador)])
        runners.append(runner)
        return ServicoPedidos(runner, RepositorioPedidos(config_teste.caminho_banco), gravador)

    yield montar_servico
    for runner in runners:
        await runner.close()


async def _desligar_marcos(montar, nimbus, **kwargs):
    servico = montar(PEDIDO_MARCOS, nimbus, **kwargs)
    return await servico.executar_pedido("p1", "Desligamento do Marcos Vieira, último dia 30/04.")


def _etapas(gravador, etapa):
    return [i["detalhe"] for i in gravador.listar("p1") if i["etapa"] == etapa]


def _alvos(nimbus, sistema):
    """Último segmento do caminho de cada `DELETE` do sistema."""
    return [c["caminho"].rsplit("/", 1)[-1] for c in nimbus.escritas(sistema)]


def _sem_duplicado(nimbus):
    return all(c["efeito"] != "duplicado" for c in nimbus.registro)


async def test_desligamento_revoga_tudo_da_pessoa_e_conclui(montar, nimbus):
    registro = await _desligar_marcos(montar, nimbus)

    assert registro.situacao == "concluido"
    assert registro.pendencia is None
    assert registro.pedido == PEDIDO_MARCOS
    assert registro.acessos == {"criados": [], "revogados": REVOGADOS_MARCOS}
    assert nimbus.estado(MARCOS) == VAZIO


async def test_desligamento_nao_toca_outra_pessoa(montar, nimbus):
    antes = nimbus.estado(PRISCILA)
    ids_marcos = {a["id"] for a in nimbus.papeis if a["email"] == MARCOS}

    await _desligar_marcos(montar, nimbus)

    assert nimbus.estado(PRISCILA) == antes
    escritas = nimbus.escritas()
    assert escritas and all(c["metodo"] == "DELETE" for c in escritas)
    for chamada in escritas:
        if chamada["sistema"] == "nuvem":
            assert chamada["caminho"].rsplit("/", 1)[-1] in ids_marcos
        else:
            assert chamada["caminho"].endswith(f"/{MARCOS}")


async def test_desligamento_faz_delete_em_cada_time_e_canal_da_uniao(montar, nimbus):
    await _desligar_marcos(montar, nimbus)

    times = [c["caminho"].split("/")[3] for c in nimbus.escritas("github")]
    canais = [c["caminho"].split("/")[3] for c in nimbus.escritas("chat")]
    assert times == UNIAO_TIMES
    assert canais == UNIAO_CANAIS
    assert _alvos(nimbus, "email") == [MARCOS]


async def test_desligamento_remove_cada_atribuicao_de_nuvem_por_id(montar, nimbus):
    ids_marcos = [a["id"] for a in nimbus.papeis if a["email"] == MARCOS]

    await _desligar_marcos(montar, nimbus)

    assert _alvos(nimbus, "nuvem") == ids_marcos
    assert {c["efeito"] for c in nimbus.escritas("nuvem")} == {"removido"}


async def test_desligamento_insiste_com_sistema_indisponivel(montar, nimbus):
    nimbus.programar_falha("email", "indisponivel", 2)

    registro = await _desligar_marcos(montar, nimbus)

    assert registro.situacao == "concluido"
    assert [c["status"] for c in nimbus.escritas("email")] == [503, 503, 204]
    assert {"sistema": "email", "recurso": MARCOS} in registro.acessos["revogados"]
    assert nimbus.estado(MARCOS) == VAZIO


async def test_desligamento_reconcilia_depois_de_504(montar, nimbus):
    nimbus.programar_falha("nuvem", "grava_e_falha", 1)

    registro = await _desligar_marcos(montar, nimbus)

    assert registro.situacao == "concluido"
    assert registro.acessos["revogados"] == REVOGADOS_MARCOS
    assert 504 in {c["status"] for c in nimbus.escritas("nuvem")}
    assert len(nimbus.escritas("nuvem")) == 4
    assert nimbus.estado(MARCOS) == VAZIO
    assert _sem_duplicado(nimbus)


async def test_desligamento_que_esgota_tentativas_falha_com_revogados_parciais(
    montar, nimbus, gravador
):
    nimbus.programar_falha("email", "indisponivel", 1000)

    registro = await _desligar_marcos(montar, nimbus, max_tentativas=3)

    assert registro.situacao == "falhou"
    assert registro.acessos == {"criados": [], "revogados": REVOGADOS_MARCOS[1:]}
    assert len(nimbus.escritas("email")) == 3
    motivo = _etapas(gravador, "pedido_falhou")[0]["motivo"]
    assert f"email/{MARCOS}" in motivo
    assert "limite de tentativas" in motivo


async def test_desligamento_grava_trilha(montar, nimbus, gravador):
    await _desligar_marcos(montar, nimbus)

    assert _etapas(gravador, "acessos_calculados") == [
        {"email": MARCOS, "times_github": UNIAO_TIMES, "canais": UNIAO_CANAIS}
    ]
    encontrados = {e["sistema"]: e for e in _etapas(gravador, "acessos_encontrados")}
    assert set(encontrados) == {"email", "github", "chat", "nuvem"}
    assert all(e["email"] == MARCOS for e in encontrados.values())
    assert encontrados["email"]["encontrados"] == [MARCOS]
    assert encontrados["github"]["encontrados"] == ["pagamentos"]
    assert encontrados["chat"]["encontrados"] == ["geral", "avisos", "pagamentos"]
    assert [a["papel"] for a in encontrados["nuvem"]["encontrados"]] == [
        "leitura-basica",
        "pagamentos-leitura",
        "deploy-homolog",
        "deploy-producao",
    ]
    chamadas = _etapas(gravador, "chamada_sistema")
    assert {c["sistema"] for c in chamadas} == {"email", "github", "chat", "nuvem"}
    assert any(c["decisao"] == "consulta" for c in chamadas)
    concluidos = _etapas(gravador, "acesso_concluido")
    assert len(concluidos) == 1 + len(UNIAO_TIMES) + len(UNIAO_CANAIS) + 4
    assert all(c["papel"] for c in concluidos if c["sistema"] == "nuvem")
    assert _etapas(gravador, "pedido_concluido") == [{}]


async def test_desligamento_de_pessoa_inexistente_pergunta_sem_escrita(montar, nimbus):
    fulano = {**PEDIDO_MARCOS, "pessoa": "Fulano Inexistente da Silva"}
    servico = montar(fulano, nimbus)

    registro = await servico.executar_pedido("p1", "Desligamento do Fulano Inexistente da Silva.")

    assert registro.situacao == "aguardando_resposta"
    assert registro.pendencia["tipo"] == "dado_faltante"
    assert registro.pendencia["id"]
    assert registro.pendencia["mensagem"]
    assert nimbus.escritas() == []


async def test_desligamento_roda_os_sistemas_com_intervalos_sobrepostos(montar):
    nimbus = _semear(NimbusFalso(latencia=0.05))

    await _desligar_marcos(montar, nimbus)

    sobrepostos = {
        frozenset((a["sistema"], b["sistema"]))
        for a, b in combinations(nimbus.escritas(), 2)
        if a["sistema"] != b["sistema"] and a["inicio"] < b["fim"] and b["inicio"] < a["fim"]
    }
    assert len(sobrepostos) >= 3
