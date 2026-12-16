"""Conferência do README da entrega: seções pedidas e referências da seção Garantias.

Formato esperado de cada garantia (seção `## Garantias`)::

    ### Garantia N — <título>
    **Onde:** [<caminho>](<caminho>), função `<nome>`
    ```python
    <trecho copiado do arquivo; uma linha `...` marca um corte>
    ```
    **Por que não depende do modelo:** <motivo>

Uma garantia pode ter mais de um par Onde e trecho. Nada aqui importa nem executa
o código citado: o arquivo é lido como texto.
"""

import re
from dataclasses import dataclass, field
from pathlib import Path

SECOES_EXIGIDAS = ("Arquitetura", "Garantias", "Como rodar", "Limitações do ADK")
TOTAL_GARANTIAS = 5
PORQUE = "**Por que não depende do modelo:**"
CORTE = "..."

_GARANTIA = re.compile(r"^###\s+Garantia\s+(\d+)\b")
_ONDE = re.compile(r"^\*\*Onde:\*\*\s*\[[^\]]*\]\(([^)]+)\),\s*função\s+`([^`]+)`")
_CERCA = re.compile(r"^\s*(```|~~~)")


@dataclass
class Referencia:
    caminho: str
    funcao: str
    trecho: str = ""


@dataclass
class Garantia:
    numero: int
    titulo: str
    referencias: list[Referencia] = field(default_factory=list)
    tem_porque: bool = False


def _linhas_fora_de_codigo(texto: str):
    """Gera `(linha, dentro_de_bloco)` marcando as linhas dentro de cercas de código."""
    dentro = False
    for linha in texto.splitlines():
        if _CERCA.match(linha):
            dentro = not dentro
            yield linha, True
            continue
        yield linha, dentro


def secoes(texto: str) -> dict[str, str]:
    """As seções de nível 2 (`## `) e o corpo de cada uma, ignorando blocos de código."""
    resultado: dict[str, list[str]] = {}
    atual: list[str] | None = None
    for linha, em_codigo in _linhas_fora_de_codigo(texto):
        if not em_codigo and linha.startswith("## "):
            atual = resultado.setdefault(linha[3:].strip(), [])
            continue
        if atual is not None:
            atual.append(linha)
    return {titulo: "\n".join(corpo) for titulo, corpo in resultado.items()}


def referencias_de_garantias(texto: str) -> list[Garantia]:
    """As garantias da seção `## Garantias`, com as referências Onde + trecho."""
    garantias: list[Garantia] = []
    pendente: Referencia | None = None
    bloco: list[str] | None = None
    for linha in secoes(texto).get("Garantias", "").splitlines():
        if bloco is not None:
            if _CERCA.match(linha):
                if pendente is not None:
                    pendente.trecho = "\n".join(bloco)
                    pendente = None
                bloco = None
            else:
                bloco.append(linha)
            continue
        if _CERCA.match(linha):
            bloco = []
            continue
        if cabecalho := _GARANTIA.match(linha):
            titulo = linha.split("—", 1)[-1].strip()
            garantias.append(Garantia(int(cabecalho.group(1)), titulo))
            pendente = None
            continue
        if not garantias:
            continue
        if onde := _ONDE.match(linha.strip()):
            pendente = Referencia(onde.group(1).strip(), onde.group(2).strip())
            garantias[-1].referencias.append(pendente)
        elif linha.strip().startswith(PORQUE):
            garantias[-1].tem_porque = True
    return garantias


def funcao_definida(codigo: str, nome: str) -> bool:
    """`def nome(`, `async def nome(` (inclusive aninhada) ou `class nome`."""
    padrao = rf"^\s*(?:(?:async\s+)?def\s+{re.escape(nome)}\s*\(|class\s+{re.escape(nome)}\b)"
    return re.search(padrao, codigo, re.MULTILINE) is not None


def _nao_vazias(texto: str) -> list[str]:
    return [linha.strip() for linha in texto.splitlines() if linha.strip()]


def _posicao(linhas: list[str], parte: list[str], inicio: int) -> int:
    """Primeiro índice ≥ `inicio` em que `parte` aparece contígua em `linhas`, ou -1."""
    for i in range(inicio, len(linhas) - len(parte) + 1):
        if linhas[i : i + len(parte)] == parte:
            return i
    return -1


def trecho_presente(codigo: str, trecho: str) -> bool:
    """As linhas não vazias do trecho aparecem no código, contíguas e na ordem.

    Espaços nas pontas e linhas vazias são desconsiderados; uma linha `...` quebra
    a contiguidade (as partes só precisam aparecer em ordem).
    """
    partes: list[list[str]] = [[]]
    for linha in _nao_vazias(trecho):
        if linha == CORTE:
            partes.append([])
        else:
            partes[-1].append(linha)
    partes = [p for p in partes if p]
    if not partes:
        return False
    linhas = _nao_vazias(codigo)
    inicio = 0
    for parte in partes:
        achou = _posicao(linhas, parte, inicio)
        if achou < 0:
            return False
        inicio = achou + len(parte)
    return True


def _problemas_da_referencia(numero: int, ref: Referencia, raiz: Path) -> list[str]:
    arquivo = raiz / ref.caminho
    if not arquivo.is_file():
        return [f"Garantia {numero}: arquivo inexistente {ref.caminho}"]
    codigo = arquivo.read_text(encoding="utf-8")
    problemas = []
    if not funcao_definida(codigo, ref.funcao):
        problemas.append(f"Garantia {numero}: função {ref.funcao} não definida em {ref.caminho}")
    if not ref.trecho.strip():
        problemas.append(f"Garantia {numero}: referência a {ref.caminho} sem trecho de código")
    elif not trecho_presente(codigo, ref.trecho):
        problemas.append(f"Garantia {numero}: trecho não encontrado em {ref.caminho}")
    return problemas


def conferir_readme(texto: str, raiz: Path) -> list[str]:
    """Os problemas do README; lista vazia quando ele está no formato da entrega."""
    problemas = []
    titulos = secoes(texto)
    problemas += [f"falta a seção ## {s}" for s in SECOES_EXIGIDAS if s not in titulos]
    if "DESAFIO.md" not in texto:
        problemas.append("falta o link para DESAFIO.md")
    garantias = referencias_de_garantias(texto)
    numeros = sorted(g.numero for g in garantias)
    if numeros != list(range(1, TOTAL_GARANTIAS + 1)):
        problemas.append(
            f"a seção Garantias deve ter as garantias de 1 a {TOTAL_GARANTIAS}; tem {numeros}"
        )
    for garantia in garantias:
        if not garantia.referencias:
            problemas.append(f"Garantia {garantia.numero}: nenhuma referência **Onde:**")
        if not garantia.tem_porque:
            problemas.append(f"Garantia {garantia.numero}: falta o parágrafo {PORQUE.strip('*:')}")
        for ref in garantia.referencias:
            problemas += _problemas_da_referencia(garantia.numero, ref, Path(raiz))
    return problemas
