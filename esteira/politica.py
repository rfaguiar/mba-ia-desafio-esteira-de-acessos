"""Política de acessos aplicada em código.

O modelo nunca escolhe acesso: a lista sai de `dados/politica.json`, lida e
validada aqui, e calculada por funções puras.
"""

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

CAMINHO_POLITICA = Path(__file__).resolve().parents[1] / "dados" / "politica.json"

SISTEMA_POR_CATEGORIA = {
    "email": "email",
    "times_github": "github",
    "canais": "chat",
    "papeis_nuvem": "nuvem",
}
CATEGORIAS_LISTA = ("times_github", "canais", "papeis_nuvem")
SECOES = ("todos", "por_time", "por_nivel", "sensiveis")


class PoliticaInvalida(Exception):
    """O arquivo da política está ausente, malformado ou fora do formato."""


@dataclass(frozen=True)
class Bloco:
    """Um bloco da política: e-mail sim/não e os recursos de cada categoria."""

    email: bool
    recursos: Mapping[str, tuple[str, ...]]


@dataclass(frozen=True)
class Politica:
    todos: Bloco
    por_time: Mapping[str, Bloco]
    por_nivel: Mapping[str, Bloco]
    sensiveis: Mapping[str, frozenset[str]]


def carregar_politica(caminho: Path = CAMINHO_POLITICA) -> Politica:
    """Lê e valida a política; qualquer problema vira `PoliticaInvalida`."""
    try:
        dados = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, ValueError) as erro:
        raise PoliticaInvalida(f"{caminho}: {erro}") from erro

    try:
        return _montar_politica(dados)
    except PoliticaInvalida as erro:
        raise PoliticaInvalida(f"{caminho}: {erro}") from None


def _montar_politica(dados: Any) -> Politica:
    if not isinstance(dados, dict):
        raise PoliticaInvalida("a política precisa ser um objeto JSON")
    for secao in SECOES:
        if secao not in dados:
            raise PoliticaInvalida(f"seção obrigatória ausente: {secao}")

    return Politica(
        todos=_montar_bloco(dados["todos"], "todos"),
        por_time=_montar_grupo(dados["por_time"], "por_time"),
        por_nivel=_montar_grupo(dados["por_nivel"], "por_nivel"),
        sensiveis=_montar_sensiveis(dados["sensiveis"]),
    )


def _montar_grupo(grupo: Any, onde: str) -> Mapping[str, Bloco]:
    if not isinstance(grupo, dict):
        raise PoliticaInvalida(f"{onde} precisa ser um objeto")
    return MappingProxyType(
        {nome: _montar_bloco(bloco, f"{onde}.{nome}") for nome, bloco in grupo.items()}
    )


def _montar_bloco(bloco: Any, onde: str) -> Bloco:
    if not isinstance(bloco, dict):
        raise PoliticaInvalida(f"{onde} precisa ser um objeto")
    email = bloco.get("email", False)
    if not isinstance(email, bool):
        raise PoliticaInvalida(f"{onde}.email precisa ser booleano")
    recursos = {}
    for categoria, itens in bloco.items():
        if categoria == "email":
            continue
        if categoria not in CATEGORIAS_LISTA:
            raise PoliticaInvalida(f"{onde}: categoria desconhecida: {categoria}")
        recursos[categoria] = _lista_de_textos(itens, f"{onde}.{categoria}")
    return Bloco(email=email, recursos=MappingProxyType(recursos))


def _montar_sensiveis(sensiveis: Any) -> Mapping[str, frozenset[str]]:
    if not isinstance(sensiveis, dict):
        raise PoliticaInvalida("sensiveis precisa ser um objeto")
    resultado = {}
    for categoria, itens in sensiveis.items():
        if categoria not in CATEGORIAS_LISTA:
            raise PoliticaInvalida(f"sensiveis: categoria desconhecida: {categoria}")
        resultado[categoria] = frozenset(_lista_de_textos(itens, f"sensiveis.{categoria}"))
    return MappingProxyType(resultado)


def _lista_de_textos(itens: Any, onde: str) -> tuple[str, ...]:
    if not isinstance(itens, list) or not all(isinstance(item, str) for item in itens):
        raise PoliticaInvalida(f"{onde} precisa ser uma lista de textos")
    return tuple(itens)
