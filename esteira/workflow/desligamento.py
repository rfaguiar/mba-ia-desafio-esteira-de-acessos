"""Nós do desligamento: plano da política, quatro ramos de revogação e consolidação.

`planejar_revogacao → (revogar_email, revogar_github, revogar_chat, revogar_nuvem)
→ juntar_desligamento → consolidar_desligamento`.

- A política decide (garantia 1): times do GitHub e canais saem de
  `uniao_desligamento`; o modelo não participa de nenhum nó daqui.
- Só a pessoa desligada: o único e-mail usado é o confirmado pelo diretório
  em `conferir` (`consultar_colaborador`).
- Uma vez só (garantia 3): toda remoção passa pelos clientes de
  `esteira.sistemas`, idempotentes (`404` = já removido) e com retentativa.
- Paralelo (garantia 4): cada sistema é um ramo de fan-out; a junção própria
  (`JoinNode` exige todos os predecessores) espera os quatro.
- Sem sobra (garantia 5): `DELETE` em toda a união da política e em cada
  atribuição de nuvem listada; qualquer remoção que esgota as tentativas
  termina o pedido em `falhou`.

Cada ramo consulta o próprio sistema antes de remover, para saber o que a
pessoa tinha (`acessos_encontrados`). A trilha usa `registrar_async`, como na
admissão: os ramos dividem o loop com o `DatabaseSessionService`.
"""

from collections.abc import AsyncIterator, Awaitable, Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from google.adk import Context, Event
from google.adk.workflow import FunctionNode, JoinNode

from esteira.auditoria import Etapa, GravadorTrilha
from esteira.politica import Politica, uniao_desligamento
from esteira.sistemas import Desfecho, Sistemas, Tentativa
from esteira.sistemas.retentativa import AoTentar, ConsultaFalhou
from esteira.workflow.revogacao import (
    ORDEM_RAMOS_DESLIGAMENTO,
    consolidar_revogacao,
    papeis_revogados,
    revogados_do_ramo,
)

ROTA_REVOGAR = "revogar"
ROTA_ENCERRAR = "encerrar"
CHAVE_DESLIGAMENTO = "desligamento"
MOTIVO_SEM_EMAIL = "desligamento sem e-mail confirmado no diretório"

Remover = Callable[[str, AoTentar], Awaitable[Desfecho]]


@dataclass(frozen=True)
class DependenciasDesligamento:
    gravador: GravadorTrilha
    sistemas: Sistemas
    politica: Politica


@dataclass(frozen=True)
class NosDesligamento:
    planejar_revogacao: FunctionNode
    ramos: tuple[FunctionNode, ...]
    juntar: JoinNode
    consolidar: FunctionNode


def criar_nos_desligamento(dependencias: DependenciasDesligamento) -> NosDesligamento:
    gravador = dependencias.gravador
    sistemas = dependencias.sistemas

    def chamadas(pedido_id: str) -> AoTentar:
        async def ao_tentar(tentativa: Tentativa) -> None:
            await gravador.registrar_async(pedido_id, Etapa.CHAMADA_SISTEMA, tentativa.as_dict())

        return ao_tentar

    async def encontrar(pedido_id: str, sistema: str, email: str, encontrados: list[Any]) -> None:
        await gravador.registrar_async(
            pedido_id,
            Etapa.ACESSOS_ENCONTRADOS,
            {"sistema": sistema, "email": email, "encontrados": encontrados},
        )

    async def remover_em_serie(
        pedido_id: str,
        recursos: Sequence[str],
        remover: Remover,
        extras: Mapping[str, dict[str, Any]] | None = None,
    ) -> dict[str, Desfecho]:
        """Uma remoção por vez; uma falha não interrompe as demais do ramo.

        `extras` acrescenta campos ao `acesso_concluido` (na nuvem, o `papel`)."""
        ao_tentar = chamadas(pedido_id)
        extras = extras or {}
        desfechos = {}
        for recurso in recursos:
            desfecho = await remover(recurso, ao_tentar)
            await gravador.registrar_async(
                pedido_id,
                Etapa.ACESSO_CONCLUIDO,
                {
                    "sistema": desfecho.sistema,
                    "recurso": recurso,
                    "resultado": desfecho.resultado,
                    "motivo": desfecho.motivo,
                    **extras.get(recurso, {}),
                },
            )
            desfechos[recurso] = desfecho
        return desfechos

    async def revogar_email(pedido_id: str, plano: dict[str, Any]) -> tuple[list, list]:
        email = plano["email"]
        tem = await sistemas.email.existe(email, chamadas(pedido_id))
        encontrados = [email] if tem else []
        await encontrar(pedido_id, "email", email, encontrados)
        desfechos = await remover_em_serie(
            pedido_id, [email], lambda _r, t: sistemas.email.remover(email, t)
        )
        return revogados_do_ramo("email", encontrados, desfechos)

    async def revogar_github(pedido_id: str, plano: dict[str, Any]) -> tuple[list, list]:
        email, uniao = plano["email"], plano["times_github"]
        encontrados = await sistemas.github.times_da_pessoa(email, uniao, chamadas(pedido_id))
        await encontrar(pedido_id, "github", email, encontrados)
        desfechos = await remover_em_serie(
            pedido_id, uniao, lambda time, t: sistemas.github.remover(time, email, t)
        )
        return revogados_do_ramo("github", encontrados, desfechos)

    async def revogar_chat(pedido_id: str, plano: dict[str, Any]) -> tuple[list, list]:
        email, uniao = plano["email"], plano["canais"]
        encontrados = await sistemas.chat.canais_da_pessoa(email, uniao, chamadas(pedido_id))
        await encontrar(pedido_id, "chat", email, encontrados)
        desfechos = await remover_em_serie(
            pedido_id, uniao, lambda canal, t: sistemas.chat.remover(canal, email, t)
        )
        return revogados_do_ramo("chat", encontrados, desfechos)

    async def revogar_nuvem(pedido_id: str, plano: dict[str, Any]) -> tuple[list, list]:
        email = plano["email"]
        atribuicoes = await sistemas.nuvem.listar(email, chamadas(pedido_id))
        encontrados = [{"id": a["id"], "papel": a["papel"]} for a in atribuicoes]
        await encontrar(pedido_id, "nuvem", email, encontrados)
        desfechos = await remover_em_serie(
            pedido_id,
            [a["id"] for a in encontrados],
            lambda id_, t: sistemas.nuvem.revogar(id_, email, t),
            {a["id"]: {"papel": a["papel"]} for a in encontrados},
        )
        return papeis_revogados(encontrados, desfechos)

    revogacoes = {
        "email": revogar_email,
        "github": revogar_github,
        "chat": revogar_chat,
        "nuvem": revogar_nuvem,
    }

    async def planejar(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Event]:
        """Plano da revogação: e-mail confirmado no diretório e união da política."""
        pedido, email = node_input["pedido"], node_input.get("email")
        if not email:
            yield Event(
                output={"situacao": "falhou", "motivo": MOTIVO_SEM_EMAIL, "pedido": pedido},
                route=ROTA_ENCERRAR,
            )
            return
        uniao = uniao_desligamento(dependencias.politica)
        plano = {
            "pedido": pedido,
            "email": email,
            "times_github": list(uniao.times_github),
            "canais": list(uniao.canais),
        }
        await gravador.registrar_async(
            ctx.session.id,
            Etapa.ACESSOS_CALCULADOS,
            {k: plano[k] for k in ("email", "times_github", "canais")},
        )
        yield Event(output=plano, route=ROTA_REVOGAR, state={CHAVE_DESLIGAMENTO: plano})

    def ramo(sistema: str) -> Callable[..., AsyncIterator[Event]]:
        nome = f"revogar_{sistema}"

        async def executar_ramo(ctx: Context, node_input: dict[str, Any]) -> AsyncIterator[Event]:
            try:
                revogados, falhas = await revogacoes[sistema](ctx.session.id, node_input)
            except ConsultaFalhou as erro:
                # Sem saber o que existe, não dá para afirmar a revogação.
                revogados, falhas = [], [{"sistema": sistema, "recurso": "*", "motivo": str(erro)}]
            saida = {"sistema": sistema, "revogados": revogados, "falhas": falhas}
            yield Event(output=saida, state={nome: saida})

        return executar_ramo

    def consolidar(ctx: Context, node_input: dict[str, Any]) -> dict[str, Any]:
        """Saída final; ramo ausente na entrada da junção é completado pelo `state`."""
        entrada = node_input or {}
        saidas = {n: entrada.get(n) or ctx.state.get(n) for n in ORDEM_RAMOS_DESLIGAMENTO}
        resultado = consolidar_revogacao(saidas)
        resultado["pedido"] = ctx.state[CHAVE_DESLIGAMENTO]["pedido"]
        return resultado

    return NosDesligamento(
        planejar_revogacao=FunctionNode(func=planejar, name="planejar_revogacao"),
        ramos=tuple(FunctionNode(func=ramo(s), name=f"revogar_{s}") for s in revogacoes),
        juntar=JoinNode(name="juntar_desligamento"),
        consolidar=FunctionNode(func=consolidar, name="consolidar_desligamento"),
    )
