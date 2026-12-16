"""Normalização determinística do que o modelo extraiu para os ids do diretório.

Funções puras: nada aqui consulta o diretório. O que não casa devolve `None`
e vira `dado_faltante` na conferência, nunca um chute.
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping

_SEPARADORES = re.compile(r"[\s_-]+")
_PREFIXO_TIME = re.compile(r"^(?:time|equipe)(?:\s+(?:de|do|da|dos|das))?\s+", re.IGNORECASE)

# Flexões femininas dos cargos do diretório.
_FLEXOES = {"engenheira": "engenheiro"}

# Variações aceitas para cada nível canônico.
_NIVEIS = {
    "junior": "junior",
    "jr": "junior",
    "pleno": "pleno",
    "plena": "pleno",
    "pl": "pleno",
    "senior": "senior",
    "sr": "senior",
}

_TIPOS = {
    "admissao": "admissao",
    "contratacao": "admissao",
    "desligamento": "desligamento",
    "demissao": "desligamento",
}


def normalizar(texto: str | None) -> str:
    """Sem acentos, em minúsculas, com hífens e espaços colapsados num espaço."""
    decomposto = unicodedata.normalize("NFKD", (texto or "").casefold())
    sem_acento = "".join(c for c in decomposto if not unicodedata.combining(c))
    return _SEPARADORES.sub(" ", sem_acento).strip()


def limpar_time(texto: str) -> str:
    """Tira prefixos como "time de" e "equipe do", mantendo o nome citado."""
    return _PREFIXO_TIME.sub("", texto.strip()).strip()


def resolver_nivel(valor: str | None, niveis: Iterable[str]) -> str | None:
    canonico = _NIVEIS.get(normalizar(valor))
    return canonico if canonico in set(niveis) else None


def resolver_cargo(valor: str | None, cargos: Iterable[Mapping[str, str]]) -> str | None:
    """Id do cargo pelo id ou pelo nome, aceitando flexão feminina e nível no fim."""
    palavras = [_FLEXOES.get(p, p) for p in normalizar(valor).split()]
    while palavras and palavras[-1] in _NIVEIS:
        palavras.pop()
    procurado = " ".join(palavras)
    if not procurado:
        return None
    for cargo in cargos:
        if procurado in (normalizar(cargo["id"]), normalizar(cargo["nome"])):
            return cargo["id"]
    return None


def resolver_tipo(valor: str | None) -> str | None:
    return _TIPOS.get(normalizar(valor))


def pessoa_valida(nome: str | None) -> bool:
    """O e-mail usa o primeiro e o último nome: são precisos pelo menos dois."""
    return len((nome or "").split()) >= 2
