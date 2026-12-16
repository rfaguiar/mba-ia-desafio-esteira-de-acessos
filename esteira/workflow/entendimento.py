"""Nós do entendimento do pedido: extração pelo modelo e conferência no diretório.

`preparar_extracao → extrair → conferir → (perguntar_rh → preparar_extracao | encerrar)`.

O modelo só extrai (`extrair`); o código confere tudo no diretório pelo MCP
(`conferir`). Enquanto falta dado, o fluxo só pergunta ao RH: a rota
`perguntar` não leva a nenhum nó que crie acesso. Pedido completo segue
pela rota do `tipo` (`admissao` → provisionamento da F06; `desligamento` →
revogação da F07). Todo resultado termina em `encerrar`, o único nó terminal.
"""

import logging
from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass, field
from typing import Any

from google.adk import Context, Event
from google.adk.agents import LlmAgent
from google.adk.events import RequestInput
from google.adk.workflow import FunctionNode
from google.genai import types
from pydantic import ValidationError

from esteira.agente import PedidoExtraido, montar_prompt
from esteira.agente.extrator import CHAVE_CATALOGO
from esteira.agente.retentativa import PoliticaModelo
from esteira.auditoria import Etapa, GravadorTrilha
from esteira.auditoria.plugin import resumir
from esteira.diretorio import AoConsultar, Diretorio, DiretorioIndisponivel, conferir_pedido

logger = logging.getLogger(__name__)

MAX_TENTATIVAS = 3
MOTIVO_DIRETORIO = "diretório indisponível"
MOTIVO_SAIDA_INESPERADA = "saída inesperada do workflow"

ROTA_EXTRAIR = "extrair"
ROTA_CONFERIR = "conferir"
ROTA_PERGUNTAR = "perguntar"
ROTA_ADMISSAO = "admissao"
ROTA_DESLIGAMENTO = "desligamento"
ROTA_ENCERRAR = "encerrar"

AbrirDiretorio = Callable[[AoConsultar], AbstractAsyncContextManager[Diretorio]]


@dataclass(frozen=True)
class DependenciasEntendimento:
    gravador: GravadorTrilha
    abrir_diretorio: AbrirDiretorio
    extrator: LlmAgent
    politica_modelo: PoliticaModelo = field(default_factory=PoliticaModelo)


@dataclass(frozen=True)
class NosEntendimento:
    preparar_extracao: FunctionNode
    extrair: FunctionNode
    conferir: FunctionNode
    perguntar_rh: FunctionNode
    encerrar: FunctionNode


def id_pendencia(pedido_id: str, rodada: int) -> str:
    return f"{pedido_id}-dado-{rodada}"


def _falha(motivo: str, pedido: dict[str, Any] | None = None) -> Event:
    saida: dict[str, Any] = {"situacao": "falhou", "motivo": motivo}
    if pedido is not None:
        saida["pedido"] = pedido
    return Event(output=saida, route=ROTA_ENCERRAR)


def _texto(conteudo: Any) -> str:
    if isinstance(conteudo, types.Content):
        return "".join(parte.text or "" for parte in conteudo.parts or [])
    return str(conteudo or "")


def criar_nos(dependencias: DependenciasEntendimento) -> NosEntendimento:
    gravador = dependencias.gravador

    def abrir(ctx: Context) -> AbstractAsyncContextManager[Diretorio]:
        """Sessão MCP do nó; cada consulta vira `consulta_diretorio` na trilha."""
        pedido_id = ctx.session.id

        def ao_consultar(ferramenta: str, argumentos: dict, resultado: dict) -> None:
            gravador.registrar(
                pedido_id,
                Etapa.CONSULTA_DIRETORIO,
                {
                    "ferramenta": ferramenta,
                    "argumentos": argumentos,
                    "resultado": resumir(resultado),
                },
            )

        return dependencias.abrir_diretorio(ao_consultar)

    async def preparar_extracao(ctx: Context, node_input: Any) -> AsyncIterator[Event]:
        """Monta o prompt da rodada: texto original mais as perguntas e respostas do RH."""
        texto_original = ctx.state.get("texto_original")
        conversa = list(ctx.state.get("conversa") or [])
        if texto_original is None:
            texto_original = _texto(node_input)
        else:
            resposta = node_input.get("texto") if isinstance(node_input, dict) else node_input
            conversa.append({"pergunta": ctx.state.get("pergunta", ""), "resposta": str(resposta)})

        catalogo = ctx.state.get(CHAVE_CATALOGO)
        if catalogo is None:
            try:
                async with abrir(ctx) as diretorio:
                    times = (await diretorio.listar_times()).get("times", [])
                    cargos = await diretorio.listar_cargos()
            except DiretorioIndisponivel:
                yield _falha(MOTIVO_DIRETORIO)
                return
            catalogo = {
                "times": [{"id": time["id"], "nome": time["nome"]} for time in times],
                "cargos": cargos.get("cargos", []),
                "niveis": cargos.get("niveis", []),
            }

        rodada = int(ctx.state.get("rodada") or 0) + 1
        yield Event(
            output=montar_prompt(texto_original, conversa),
            route=ROTA_EXTRAIR,
            state={
                "texto_original": texto_original,
                "rodada": rodada,
                "conversa": conversa,
                CHAVE_CATALOGO: catalogo,
            },
        )

    async def extrair(ctx: Context, node_input: str) -> AsyncIterator[Event]:
        """Chama o agente até `MAX_TENTATIVAS` falhas; vazio, JSON inválido ou erro repetem.

        Falha passageira do Gemini (sobrecarga, cota por minuto, timeout) não
        gasta tentativa: espera o backoff da `PoliticaModelo` e repete, dentro
        do limite de esperas e de segundos da política.
        """
        politica = dependencias.politica_modelo
        rodada = int(ctx.state.get("rodada") or 1)
        ultimo_erro = ""
        chamadas = falhas = esperas = 0
        esperado = 0.0
        while falhas < MAX_TENTATIVAS:
            chamadas += 1
            try:
                saida = await ctx.run_node(
                    dependencias.extrator,
                    node_input=node_input,
                    run_id=f"extracao-{rodada}-{chamadas}",
                )
            except Exception as erro:
                # O ADK embrulha a falha do filho em `DynamicNodeFailError.error`.
                causa = getattr(erro, "error", None) or erro.__cause__ or erro
                ultimo_erro = f"{type(causa).__name__}: {causa}"
                espera = politica.espera(causa, esperas + 1, esperado)
                if espera is None:
                    falhas += 1
                    continue
                esperas += 1
                esperado += espera
                logger.warning(
                    "extrator falhou de passagem (%s); nova chamada em %.1f s",
                    resumir(ultimo_erro, 200),
                    espera,
                )
                await politica.dormir(espera)
                continue
            try:
                pedido = PedidoExtraido.model_validate(saida).model_dump()
            except ValidationError as erro:
                ultimo_erro = "resposta vazia" if saida is None else f"ValidationError: {erro}"
                falhas += 1
                continue
            gravador.registrar(ctx.session.id, Etapa.PEDIDO_EXTRAIDO, {"rodada": rodada, **pedido})
            yield Event(output=pedido, route=ROTA_CONFERIR)
            return
        yield _falha(
            f"modelo não devolveu um pedido válido após {chamadas} tentativas: "
            f"{resumir(ultimo_erro, 500)}"
        )

    async def conferir(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Event]:
        """Confere no diretório; completo segue pela rota do `tipo`, incompleto pergunta ao RH."""
        try:
            async with abrir(ctx) as diretorio:
                conferencia = await conferir_pedido(
                    node_input,
                    ctx.state.get("validado"),
                    diretorio,
                    catalogo=ctx.state.get(CHAVE_CATALOGO),
                )
        except DiretorioIndisponivel:
            yield _falha(MOTIVO_DIRETORIO)
            return
        validado = {campo: valor for campo, valor in conferencia.pedido.items() if valor}
        if conferencia.completo:
            yield Event(
                output={
                    "pedido": conferencia.pedido,
                    "gestor": conferencia.gestor,
                    "email": conferencia.email,
                },
                route=(
                    ROTA_DESLIGAMENTO
                    if conferencia.pedido["tipo"] == "desligamento"
                    else ROTA_ADMISSAO
                ),
                state={"validado": validado},
            )
            return
        yield Event(
            output={
                "mensagem": conferencia.mensagem,
                "campos": [falta.campo for falta in conferencia.faltantes],
                "pedido": conferencia.pedido,
            },
            route=ROTA_PERGUNTAR,
            state={"validado": validado, "pergunta": conferencia.mensagem},
        )

    def perguntar_rh(ctx: Context, node_input: dict[str, Any]) -> RequestInput:
        """Pendência `dado_faltante` com id novo a cada rodada e o pedido parcial."""
        pendencia_id = id_pendencia(ctx.session.id, int(ctx.state.get("rodada") or 1))
        gravador.registrar(
            ctx.session.id,
            Etapa.PERGUNTA_RH,
            {
                "pendencia_id": pendencia_id,
                "mensagem": node_input["mensagem"],
                "campos": node_input["campos"],
            },
        )
        return RequestInput(
            interrupt_id=pendencia_id,
            message=node_input["mensagem"],
            payload={
                "tipo": "dado_faltante",
                "campos": node_input["campos"],
                "pedido": node_input["pedido"],
            },
        )

    def encerrar(node_input: Any) -> dict[str, Any]:
        """Terminal único: repassa a saída final; qualquer outra entrada é `falhou`."""
        if isinstance(node_input, dict) and "situacao" in node_input:
            return node_input
        pedido = node_input.get("pedido") if isinstance(node_input, dict) else None
        return {"situacao": "falhou", "motivo": MOTIVO_SAIDA_INESPERADA, "pedido": pedido}

    return NosEntendimento(
        preparar_extracao=FunctionNode(func=preparar_extracao, name="preparar_extracao"),
        extrair=FunctionNode(func=extrair, name="extrair", rerun_on_resume=True),
        conferir=FunctionNode(func=conferir, name="conferir"),
        perguntar_rh=FunctionNode(func=perguntar_rh, name="perguntar_rh", rerun_on_resume=False),
        encerrar=FunctionNode(func=encerrar, name="encerrar"),
    )
