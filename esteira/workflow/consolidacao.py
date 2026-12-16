"""Funções puras do provisionamento: pendência de aprovação e consolidação dos ramos.

Cada ramo devolve `{"sistema", "garantidos": [{sistema, recurso}], "falhas":
[{sistema, recurso, motivo}]}`; o ramo dos sensíveis usa `sistema =
"sensiveis"` e o campo extra `aprovado`.
"""

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

SISTEMAS = ("email", "github", "chat", "nuvem")
RAMO_SENSIVEIS = "sensiveis"


def id_pendencia_aprovacao(pedido_id: str) -> str:
    return f"{pedido_id}-aprovacao"


def montar_aprovacao(
    pessoa: str, time: str, gestor: Mapping[str, Any], sensiveis: Sequence[Mapping[str, str]]
) -> tuple[str, dict[str, Any]]:
    """Mensagem e payload da pendência de aprovação (o `pedido` o nó acrescenta)."""
    itens = ", ".join(f"{a['sistema']}/{a['recurso']}" for a in sensiveis)
    mensagem = f"Aprovar os acessos sensíveis de {pessoa} no time {time}: {itens}?"
    payload = {
        "tipo": "aprovacao",
        "gestor": {"nome": gestor.get("nome"), "email": gestor.get("email"), "time": time},
        "acessos": [dict(a) for a in sensiveis],
    }
    return mensagem, payload


def do_sistema(acessos: Iterable[Mapping[str, str]], sistema: str) -> list[dict[str, str]]:
    return [dict(a) for a in acessos if a["sistema"] == sistema]


def consolidar_resultados(
    ordem: Sequence[str], saidas: Mapping[str, Mapping[str, Any] | None]
) -> dict[str, Any]:
    """`criados` = garantidos de cada ramo na `ordem`; qualquer falha → `falhou`."""
    criados: list[dict[str, str]] = []
    motivos: list[str] = []
    for nome in ordem:
        saida = saidas.get(nome)
        if saida is None:
            motivos.append(f"{nome}: sem resultado")
            continue
        criados += [dict(a) for a in saida.get("garantidos", [])]
        motivos += [
            f"{f['sistema']}/{f['recurso']}: {f.get('motivo') or 'falhou'}"
            for f in saida.get("falhas", [])
        ]
    resultado: dict[str, Any] = {
        "situacao": "falhou" if motivos else "concluido",
        "acessos": {"criados": criados, "revogados": []},
    }
    if motivos:
        resultado["motivo"] = "; ".join(motivos)
    return resultado


def criados_parciais(saidas: Iterable[Mapping[str, Any]]) -> list[dict[str, str]]:
    """Garantidos dos ramos de sistema já vistos, na ordem dos sistemas."""
    por_sistema = {s["sistema"]: s for s in saidas if s.get("sistema") in SISTEMAS}
    return [
        dict(a)
        for sistema in SISTEMAS
        if sistema in por_sistema
        for a in por_sistema[sistema].get("garantidos", [])
    ]
