import re

from esteira.agente import PedidoExtraido, criar_extrator, instrucao, montar_prompt
from tests.conftest import CARGOS_TESTE, NIVEIS_TESTE, TIMES_TESTE, LlmFalso

CATALOGO = {
    "times": [{"id": t["id"], "nome": t["nome"]} for t in TIMES_TESTE],
    "cargos": CARGOS_TESTE,
    "niveis": NIVEIS_TESTE,
}
CAMPOS = ["tipo", "pessoa", "time", "cargo", "nivel"]


def test_schema_tem_os_cinco_campos_opcionais():
    assert list(PedidoExtraido.model_fields) == CAMPOS
    assert PedidoExtraido().model_dump() == dict.fromkeys(CAMPOS)


def test_instrucao_lista_catalogo_e_proibe_acessos():
    texto = instrucao(CATALOGO)

    for item in CATALOGO["times"] + CATALOGO["cargos"]:
        assert item["id"] in texto
        assert item["nome"] in texto
    for nivel in NIVEIS_TESTE:
        assert nivel in texto
    assert "não escolhe, não acrescenta e não remove acessos" in texto
    assert "null" in texto


def test_prompt_inclui_texto_original_e_respostas():
    conversa = [
        {"pergunta": "Qual é o time?", "resposta": "É do time Jurídico"},
        {"pergunta": "O time não existe. Qual é o time?", "resposta": "É do time de Dados"},
    ]

    prompt = montar_prompt("Admissão do Rodrigo Salles", conversa)

    assert prompt.startswith("Pedido do RH:\nAdmissão do Rodrigo Salles")
    posicoes = [prompt.index(parte) for parte in ("Rodrigo", "Jurídico", "de Dados")]
    assert posicoes == sorted(posicoes)
    assert len(re.findall(r"Resposta \d do RH", prompt)) == 2


def test_prompt_sem_conversa_tem_so_o_texto():
    assert montar_prompt("Desligamento do Marcos") == "Pedido do RH:\nDesligamento do Marcos"


def test_agente_sem_ferramentas_e_turno_unico():
    agente = criar_extrator(LlmFalso([]))

    assert agente.tools == []
    assert agente.sub_agents == []
    assert agente.mode == "single_turn"
    assert agente.include_contents == "none"
    assert agente.output_schema is PedidoExtraido
    assert agente.generate_content_config.temperature == 0


def test_agente_aceita_nome_do_modelo():
    assert criar_extrator("gemini-2.5-flash-lite").model == "gemini-2.5-flash-lite"
