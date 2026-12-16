"""Prova do padrão no ADK instalado: ramo pausado com `RequestInput` + `JoinNode`.

Confirma o que a F06 assume do `google-adk` fixado:
- a execução termina com o ramo irmão concluído e só a pausa aberta;
- a resposta retoma o ramo pausado e a junção dispara;
- com um Runner novo sobre o mesmo SQLite (reinício da API), a junção também
  dispara e o ramo já concluído não roda de novo.
"""

from google.adk import Workflow
from google.adk.events import RequestInput
from google.adk.workflow import FunctionNode, JoinNode
from google.genai import types

from esteira.app import criar_runner
from esteira.persistencia import preparar_banco

PAUSA = "p1-aprovacao"


def _montar(execucoes: list[str]) -> Workflow:
    def inicio(node_input):
        execucoes.append("inicio")
        return {"valor": 1}

    def irmao(node_input):
        execucoes.append("irmao")
        return {"irmao": "ok"}

    def pedir(node_input):
        execucoes.append("pedir")
        return RequestInput(interrupt_id=PAUSA, message="Aprova?", payload={"tipo": "aprovacao"})

    def decidir(node_input):
        execucoes.append("decidir")
        return {"aprovado": node_input["aprovado"]}

    def fim(node_input):
        execucoes.append("fim")
        return {"situacao": "concluido", "juntou": sorted(node_input)}

    no_inicio = FunctionNode(func=inicio, name="inicio")
    no_irmao = FunctionNode(func=irmao, name="irmao")
    no_pedir = FunctionNode(func=pedir, name="pedir", rerun_on_resume=False)
    no_decidir = FunctionNode(func=decidir, name="decidir")
    juntar = JoinNode(name="juntar")
    no_fim = FunctionNode(func=fim, name="fim")
    return Workflow(
        name="esteira",
        edges=[
            ("START", no_inicio),
            (no_inicio, (no_irmao, no_pedir)),
            (no_pedir, no_decidir),
            ((no_irmao, no_decidir), juntar),
            (juntar, no_fim),
        ],
    )


async def _rodar(runner, mensagem):
    saidas, pausas = [], []
    async for evento in runner.run_async(user_id="rh", session_id="p1", new_message=mensagem):
        if evento.output is not None:
            saidas.append(evento.output)
        pausas += [c.id for c in evento.get_function_calls() if c.name == "adk_request_input"]
    return saidas, pausas


def _resposta(aprovado: bool) -> types.Content:
    return types.Content(
        role="user",
        parts=[
            types.Part(
                function_response=types.FunctionResponse(
                    id=PAUSA, name="adk_request_input", response={"aprovado": aprovado}
                )
            )
        ],
    )


async def _abrir(config, execucoes):
    preparar_banco(config.caminho_banco)
    runner = criar_runner(config, _montar(execucoes))
    await runner.session_service.create_session(app_name="esteira", user_id="rh", session_id="p1")
    texto = types.Content(role="user", parts=[types.Part(text="oi")])
    return runner, await _rodar(runner, texto)


async def test_irmao_conclui_e_execucao_termina_com_a_pausa(config_teste):
    execucoes = []
    runner, (saidas, pausas) = await _abrir(config_teste, execucoes)
    await runner.close()

    assert pausas == [PAUSA]
    assert {"irmao": "ok"} in saidas
    assert "fim" not in execucoes


async def test_resposta_retoma_e_junta(config_teste):
    execucoes = []
    runner, _ = await _abrir(config_teste, execucoes)

    saidas, pausas = await _rodar(runner, _resposta(True))
    await runner.close()

    assert pausas == []
    assert saidas[-1] == {"situacao": "concluido", "juntou": ["decidir", "irmao"]}
    assert execucoes.count("irmao") == 1


async def test_runner_novo_retoma_e_junta_sem_repetir_o_irmao(config_teste):
    execucoes = []
    runner, _ = await _abrir(config_teste, execucoes)
    await runner.close()

    depois = []
    novo = criar_runner(config_teste, _montar(depois))
    saidas, pausas = await _rodar(novo, _resposta(False))
    await novo.close()

    assert pausas == []
    assert saidas[-1] == {"situacao": "concluido", "juntou": ["decidir", "irmao"]}
    assert "irmao" not in depois
    assert "inicio" not in depois
