"""Funções puras do desligamento: o que foi revogado em cada ramo e a consolidação.

Um item entra em `revogados` só se a consulta do ramo o encontrou com a pessoa
**e** a remoção terminou em sucesso (`removido` ou `nao_encontrado`). O GitHub
responde `204` mesmo para quem não é membro, por isso só a consulta prévia diz
o que a pessoa tinha. Toda remoção que falhou vai para as falhas do ramo.

Cada ramo devolve `{"sistema", "revogados": [{sistema, recurso}], "falhas":
[{sistema, recurso, motivo}]}`.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from esteira.sistemas import Desfecho

ItemRevogado = dict[str, str]


def _falha(sistema: str, recurso: str, desfecho: Desfecho | None) -> dict[str, str]:
    motivo = "sem desfecho" if desfecho is None else desfecho.motivo or desfecho.resultado
    return {"sistema": sistema, "recurso": recurso, "motivo": motivo}


def _falhas(sistema: str, desfechos: Mapping[str, Desfecho]) -> list[dict[str, str]]:
    return [_falha(sistema, r, d) for r, d in desfechos.items() if not d.sucesso]


def revogados_do_ramo(
    sistema: str, encontrados: Sequence[str], desfechos: Mapping[str, Desfecho]
) -> tuple[list[ItemRevogado], list[dict[str, str]]]:
    """`(revogados, falhas)` de e-mail, GitHub ou chat; `desfechos` por recurso."""
    revogados = []
    falhas = _falhas(sistema, desfechos)
    for recurso in encontrados:
        desfecho = desfechos.get(recurso)
        if desfecho is None:
            falhas.append(_falha(sistema, recurso, None))
        elif desfecho.sucesso:
            revogados.append({"sistema": sistema, "recurso": recurso})
    return revogados, falhas


def papeis_revogados(
    atribuicoes: Sequence[Mapping[str, Any]], desfechos: Mapping[str, Desfecho]
) -> tuple[list[ItemRevogado], list[dict[str, str]]]:
    """Papéis da nuvem revogados, sem repetir; `desfechos` por id de atribuição.

    Um papel só conta como revogado quando todas as suas atribuições saíram.
    """
    falhas = _falhas("nuvem", desfechos)
    papeis: dict[str, bool] = {}
    for atribuicao in atribuicoes:
        desfecho = desfechos.get(atribuicao["id"])
        if desfecho is None:
            falhas.append(_falha("nuvem", atribuicao["id"], None))
        ok = desfecho is not None and desfecho.sucesso
        papeis[atribuicao["papel"]] = papeis.get(atribuicao["papel"], True) and ok
    revogados = [{"sistema": "nuvem", "recurso": p} for p, ok in papeis.items() if ok]
    return revogados, falhas
