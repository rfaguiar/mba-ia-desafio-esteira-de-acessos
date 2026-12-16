"""Nós do provisionamento da admissão: cálculo, quatro ramos de sistema e aprovação.

`calcular_acessos → (ramo_email, ramo_github, ramo_chat, ramo_nuvem,
pedir_aprovacao → aplicar_decisao) → juntar → consolidar`.

- A política decide (garantia 1): a lista sai de `esteira.politica`; o modelo
  não participa de nenhum nó daqui.
- Nada sensível sem o gestor (garantia 2): o único nó que escreve sensíveis é
  `aplicar_decisao`, alcançado só depois da resposta à pausa, e ele só escreve
  com `aprovado is True`.
- Uma vez só (garantia 3): toda escrita passa pelos clientes de
  `esteira.sistemas`, que reconciliam pela consulta.
- Paralelo (garantia 4): cada sistema é um ramo de fan-out. O ramo de
  aprovação sempre existe, porque o `JoinNode` exige todos os predecessores
  concluídos: sem sensíveis ele conclui na hora, sem pausar.

A trilha é gravada com `registrar_async`: os ramos rodam juntos com o
`DatabaseSessionService` no mesmo loop, e uma escrita síncrona no SQLite
bloquearia o loop enquanto a sessão segura o bloqueio de escrita.
"""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Sequence
from dataclasses import dataclass
from typing import Any

from google.adk import Context, Event
from google.adk.events import RequestInput
from google.adk.workflow import FunctionNode, JoinNode

from esteira.auditoria import Etapa, GravadorTrilha
from esteira.email import NomeInvalido, gerar_email
from esteira.politica import ForaDaPolitica, Politica, calcular_acessos
from esteira.sistemas import Desfecho, Sistemas, Tentativa
from esteira.sistemas.retentativa import AoTentar
from esteira.workflow.consolidacao import (
    RAMO_SENSIVEIS,
    SISTEMAS,
    consolidar_resultados,
    do_sistema,
    id_pendencia_aprovacao,
    montar_aprovacao,
)

ROTA_PROVISIONAR = "provisionar"
ROTA_ENCERRAR = "encerrar"

CHAVE_ADMISSAO = "admissao"
NOME_APLICAR_DECISAO = "aplicar_decisao"
ORDEM_RAMOS = (*(f"ramo_{s}" for s in SISTEMAS), f"ramo_{RAMO_SENSIVEIS}")


def _motivo(erro: Exception) -> str:
    if isinstance(erro, NomeInvalido):
        return f"nome sem sobrenome para gerar o e-mail: {erro}"
    return f"fora da política: {erro}"


@dataclass(frozen=True)
class DependenciasProvisionamento:
    gravador: GravadorTrilha
    sistemas: Sistemas
    politica: Politica


@dataclass(frozen=True)
class NosProvisionamento:
    calcular_acessos: FunctionNode
    ramos: tuple[FunctionNode, ...]
    pedir_aprovacao: FunctionNode
    aplicar_decisao: FunctionNode
    juntar: JoinNode
    consolidar: FunctionNode


def criar_nos_provisionamento(dependencias: DependenciasProvisionamento) -> NosProvisionamento:
    gravador = dependencias.gravador
    sistemas = dependencias.sistemas

    def operacao(
        acesso: dict[str, str], email: str, pedido_id: str, ao_tentar: AoTentar
    ) -> Awaitable[Desfecho]:
        recurso = acesso["recurso"]
        match acesso["sistema"]:
            case "email":
                return sistemas.email.criar(email, ao_tentar)
            case "github":
                return sistemas.github.adicionar(recurso, email, ao_tentar)
            case "chat":
                return sistemas.chat.adicionar(recurso, email, pedido_id, ao_tentar)
            case "nuvem":
                return sistemas.nuvem.atribuir(email, recurso, ao_tentar)
        raise ValueError(f"sistema desconhecido: {acesso['sistema']}")

    async def executar(
        pedido_id: str, email: str, acessos: Sequence[dict[str, str]], rotulo: str
    ) -> dict[str, Any]:
        """Operações em sequência; uma falha não interrompe as demais do ramo."""

        async def ao_tentar(tentativa: Tentativa) -> None:
            await gravador.registrar_async(pedido_id, Etapa.CHAMADA_SISTEMA, tentativa.as_dict())

        garantidos, falhas = [], []
        for acesso in acessos:
            desfecho = await operacao(acesso, email, pedido_id, ao_tentar)
            await gravador.registrar_async(
                pedido_id,
                Etapa.ACESSO_CONCLUIDO,
                {
                    "sistema": acesso["sistema"],
                    "recurso": acesso["recurso"],
                    "resultado": desfecho.resultado,
                    "motivo": desfecho.motivo,
                },
            )
            if desfecho.sucesso:
                garantidos.append(dict(acesso))
            else:
                falhas.append({**acesso, "motivo": desfecho.motivo})
        return {"sistema": rotulo, "garantidos": garantidos, "falhas": falhas}

    async def calcular(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Event]:
        """Acessos da política para time e nível já validados no diretório."""
        pedido = node_input["pedido"]
        try:
            email = gerar_email(pedido["pessoa"])
            calculados = calcular_acessos(
                dependencias.politica, pedido["time"], pedido["nivel"], email
            )
        except (ForaDaPolitica, NomeInvalido) as erro:
            yield Event(
                output={"situacao": "falhou", "motivo": _motivo(erro), "pedido": pedido},
                route=ROTA_ENCERRAR,
            )
            return
        admissao = {
            "pedido": pedido,
            "email": email,
            "gestor": node_input.get("gestor") or {},
            "nao_sensiveis": [a.as_dict() for a in calculados.nao_sensiveis],
            "sensiveis": [a.as_dict() for a in calculados.sensiveis],
        }
        await gravador.registrar_async(
            ctx.session.id,
            Etapa.ACESSOS_CALCULADOS,
            {k: admissao[k] for k in ("email", "nao_sensiveis", "sensiveis")},
        )
        yield Event(output=admissao, route=ROTA_PROVISIONAR, state={CHAVE_ADMISSAO: admissao})

    def ramo(sistema: str) -> Callable[..., AsyncIterator[Event]]:
        async def executar_ramo(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Event]:
            acessos = do_sistema(node_input["nao_sensiveis"], sistema)
            saida = await executar(ctx.session.id, node_input["email"], acessos, sistema)
            yield Event(output=saida, state={f"ramo_{sistema}": saida})

        return executar_ramo

    async def pedir_aprovacao(ctx: Context, node_input: dict[str, Any]) -> Any:
        """Sem sensíveis passa direto; com sensíveis pausa só este ramo."""
        if not node_input["sensiveis"]:
            return {"aprovado": None}
        pedido = node_input["pedido"]
        pendencia_id = id_pendencia_aprovacao(ctx.session.id)
        mensagem, payload = montar_aprovacao(
            pedido["pessoa"], pedido["time"], node_input["gestor"], node_input["sensiveis"]
        )
        await gravador.registrar_async(
            ctx.session.id,
            Etapa.APROVACAO_SOLICITADA,
            {
                "pendencia_id": pendencia_id,
                "gestor": payload["gestor"],
                "acessos": payload["acessos"],
            },
        )
        return RequestInput(
            interrupt_id=pendencia_id, message=mensagem, payload={**payload, "pedido": pedido}
        )

    async def aplicar_decisao(ctx: Context, node_input: Any) -> AsyncIterator[Event]:
        """Cria os sensíveis (GitHub e nuvem em paralelo) só com `aprovado is True`."""
        admissao = ctx.state[CHAVE_ADMISSAO]
        sensiveis = admissao["sensiveis"]
        aprovado = node_input.get("aprovado") if isinstance(node_input, dict) else None
        saida: dict[str, Any] = {
            "sistema": RAMO_SENSIVEIS,
            "aprovado": aprovado,
            "garantidos": [],
            "falhas": [],
        }
        if sensiveis:
            pedido_id = ctx.session.id
            await gravador.registrar_async(
                pedido_id,
                Etapa.DECISAO_GESTOR,
                {"pendencia_id": id_pendencia_aprovacao(pedido_id), "aprovado": aprovado},
            )
            if aprovado is True:
                por_sistema = [do_sistema(sensiveis, s) for s in SISTEMAS]
                resultados = await asyncio.gather(
                    *(
                        executar(pedido_id, admissao["email"], acessos, RAMO_SENSIVEIS)
                        for acessos in por_sistema
                        if acessos
                    )
                )
                for resultado in resultados:
                    saida["garantidos"] += resultado["garantidos"]
                    saida["falhas"] += resultado["falhas"]
        yield Event(output=saida, state={f"ramo_{RAMO_SENSIVEIS}": saida})

    def consolidar(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        """Saída final; ramo ausente na entrada da junção é completado pelo `state`."""
        entrada = dict(node_input or {})
        entrada[f"ramo_{RAMO_SENSIVEIS}"] = entrada.pop(NOME_APLICAR_DECISAO, None)
        saidas = {nome: entrada.get(nome) or ctx.state.get(nome) for nome in ORDEM_RAMOS}
        resultado = consolidar_resultados(ORDEM_RAMOS, saidas)
        resultado["pedido"] = ctx.state[CHAVE_ADMISSAO]["pedido"]
        return resultado

    return NosProvisionamento(
        calcular_acessos=FunctionNode(func=calcular, name="calcular_acessos"),
        ramos=tuple(FunctionNode(func=ramo(s), name=f"ramo_{s}") for s in SISTEMAS),
        pedir_aprovacao=FunctionNode(
            func=pedir_aprovacao, name="pedir_aprovacao", rerun_on_resume=False
        ),
        aplicar_decisao=FunctionNode(func=aplicar_decisao, name=NOME_APLICAR_DECISAO),
        juntar=JoinNode(name="juntar"),
        consolidar=FunctionNode(func=consolidar, name="consolidar"),
    )
