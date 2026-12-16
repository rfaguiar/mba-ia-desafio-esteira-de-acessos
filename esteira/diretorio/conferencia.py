"""Conferência do pedido extraído no diretório: o código decide o que é válido.

O modelo só extrai. Aqui cada campo é normalizado e conferido pelo MCP; o que
falta ou não existe vira uma `Falta`, e todas entram numa única mensagem ao RH.
Nada é chutado: valor que não casa com o diretório nunca segue adiante.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from esteira.diretorio.cliente import Diretorio
from esteira.diretorio.normalizacao import (
    limpar_time,
    pessoa_valida,
    resolver_cargo,
    resolver_nivel,
    resolver_tipo,
)

CAMPOS = ("tipo", "pessoa", "time", "cargo", "nivel")


@dataclass(frozen=True)
class Falta:
    campo: str
    citado: str | None = None


@dataclass
class Conferencia:
    pedido: dict[str, str | None]
    faltantes: list[Falta] = field(default_factory=list)
    gestor: dict[str, str] | None = None
    email: str | None = None
    mensagem: str = ""

    @property
    def completo(self) -> bool:
        return not self.faltantes


def _fundir(extraido: Mapping[str, Any], anterior: Mapping[str, Any] | None) -> dict[str, Any]:
    """Campo que veio `null` mantém o valor já validado numa rodada anterior."""
    anterior = anterior or {}
    return {campo: extraido.get(campo) or anterior.get(campo) for campo in CAMPOS}


async def conferir_pedido(
    extraido: Mapping[str, Any],
    anterior: Mapping[str, Any] | None,
    diretorio: Diretorio,
    catalogo: Mapping[str, Any] | None = None,
) -> Conferencia:
    """Confere o pedido extraído (fundido com o `anterior`) no diretório.

    `catalogo` (`{"times": [{id, nome}], ...}`) evita listar os times de novo
    só para montar a mensagem. `DiretorioIndisponivel` sobe para quem chamou.
    """
    valores = _fundir(extraido, anterior)
    pedido: dict[str, str | None] = dict.fromkeys(CAMPOS)
    faltantes: list[Falta] = []
    conferencia = Conferencia(pedido=pedido, faltantes=faltantes)

    tipo = resolver_tipo(valores["tipo"])
    pedido["tipo"] = tipo
    if tipo is None:
        faltantes.append(Falta("tipo", valores["tipo"]))

    pessoa = valores["pessoa"]
    if not pessoa_valida(pessoa):
        faltantes.append(Falta("pessoa", pessoa or None))
    elif tipo == "desligamento":
        colaborador = await diretorio.consultar_colaborador(pessoa)
        if colaborador.get("encontrado"):
            pedido["pessoa"] = colaborador.get("nome") or pessoa
            conferencia.email = colaborador.get("email")
        else:
            faltantes.append(Falta("pessoa", pessoa))
    else:
        pedido["pessoa"] = pessoa.strip()

    cargos: list[dict[str, str]] = []
    niveis: list[str] = []
    if tipo != "desligamento":
        cargos, niveis = await _conferir_admissao(valores, conferencia, diretorio, tipo)

    if faltantes:
        times = await _nomes_dos_times(faltantes, diretorio, catalogo)
        conferencia.mensagem = montar_mensagem(
            faltantes,
            pedido["pessoa"],
            times,
            cargos_disponiveis=[cargo["nome"] for cargo in cargos],
            niveis_disponiveis=niveis,
        )
    return conferencia


async def _conferir_admissao(
    valores: Mapping[str, Any], conferencia: Conferencia, diretorio: Diretorio, tipo: str | None
) -> tuple[list[dict[str, str]], list[str]]:
    """Time, cargo e nível. Sem `tipo` conhecido, só confere o que foi citado."""
    exigir = tipo == "admissao"
    pedido, faltantes = conferencia.pedido, conferencia.faltantes

    citado_time = valores["time"]
    if citado_time:
        time = await diretorio.consultar_time(limpar_time(citado_time))
        if time.get("encontrado"):
            pedido["time"] = time["id"]
            gestor = time.get("gestor") or {}
            conferencia.gestor = {"nome": gestor.get("nome"), "email": gestor.get("email")}
        else:
            faltantes.append(Falta("time", citado_time))
    elif exigir:
        faltantes.append(Falta("time"))

    catalogo = await diretorio.listar_cargos()
    cargos, niveis = catalogo.get("cargos", []), catalogo.get("niveis", [])
    for campo, resolver, opcoes in (
        ("cargo", resolver_cargo, cargos),
        ("nivel", resolver_nivel, niveis),
    ):
        citado = valores[campo]
        valor = resolver(citado, opcoes) if citado else None
        pedido[campo] = valor
        if valor is None and (citado or exigir):
            faltantes.append(Falta(campo, citado or None))
    return cargos, niveis


async def _nomes_dos_times(
    faltantes: Sequence[Falta], diretorio: Diretorio, catalogo: Mapping[str, Any] | None
) -> list[str]:
    if not any(falta.campo == "time" for falta in faltantes):
        return []
    times = (catalogo or {}).get("times")
    if not times:
        times = (await diretorio.listar_times()).get("times", [])
    return [time["nome"] for time in times]


def _lista(nomes: Sequence[str]) -> str:
    return ", ".join(nomes)


def montar_mensagem(
    faltantes: Sequence[Falta],
    pessoa: str | None,
    times_disponiveis: Sequence[str],
    *,
    cargos_disponiveis: Sequence[str] = (),
    niveis_disponiveis: Sequence[str] = (),
) -> str:
    """Uma única pergunta ao RH, cobrindo todos os dados em falta ou inexistentes."""
    de_quem = f"de {pessoa}" if pessoa else "da pessoa"
    frases: list[str] = []
    for falta in faltantes:
        citado = f'"{falta.citado}"' if falta.citado else None
        if falta.campo == "tipo":
            if citado:
                frases.append(f"Não entendi o tipo do pedido ({citado}).")
            frases.append("O pedido é de admissão ou de desligamento?")
        elif falta.campo == "pessoa":
            if citado and pessoa_valida(falta.citado):
                frases.append(
                    f"Não encontrei {citado} no diretório. "
                    "Qual é o nome completo ou o e-mail da pessoa?"
                )
            else:
                frases.append("Qual é o nome completo (nome e sobrenome) da pessoa?")
        elif falta.campo == "time":
            if citado:
                frases.append(f"O time {citado} não existe no diretório.")
            frases.append(
                f"Qual é o time {de_quem}? Times disponíveis: {_lista(times_disponiveis)}."
            )
        elif falta.campo == "cargo":
            if citado:
                frases.append(f"O cargo {citado} não existe no diretório.")
            frases.append(
                f"Qual é o cargo {de_quem}? Cargos disponíveis: {_lista(cargos_disponiveis)}."
            )
        elif falta.campo == "nivel":
            if citado:
                frases.append(f"O nível {citado} não existe no diretório.")
            frases.append(
                f"Qual é o nível {de_quem}? Níveis disponíveis: {_lista(niveis_disponiveis)}."
            )
    return " ".join(frases)
