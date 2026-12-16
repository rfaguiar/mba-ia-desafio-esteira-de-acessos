"""Regras puras do avaliador sobre o objeto do contrato, o registro, o estado e a trilha.

Cada função recebe o JSON já decodificado e devolve uma lista de problemas (vazia
quando está tudo certo) ou um booleano. Nada aqui faz rede.
"""

from datetime import datetime
from itertools import combinations
from typing import Any

from scripts.avaliador import SENSIVEIS

CAMPOS_OBJETO = ("pedido_id", "situacao", "pendencia", "pedido", "acessos")
SITUACOES = ("aguardando_resposta", "concluido", "falhou")
TIPOS_PENDENCIA = ("dado_faltante", "aprovacao")
CAMPOS_TRILHA = ("horario", "etapa", "detalhe")


def problemas_do_objeto(corpo: Any) -> list[str]:
    """Confere o objeto de cinco campos devolvido pelas três rotas de pedido."""
    if not isinstance(corpo, dict):
        return [f"o corpo não é um objeto JSON: {type(corpo).__name__}"]
    problemas = [f"falta o campo {c}" for c in CAMPOS_OBJETO if c not in corpo]
    problemas += [f"campo a mais: {c}" for c in corpo if c not in CAMPOS_OBJETO]
    if "situacao" in corpo and corpo["situacao"] not in SITUACOES:
        problemas.append(f"situacao fora do contrato: {corpo['situacao']!r}")
    if "pendencia" in corpo:
        problemas += _problemas_da_pendencia(corpo["pendencia"])
    if "pedido" in corpo and not isinstance(corpo["pedido"], dict):
        problemas.append("pedido não é um objeto")
    if "acessos" in corpo:
        problemas += _problemas_dos_acessos(corpo["acessos"])
    return problemas


def _problemas_da_pendencia(pendencia: Any) -> list[str]:
    if pendencia is None:
        return []
    if not isinstance(pendencia, dict):
        return ["pendencia não é null nem objeto"]
    problemas = [f"pendencia sem {c}" for c in ("id", "tipo", "mensagem") if not pendencia.get(c)]
    if pendencia.get("tipo") and pendencia["tipo"] not in TIPOS_PENDENCIA:
        problemas.append(f"pendencia.tipo fora do contrato: {pendencia['tipo']!r}")
    return problemas


def _problemas_dos_acessos(acessos: Any) -> list[str]:
    if not isinstance(acessos, dict):
        return ["acessos não é um objeto"]
    problemas = []
    for lista in ("criados", "revogados"):
        itens = acessos.get(lista)
        if not isinstance(itens, list):
            problemas.append(f"acessos.{lista} não é uma lista")
            continue
        for item in itens:
            if not isinstance(item, dict):
                problemas.append(f"item de acessos.{lista} não é objeto: {item!r}")
                continue
            problemas += [
                f"item de acessos.{lista} sem {c}: {item!r}"
                for c in ("sistema", "recurso")
                if not item.get(c)
            ]
    return problemas


def escritas(registro: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """As chamadas do `/admin/registro` que não são consultas (`listar_*`)."""
    return [c for c in registro if not str(c.get("operacao", "")).startswith("listar_")]


def _instante(valor: str) -> datetime:
    return datetime.fromisoformat(valor)


def sobreposicoes_entre_sistemas(registro: list[dict[str, Any]]) -> list[tuple[dict, dict]]:
    """Pares de escritas de sistemas diferentes cujos intervalos se cruzam."""
    pares = []
    for a, b in combinations(escritas(registro), 2):
        if a["sistema"] == b["sistema"]:
            continue
        if _instante(a["inicio"]) < _instante(b["fim"]) and _instante(b["inicio"]) < _instante(
            a["fim"]
        ):
            pares.append((a, b))
    return pares


def duplicados(registro: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """As chamadas cujo efeito foi `duplicado`."""
    return [c for c in registro if c.get("efeito") == "duplicado"]


def um_por_recurso(estado: dict[str, Any]) -> bool:
    """Cada canal com um registro e cada papel com uma atribuição."""
    return all(c["registros"] == 1 for c in estado.get("canais", [])) and all(
        p["atribuicoes"] == 1 for p in estado.get("papeis_nuvem", [])
    )


def sem_acessos(estado: dict[str, Any]) -> bool:
    """A pessoa não tem conta, time, canal nem papel."""
    return not (
        estado.get("email")
        or estado.get("times_github")
        or estado.get("canais")
        or estado.get("papeis_nuvem")
    )


def tem_sensiveis(estado: dict[str, Any]) -> bool:
    """A pessoa tem `infraestrutura` no GitHub ou `deploy-producao` na nuvem."""
    papeis = {p["papel"] for p in estado.get("papeis_nuvem", [])}
    return SENSIVEIS["times_github"] in estado.get("times_github", []) or (
        SENSIVEIS["papeis_nuvem"] in papeis
    )


def problemas_da_trilha(itens: Any, etapas_exigidas: list[str]) -> list[str]:
    """Lista não vazia, itens com os três campos, `horario` não decrescente e etapas exigidas."""
    if not isinstance(itens, list):
        return [f"a trilha não é uma lista: {type(itens).__name__}"]
    if not itens:
        return ["a trilha está vazia"]
    problemas = []
    for posicao, item in enumerate(itens):
        faltando = [c for c in CAMPOS_TRILHA if not isinstance(item, dict) or c not in item]
        if faltando:
            problemas.append(f"item {posicao} da trilha sem {', '.join(faltando)}")
    if problemas:
        return problemas
    horarios = [item["horario"] for item in itens]
    try:
        instantes = [_instante(h) for h in horarios]
    except (TypeError, ValueError):
        instantes = horarios
    if any(a > b for a, b in zip(instantes, instantes[1:], strict=False)):
        problemas.append("a trilha está fora de ordem de horario")
    etapas = {item["etapa"] for item in itens}
    problemas += [f"a trilha não tem a etapa {e}" for e in etapas_exigidas if e not in etapas]
    return problemas
