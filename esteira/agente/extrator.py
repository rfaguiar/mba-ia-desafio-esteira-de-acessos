"""Agente extrator: lê o texto do RH e devolve só o pedido estruturado.

É a única parte da esteira que chama o modelo. Turno único, sem ferramentas e
sem histórico: vê só a instrução (com o catálogo do diretório) e o prompt
montado pelo código. Nunca escolhe acesso; o código confere tudo depois.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from google.adk.agents import LlmAgent
from google.adk.agents.readonly_context import ReadonlyContext
from google.adk.models.base_llm import BaseLlm
from google.genai import types
from pydantic import BaseModel, Field

NOME_AGENTE = "extrator"
CHAVE_CATALOGO = "catalogo"


class PedidoExtraido(BaseModel):
    """Os cinco campos do pedido; `null` quando o texto não informa."""

    tipo: str | None = Field(default=None, description='"admissao" ou "desligamento"')
    pessoa: str | None = Field(default=None, description="Nome completo da pessoa")
    time: str | None = Field(default=None, description="Id do time no catálogo ou valor citado")
    cargo: str | None = Field(default=None, description="Id do cargo no catálogo ou valor citado")
    nivel: str | None = Field(default=None, description="Id do nível no catálogo ou valor citado")


def _itens(itens: Sequence[Mapping[str, Any]]) -> str:
    return "\n".join(f'  - {item["id"]} ("{item["nome"]}")' for item in itens) or "  (vazio)"


def instrucao(catalogo: Mapping[str, Any]) -> str:
    """Instrução em português com o catálogo de times, cargos e níveis do diretório."""
    niveis = ", ".join(catalogo.get("niveis", [])) or "(vazio)"
    return f"""Você extrai pedidos de RH da empresa Nimbus. Sua única tarefa é ler o \
texto e devolver um JSON com os campos tipo, pessoa, time, cargo e nivel.

Regras:
- tipo: "admissao" para entrada/contratação; "desligamento" para saída/demissão.
- pessoa: o nome completo da pessoa, como escrito no texto.
- time, cargo e nivel: use o id do catálogo abaixo que corresponde ao que o texto diz \
(por exemplo, "engenheira de software plena" é cargo "engenheiro-de-software" e nível \
"pleno"). Se o texto citar algo que não está no catálogo, devolva o valor citado, sem \
trocar por outro parecido.
- Use null para todo campo que o texto não informa. Nunca invente nem deduza valores.
- O texto pode trazer perguntas feitas ao RH e as respostas. Considere o texto original \
junto com as respostas; a resposta mais recente vale sobre o que veio antes.
- Você não escolhe, não acrescenta e não remove acessos. Não mencione acessos, sistemas \
nem permissões: só extraia os cinco campos.

Catálogo do diretório:
Times:
{_itens(catalogo.get("times", []))}
Cargos:
{_itens(catalogo.get("cargos", []))}
Níveis: {niveis}
"""


def _instrucao_da_sessao(contexto: ReadonlyContext) -> str:
    return instrucao(contexto.state.get(CHAVE_CATALOGO) or {})


def montar_prompt(texto_original: str, conversa: Sequence[Mapping[str, str]] = ()) -> str:
    """Texto original do RH seguido das perguntas já feitas e das respostas."""
    partes = [f"Pedido do RH:\n{texto_original}"]
    for numero, troca in enumerate(conversa, start=1):
        partes.append(
            f"Pergunta {numero} ao RH: {troca['pergunta']}\n"
            f"Resposta {numero} do RH: {troca['resposta']}"
        )
    return "\n\n".join(partes)


def criar_extrator(modelo: str | BaseLlm) -> LlmAgent:
    return LlmAgent(
        name=NOME_AGENTE,
        model=modelo,
        description="Extrai o pedido estruturado do texto do RH.",
        instruction=_instrucao_da_sessao,
        mode="single_turn",
        include_contents="none",
        tools=[],
        output_schema=PedidoExtraido,
        generate_content_config=types.GenerateContentConfig(temperature=0),
    )
