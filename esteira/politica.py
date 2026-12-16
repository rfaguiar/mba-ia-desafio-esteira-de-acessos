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


class ForaDaPolitica(Exception):
    """O time ou o nível pedido não tem bloco na política."""

    def __init__(self, categoria: str, valor: str) -> None:
        super().__init__(f"{categoria} '{valor}' não existe na política")
        self.categoria = categoria
        self.valor = valor


@dataclass(frozen=True)
class Acesso:
    """Um acesso num dos quatro sistemas; no e-mail, o recurso é o endereço."""

    sistema: str
    recurso: str

    def as_dict(self) -> dict[str, str]:
        return {"sistema": self.sistema, "recurso": self.recurso}


@dataclass(frozen=True)
class AcessosCalculados:
    nao_sensiveis: tuple[Acesso, ...]
    sensiveis: tuple[Acesso, ...]


@dataclass(frozen=True)
class UniaoDesligamento:
    times_github: tuple[str, ...]
    canais: tuple[str, ...]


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


def calcular_acessos(politica: Politica, time: str, nivel: str, email: str) -> AcessosCalculados:
    """Admissão: `todos` + `por_time[time]` + `por_nivel[nivel]`, sem repetir.

    A ordem é fixa por sistema (email, github, chat, nuvem) e, dentro dele, a
    da primeira aparição. Itens em `sensiveis` da mesma categoria vão à parte.
    """
    if time not in politica.por_time:
        raise ForaDaPolitica("time", time)
    if nivel not in politica.por_nivel:
        raise ForaDaPolitica("nivel", nivel)
    blocos = (politica.todos, politica.por_time[time], politica.por_nivel[nivel])

    nao_sensiveis: list[Acesso] = []
    sensiveis: list[Acesso] = []
    if any(bloco.email for bloco in blocos):
        nao_sensiveis.append(Acesso(SISTEMA_POR_CATEGORIA["email"], email))
    for categoria in CATEGORIAS_LISTA:
        recursos = dict.fromkeys(
            recurso for bloco in blocos for recurso in bloco.recursos.get(categoria, ())
        )
        sensiveis_da_categoria = politica.sensiveis.get(categoria, frozenset())
        for recurso in recursos:
            destino = sensiveis if recurso in sensiveis_da_categoria else nao_sensiveis
            destino.append(Acesso(SISTEMA_POR_CATEGORIA[categoria], recurso))

    return AcessosCalculados(nao_sensiveis=tuple(nao_sensiveis), sensiveis=tuple(sensiveis))


def uniao_desligamento(politica: Politica) -> UniaoDesligamento:
    """Times do GitHub e canais citados em qualquer bloco, sem repetir.

    O desligamento revoga tudo isso, porque a pessoa pode ter recebido qualquer
    item da política ao longo do tempo.
    """
    blocos = (politica.todos, *politica.por_time.values(), *politica.por_nivel.values())

    def unir(categoria: str) -> tuple[str, ...]:
        recursos = [recurso for bloco in blocos for recurso in bloco.recursos.get(categoria, ())]
        recursos += sorted(politica.sensiveis.get(categoria, ()))
        return tuple(dict.fromkeys(recursos))

    return UniaoDesligamento(times_github=unir("times_github"), canais=unir("canais"))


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
