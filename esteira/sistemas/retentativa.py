"""Política de retentativa comum aos quatro sistemas (Garantia 3, "uma vez só").

- `503` ou conexão recusada: nada foi feito → espera e repete.
- `504`, timeout ou erro de leitura: resultado desconhecido → espera e
  **consulta** antes de qualquer nova escrita; se o efeito já existe, encerra
  sem escrever de novo.
- Status fora do esperado: falha na hora, sem repetir.
- Backoff exponencial `min(base·2^(n−1), teto)`, sem jitter; o limite conta
  todas as tentativas registradas (consultas e escritas).

Nenhuma falha de sistema vira exceção: a operação devolve um `Desfecho`.
"""

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field

import httpx

from esteira.sistemas.modelos import (
    Decisao,
    Desfecho,
    Erro,
    Resultado,
    Sistema,
    Tentativa,
    agora_iso,
)

logger = logging.getLogger(__name__)

Requisitar = Callable[[], Awaitable[httpx.Response]]
AoTentar = Callable[[Tentativa], Awaitable[None]]


class ConsultaFalhou(Exception):
    """Uma consulta não respondeu `200` dentro do limite de tentativas."""


@dataclass(frozen=True)
class PoliticaRetentativa:
    max_tentativas: int = 30
    base_s: float = 0.2
    teto_s: float = 2.0
    timeout_s: float = 30.0
    dormir: Callable[[float], Awaitable[None]] = field(default=asyncio.sleep, repr=False)

    def espera(self, falhas: int) -> float:
        """Espera depois da `falhas`-ésima iteração sem conclusão (1, 2, ...)."""
        return min(self.base_s * 2 ** (falhas - 1), self.teto_s)


@dataclass(frozen=True)
class Passo:
    """Como uma operação escreve, interpreta a resposta e reconcilia pela consulta.

    `interpretar` devolve o resultado de sucesso para o status recebido, ou
    `None` se o status é inesperado (`503` e `504` são tratados antes).
    `efeito_feito` diz, pela resposta da consulta, se a escrita já tem efeito.
    Com `consultar_antes`, toda escrita é precedida de uma consulta; efeito já
    presente antes de qualquer resultado desconhecido é `ja_existia`.
    """

    escrita: str
    escrever: Requisitar
    interpretar: Callable[[httpx.Response], Resultado | None]
    consulta: str
    consultar: Requisitar
    efeito_feito: Callable[[httpx.Response], bool]
    resultado_do_efeito: Resultado = "criado"
    consultar_antes: bool = False


@dataclass(frozen=True)
class _Chamada:
    resposta: httpx.Response | None
    erro: Erro | None
    inicio: str
    fim: str

    @property
    def status(self) -> int | None:
        return self.resposta.status_code if self.resposta is not None else None


async def _chamar(requisitar: Requisitar) -> _Chamada:
    inicio = agora_iso()
    resposta: httpx.Response | None = None
    erro: Erro | None = None
    try:
        resposta = await requisitar()
    except httpx.TimeoutException:
        erro = "timeout"
    except httpx.ConnectError:
        erro = "conexao"
    except httpx.TransportError:
        erro = "leitura"
    return _Chamada(resposta, erro, inicio, agora_iso())


def _classificar_escrita(chamada: _Chamada, passo: Passo) -> tuple[Decisao, Resultado | None]:
    if chamada.erro == "conexao" or chamada.status == 503:
        return "repetir", None
    if chamada.erro is not None or chamada.status == 504:
        return "reconciliar", None
    resultado = passo.interpretar(chamada.resposta)
    return ("sucesso", resultado) if resultado is not None else ("falhar", None)


async def _avisar(ao_tentar: AoTentar | None, tentativa: Tentativa) -> None:
    if ao_tentar is None:
        return
    try:
        await ao_tentar(tentativa)
    except Exception:
        logger.exception("erro no callback ao_tentar (tentativa %s ignorada)", tentativa.numero)


class _Registro:
    """Acumula as tentativas de uma operação e avisa o callback de cada uma."""

    def __init__(self, sistema: Sistema, recurso: str, ao_tentar: AoTentar | None) -> None:
        self.sistema = sistema
        self.recurso = recurso
        self.ao_tentar = ao_tentar
        self.tentativas: list[Tentativa] = []

    async def anotar(self, operacao: str, chamada: _Chamada, decisao: Decisao) -> None:
        tentativa = Tentativa(
            sistema=self.sistema,
            operacao=operacao,
            recurso=self.recurso,
            numero=len(self.tentativas) + 1,
            status=chamada.status,
            erro=chamada.erro,
            inicio=chamada.inicio,
            fim=chamada.fim,
            decisao=decisao,
        )
        self.tentativas.append(tentativa)
        await _avisar(self.ao_tentar, tentativa)

    def desfecho(self, resultado: Resultado, motivo: str | None = None) -> Desfecho:
        return Desfecho(self.sistema, self.recurso, resultado, tuple(self.tentativas), motivo)


async def executar_com_retentativa(
    sistema: Sistema,
    recurso: str,
    passo: Passo,
    politica: PoliticaRetentativa,
    ao_tentar: AoTentar | None = None,
) -> Desfecho:
    """Executa a escrita até concluir, sem nunca repetir um efeito já feito."""
    registro = _Registro(sistema, recurso, ao_tentar)
    consultar = passo.consultar_antes
    desconhecido = False
    falhas = 0

    while len(registro.tentativas) < politica.max_tentativas:
        if consultar:
            chamada = await _chamar(passo.consultar)
            ok = chamada.status == 200
            await registro.anotar(passo.consulta, chamada, "consulta" if ok else "repetir")
            if ok:
                if passo.efeito_feito(chamada.resposta):
                    return registro.desfecho(
                        passo.resultado_do_efeito if desconhecido else "ja_existia"
                    )
                consultar = False
                continue
        else:
            chamada = await _chamar(passo.escrever)
            decisao, resultado = _classificar_escrita(chamada, passo)
            await registro.anotar(passo.escrita, chamada, decisao)
            if resultado is not None:
                return registro.desfecho(resultado)
            if decisao == "falhar":
                motivo = (
                    f"status inesperado {chamada.status} em {sistema}/{recurso}: "
                    f"{chamada.resposta.text}"
                )
                return registro.desfecho("falhou", motivo)
            desconhecido = desconhecido or decisao == "reconciliar"
            consultar = passo.consultar_antes or decisao == "reconciliar"

        falhas += 1
        if len(registro.tentativas) < politica.max_tentativas:
            await politica.dormir(politica.espera(falhas))

    return registro.desfecho("falhou", f"limite de tentativas esgotado em {sistema}/{recurso}")


async def consultar_com_retentativa(
    sistema: Sistema,
    operacao: str,
    recurso: str,
    requisitar: Requisitar,
    politica: PoliticaRetentativa,
    ao_tentar: AoTentar | None = None,
) -> httpx.Response:
    """Repete a consulta até `200`; esgotado o limite, lança `ConsultaFalhou`."""
    registro = _Registro(sistema, recurso, ao_tentar)
    for falhas in range(1, politica.max_tentativas + 1):
        chamada = await _chamar(requisitar)
        if chamada.status == 200:
            await registro.anotar(operacao, chamada, "consulta")
            return chamada.resposta
        await registro.anotar(operacao, chamada, "repetir")
        if falhas < politica.max_tentativas:
            await politica.dormir(politica.espera(falhas))
    raise ConsultaFalhou(f"limite de tentativas esgotado em {sistema}/{recurso}")


class ClienteBase:
    """Base dos clientes: guarda o `httpx.AsyncClient` e a política comum."""

    sistema: Sistema

    def __init__(self, http: httpx.AsyncClient, politica: PoliticaRetentativa) -> None:
        self.http = http
        self.politica = politica

    async def _executar(self, recurso: str, passo: Passo, ao_tentar: AoTentar | None) -> Desfecho:
        return await executar_com_retentativa(
            self.sistema, recurso, passo, self.politica, ao_tentar
        )

    async def _consultar(
        self, operacao: str, recurso: str, requisitar: Requisitar, ao_tentar: AoTentar | None
    ) -> httpx.Response:
        return await consultar_com_retentativa(
            self.sistema, operacao, recurso, requisitar, self.politica, ao_tentar
        )
