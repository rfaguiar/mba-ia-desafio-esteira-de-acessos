"""Nós do entendimento com Runner real, `LlmFalso` e `DiretorioFalso` (sem rede)."""

import json

import pytest
from google.adk import Workflow
from google.genai import errors, types

from esteira.agente import criar_extrator
from esteira.agente.retentativa import PoliticaModelo
from esteira.app import criar_runner
from esteira.auditoria import GravadorTrilha, PluginTrilha
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.entendimento import (
    MOTIVO_DIRETORIO,
    MOTIVO_SAIDA_INESPERADA,
    DependenciasEntendimento,
    criar_nos,
)
from esteira.workflow.executor import PendenciaInexistente, RespostaInvalida, ServicoPedidos
from tests.conftest import DiretorioFalso, LlmFalso, montar_workflow

CARLA = {
    "tipo": "admissao",
    "pessoa": "Carla Mendes",
    "time": "risco",
    "cargo": "engenheiro-de-software",
    "nivel": "pleno",
}
TEXTO_CARLA = (
    "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."
)


def _json(valor) -> str:
    return json.dumps(valor, ensure_ascii=False)


@pytest.fixture
def gravador(config_teste):
    preparar_banco(config_teste.caminho_banco)
    return GravadorTrilha(config_teste.caminho_banco)


@pytest.fixture
async def rodar_no(config_teste, gravador, diretorio_falso):
    """Roda um workflow `START → extrair` e devolve as saídas dos eventos."""
    runners = []

    async def rodar(llm, texto="PROMPT", politica=None):
        dependencias = DependenciasEntendimento(
            gravador, diretorio_falso, criar_extrator(llm), politica or PoliticaModelo()
        )
        nos = criar_nos(dependencias)
        workflow = Workflow(name="esteira", edges=[("START", nos.extrair)])
        runner = criar_runner(config_teste, workflow)
        runners.append(runner)
        RepositorioPedidos(config_teste.caminho_banco).criar("p1", texto)
        await runner.session_service.create_session(
            app_name="esteira", user_id="rh", session_id="p1"
        )
        mensagem = types.Content(role="user", parts=[types.Part(text=texto)])
        saidas = []
        async for evento in runner.run_async(user_id="rh", session_id="p1", new_message=mensagem):
            if evento.output is not None and evento.node_info.path.endswith("extrair@1"):
                saidas.append(evento.output)
        return saidas

    yield rodar
    for runner in runners:
        await runner.close()


def _etapas(gravador, etapa):
    return [item["detalhe"] for item in gravador.listar("p1") if item["etapa"] == etapa]


# --- extrair: repetição e gravação do pedido extraído ---


async def test_extrair_grava_pedido_extraido(rodar_no, llm_falso, gravador):
    llm = llm_falso(_json(CARLA))

    saidas = await rodar_no(llm, TEXTO_CARLA)

    assert saidas == [CARLA]
    assert llm.chamadas == 1
    assert llm.prompts == [TEXTO_CARLA]
    assert _etapas(gravador, "pedido_extraido") == [{"rodada": 1, **CARLA}]


async def test_extrair_completa_campos_ausentes_com_null(rodar_no, llm_falso):
    saidas = await rodar_no(llm_falso(_json({"tipo": "desligamento", "pessoa": "Marcos Vieira"})))

    assert saidas == [{**dict.fromkeys(CARLA), "tipo": "desligamento", "pessoa": "Marcos Vieira"}]


async def test_modelo_vazio_repete_ate_tres(rodar_no, llm_falso, gravador):
    llm = llm_falso("", "   ", _json(CARLA))

    saidas = await rodar_no(llm)

    assert saidas == [CARLA]
    assert llm.chamadas == 3
    assert len(_etapas(gravador, "pedido_extraido")) == 1


async def test_erro_da_api_conta_como_tentativa(rodar_no, llm_falso):
    llm = llm_falso(RuntimeError("429 RESOURCE_EXHAUSTED"), _json(CARLA))

    saidas = await rodar_no(llm)

    assert saidas == [CARLA]
    assert llm.chamadas == 2


async def test_modelo_invalido_tres_vezes_falha(rodar_no, llm_falso, gravador, diretorio_falso):
    llm = llm_falso("não é json", "{", '{"tipo": 1')

    saidas = await rodar_no(llm)

    assert len(saidas) == 1
    assert saidas[0]["situacao"] == "falhou"
    assert "após 3 tentativas" in saidas[0]["motivo"]
    assert llm.chamadas == 3
    assert _etapas(gravador, "pedido_extraido") == []
    assert diretorio_falso.chamadas == []


# --- extrair: espera antes de repetir quando o Gemini falha de passagem ---


def _sobrecarga() -> errors.ServerError:
    corpo = {"error": {"code": 503, "status": "UNAVAILABLE", "message": "high demand"}}
    return errors.ServerError(503, corpo)


def _cota(atraso: str) -> errors.ClientError:
    info = {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": atraso}
    corpo = {"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "details": [info]}}
    return errors.ClientError(429, corpo)


class Relogio:
    """`dormir` falso: anota as esperas sem dormir de verdade."""

    def __init__(self):
        self.esperas: list[float] = []

    async def __call__(self, segundos: float) -> None:
        self.esperas.append(segundos)


def _politica(relogio, **kwargs) -> PoliticaModelo:
    return PoliticaModelo(dormir=relogio, sortear=lambda: 1.0, **kwargs)


async def test_sobrecarga_espera_e_nao_gasta_tentativa(rodar_no, llm_falso):
    relogio = Relogio()
    llm = llm_falso(_sobrecarga(), _sobrecarga(), _sobrecarga(), "", _json(CARLA))

    saidas = await rodar_no(llm, politica=_politica(relogio, base_s=2.0))

    assert saidas == [CARLA]
    assert llm.chamadas == 5
    assert relogio.esperas == [2.0, 4.0, 8.0]


async def test_sobrecarga_persistente_falha_dentro_do_limite(rodar_no, llm_falso, gravador):
    relogio = Relogio()
    llm = llm_falso(*[_sobrecarga() for _ in range(5)])

    saidas = await rodar_no(llm, politica=_politica(relogio, max_esperas=2))

    assert saidas[0]["situacao"] == "falhou"
    assert "503" in saidas[0]["motivo"]
    assert llm.chamadas == 5
    assert len(relogio.esperas) == 2
    assert _etapas(gravador, "pedido_extraido") == []


async def test_tempo_total_de_espera_e_limitado(rodar_no, llm_falso):
    relogio = Relogio()
    llm = llm_falso(*[_sobrecarga() for _ in range(6)])

    saidas = await rodar_no(
        llm, politica=_politica(relogio, base_s=8.0, teto_s=8.0, espera_total_s=20.0)
    )

    assert saidas[0]["situacao"] == "falhou"
    assert relogio.esperas == [8.0, 8.0, 4.0]
    assert sum(relogio.esperas) == 20.0


async def test_cota_curta_espera_a_dica_do_gemini(rodar_no, llm_falso):
    relogio = Relogio()
    llm = llm_falso(_cota("12s"), _json(CARLA))

    saidas = await rodar_no(llm, politica=_politica(relogio))

    assert saidas == [CARLA]
    assert relogio.esperas == [12.0]


async def test_cota_diaria_nao_espera(rodar_no, llm_falso):
    relogio = Relogio()
    llm = llm_falso(_cota("54360s"), _cota("54360s"), _cota("54360s"))

    saidas = await rodar_no(llm, politica=_politica(relogio))

    assert saidas[0]["situacao"] == "falhou"
    assert "após 3 tentativas" in saidas[0]["motivo"]
    assert llm.chamadas == 3
    assert relogio.esperas == []


# --- grafo completo pelo ServicoPedidos ---

RODRIGO_SEM_TIME = {
    "tipo": "admissao",
    "pessoa": "Rodrigo Salles",
    "time": None,
    "cargo": "analista-de-produto",
    "nivel": "pleno",
}
TEXTO_RODRIGO = "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."


@pytest.fixture
async def montar(config_teste, gravador):
    """`montar(llm, diretorio=None)` devolve o `ServicoPedidos` com o grafo completo."""
    runners = []

    def montar_servico(llm: LlmFalso, diretorio: DiretorioFalso | None = None):
        workflow = montar_workflow(config_teste, llm=llm, diretorio=diretorio)
        runner = criar_runner(config_teste, workflow, plugins=[PluginTrilha(gravador)])
        runners.append(runner)
        return ServicoPedidos(runner, RepositorioPedidos(config_teste.caminho_banco), gravador)

    yield montar_servico
    for runner in runners:
        await runner.close()


def _trilha(gravador, pedido_id="p1"):
    return gravador.listar(pedido_id)


async def test_pedido_completo_termina_com_pedido_preenchido(montar, llm_falso, gravador):
    servico = montar(llm_falso(_json(CARLA)))

    registro = await servico.executar_pedido("p1", TEXTO_CARLA)

    assert registro.situacao == "concluido"
    assert registro.pendencia is None
    assert registro.pedido == CARLA
    assert len(registro.acessos["criados"]) == 8
    trilha = _trilha(gravador)
    etapas = [item["etapa"] for item in trilha]
    assert "pedido_extraido" in etapas
    assert "pergunta_rh" not in etapas
    assert trilha[-1]["etapa"] == "pedido_concluido"
    consultas = [item["detalhe"] for item in trilha if item["etapa"] == "consulta_diretorio"]
    assert {c["ferramenta"] for c in consultas} >= {"listar_times", "consultar_time"}
    assert all(set(c) == {"ferramenta", "argumentos", "resultado"} for c in consultas)


async def test_consultas_na_trilha_iguais_as_chamadas_ao_diretorio(montar, llm_falso, gravador):
    diretorio = DiretorioFalso()
    servico = montar(llm_falso(_json(CARLA)), diretorio)

    await servico.executar_pedido("p1", TEXTO_CARLA)

    consultas = [i for i in _trilha(gravador) if i["etapa"] == "consulta_diretorio"]
    assert len(consultas) == len(diretorio.chamadas)


async def test_sem_time_pausa_com_pedido_parcial(montar, llm_falso, gravador):
    servico = montar(llm_falso(_json(RODRIGO_SEM_TIME)))

    registro = await servico.executar_pedido("p1", TEXTO_RODRIGO)

    assert registro.situacao == "aguardando_resposta"
    assert registro.pendencia["id"] == "p1-dado-1"
    assert registro.pendencia["tipo"] == "dado_faltante"
    assert registro.pendencia["campos"] == ["time"]
    assert "Rodrigo Salles" in registro.pendencia["mensagem"]
    assert registro.pedido == RODRIGO_SEM_TIME
    perguntas = [i["detalhe"] for i in _trilha(gravador) if i["etapa"] == "pergunta_rh"]
    assert perguntas == [
        {
            "pendencia_id": "p1-dado-1",
            "mensagem": registro.pendencia["mensagem"],
            "campos": ["time"],
        }
    ]


async def test_desligamento_de_colaborador_existente(montar, llm_falso):
    extraido = {**dict.fromkeys(CARLA), "tipo": "desligamento", "pessoa": "Marcos Vieira"}
    servico = montar(llm_falso(_json(extraido)))

    registro = await servico.executar_pedido("p1", "Desligamento do Marcos Vieira")

    assert registro.situacao == "concluido"
    assert registro.pendencia is None
    assert registro.pedido == extraido
    assert registro.acessos == {"criados": [], "revogados": []}


async def test_desligamento_de_pessoa_fora_do_diretorio_pergunta(montar, llm_falso):
    extraido = {**dict.fromkeys(CARLA), "tipo": "desligamento", "pessoa": "Fulano da Silva"}
    servico = montar(llm_falso(_json(extraido)))

    registro = await servico.executar_pedido("p1", "Desligamento do Fulano da Silva")

    assert registro.situacao == "aguardando_resposta"
    assert registro.pendencia["campos"] == ["pessoa"]
    assert registro.pendencia["mensagem"]


async def test_diretorio_indisponivel_falha_sem_chamar_modelo(montar, llm_falso, gravador):
    llm = llm_falso(_json(CARLA))
    servico = montar(llm, DiretorioFalso(falhar=True))

    registro = await servico.executar_pedido("p1", TEXTO_CARLA)

    assert registro.situacao == "falhou"
    assert registro.pendencia is None
    assert llm.chamadas == 0
    trilha = _trilha(gravador)
    assert trilha[-1]["etapa"] == "pedido_falhou"
    assert MOTIVO_DIRETORIO in trilha[-1]["detalhe"]["motivo"]
    assert "pedido_extraido" not in [item["etapa"] for item in trilha]


async def test_modelo_invalido_tres_vezes_termina_em_falhou(montar, llm_falso, gravador):
    servico = montar(llm_falso("x", "y", "z"))

    registro = await servico.executar_pedido("p1", TEXTO_CARLA)

    assert registro.situacao == "falhou"
    motivo = _trilha(gravador)[-1]["detalhe"]["motivo"]
    assert "após 3 tentativas" in motivo


# --- retomada pela resposta do RH ---


def _rodrigo(time):
    return _json({**RODRIGO_SEM_TIME, "time": time})


async def test_resposta_invalida_gera_nova_pendencia(montar, llm_falso, gravador):
    servico = montar(llm_falso(_rodrigo(None), _rodrigo("Jurídico")))
    await servico.executar_pedido("p1", TEXTO_RODRIGO)

    registro = await servico.responder("p1", "p1-dado-1", {"texto": "É do time Jurídico"})

    assert registro.situacao == "aguardando_resposta"
    assert registro.pendencia["id"] == "p1-dado-2"
    assert '"Jurídico" não existe' in registro.pendencia["mensagem"]
    assert registro.pedido == RODRIGO_SEM_TIME
    with pytest.raises(PendenciaInexistente):
        await servico.responder("p1", "p1-dado-1", {"texto": "Dados"})
    assert servico.consultar("p1").pendencia["id"] == "p1-dado-2"


async def test_resposta_valida_completa_o_pedido(montar, llm_falso, gravador):
    llm = llm_falso(_rodrigo(None), _rodrigo("dados"))
    servico = montar(llm)
    await servico.executar_pedido("p1", TEXTO_RODRIGO)

    registro = await servico.responder("p1", "p1-dado-1", {"texto": "É do time de Dados"})

    assert registro.situacao == "concluido"
    assert registro.pendencia is None
    assert registro.pedido == {**RODRIGO_SEM_TIME, "time": "dados"}
    trilha = _trilha(gravador)
    respostas = [i["detalhe"] for i in trilha if i["etapa"] == "resposta_rh"]
    assert respostas == [{"pendencia_id": "p1-dado-1", "texto": "É do time de Dados"}]
    etapas = [i["etapa"] for i in trilha]
    assert etapas.index("pergunta_rh") < etapas.index("resposta_rh")
    assert trilha[-1]["etapa"] == "pedido_concluido"
    segundo_prompt = llm.prompts[1]
    assert TEXTO_RODRIGO in segundo_prompt
    assert "É do time de Dados" in segundo_prompt
    assert registro.pendencia is None


async def test_fusao_mantem_campos_quando_modelo_devolve_so_o_time(montar, llm_falso):
    so_time = _json({**dict.fromkeys(RODRIGO_SEM_TIME), "time": "Dados"})
    servico = montar(llm_falso(_rodrigo(None), so_time))
    await servico.executar_pedido("p1", TEXTO_RODRIGO)

    registro = await servico.responder("p1", "p1-dado-1", {"texto": "Dados"})

    assert registro.pedido == {**RODRIGO_SEM_TIME, "time": "dados"}


@pytest.mark.parametrize("resposta", [{"aprovado": True}, {"texto": ""}, {"texto": "  "}, {}])
async def test_resposta_sem_texto_e_invalida(montar, llm_falso, gravador, resposta):
    llm = llm_falso(_rodrigo(None))
    servico = montar(llm)
    antes = await servico.executar_pedido("p1", TEXTO_RODRIGO)
    trilha_antes = _trilha(gravador)

    with pytest.raises(RespostaInvalida):
        await servico.responder("p1", "p1-dado-1", resposta)

    assert servico.consultar("p1") == antes
    assert _trilha(gravador) == trilha_antes
    assert llm.chamadas == 1


async def test_responder_pedido_concluido_e_409(montar, llm_falso):
    servico = montar(llm_falso(_json(CARLA)))
    await servico.executar_pedido("p1", TEXTO_CARLA)

    with pytest.raises(PendenciaInexistente):
        await servico.responder("p1", "p1-dado-1", {"texto": "Dados"})


async def test_uma_chamada_ao_modelo_por_rodada(montar, llm_falso, gravador):
    llm = llm_falso(_rodrigo(None), _rodrigo("Jurídico"), _rodrigo("dados"))
    servico = montar(llm)

    await servico.executar_pedido("p1", TEXTO_RODRIGO)
    await servico.responder("p1", "p1-dado-1", {"texto": "É do time Jurídico"})
    registro = await servico.responder("p1", "p1-dado-2", {"texto": "É do time de Dados"})

    assert llm.chamadas == 3
    assert registro.pedido["time"] == "dados"
    extraidos = [i["detalhe"] for i in _trilha(gravador) if i["etapa"] == "pedido_extraido"]
    assert [e["rodada"] for e in extraidos] == [1, 2, 3]
    perguntas = [
        i["detalhe"]["pendencia_id"] for i in _trilha(gravador) if i["etapa"] == "pergunta_rh"
    ]
    assert perguntas == ["p1-dado-1", "p1-dado-2"]


async def test_retomada_apos_novo_runner(montar, llm_falso):
    primeiro = montar(llm_falso(_rodrigo(None)))
    await primeiro.executar_pedido("p1", TEXTO_RODRIGO)
    await primeiro.runner.close()

    segundo_llm = llm_falso(_rodrigo("dados"))
    segundo = montar(segundo_llm)
    registro = await segundo.responder("p1", "p1-dado-1", {"texto": "É do time de Dados"})

    assert registro.pedido == {**RODRIGO_SEM_TIME, "time": "dados"}
    assert registro.pendencia is None
    assert segundo_llm.chamadas == 1


async def test_motivo_da_falha_cita_o_erro_real_do_modelo(montar, llm_falso, gravador):
    erro = RuntimeError("404 NOT_FOUND modelo indisponível")
    servico = montar(llm_falso(erro, erro, erro))

    await servico.executar_pedido("p1", TEXTO_CARLA)

    motivo = _trilha(gravador)[-1]["detalhe"]["motivo"]
    assert "RuntimeError: 404 NOT_FOUND modelo indisponível" in motivo


async def test_encerrar_com_entrada_inesperada_falha(config_teste, gravador, diretorio_falso):
    nos = criar_nos(
        DependenciasEntendimento(gravador, diretorio_falso, criar_extrator(LlmFalso([])))
    )
    runner = criar_runner(config_teste, Workflow(name="esteira", edges=[("START", nos.encerrar)]))
    await runner.session_service.create_session(app_name="esteira", user_id="rh", session_id="p1")
    mensagem = types.Content(role="user", parts=[types.Part(text="qualquer")])
    saidas = [
        e.output
        async for e in runner.run_async(user_id="rh", session_id="p1", new_message=mensagem)
        if e.output is not None
    ]
    await runner.close()

    assert saidas == [{"situacao": "falhou", "motivo": MOTIVO_SAIDA_INESPERADA, "pedido": None}]
