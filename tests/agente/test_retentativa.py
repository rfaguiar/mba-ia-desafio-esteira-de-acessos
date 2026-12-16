"""Espera entre tentativas do extrator para falhas passageiras do Gemini (sem rede)."""

import httpx
import pytest
from google.genai import errors

from esteira.agente.retentativa import PoliticaModelo, dica_de_espera, transitoria


def _erro_api(classe, codigo: int, status: str, mensagem: str = "", detalhes=()):
    corpo = {"error": {"code": codigo, "status": status, "message": mensagem}}
    if detalhes:
        corpo["error"]["details"] = list(detalhes)
    return classe(codigo, corpo)


def _retry_info(atraso: str) -> dict:
    return {"@type": "type.googleapis.com/google.rpc.RetryInfo", "retryDelay": atraso}


SOBRECARGA = _erro_api(errors.ServerError, 503, "UNAVAILABLE", "high demand")
COTA_MINUTO = _erro_api(
    errors.ClientError, 429, "RESOURCE_EXHAUSTED", "retry in 12s", [_retry_info("12s")]
)
COTA_DIARIA = _erro_api(
    errors.ClientError,
    429,
    "RESOURCE_EXHAUSTED",
    "Please retry in 15h6m",
    [_retry_info("54360s")],
)


def _sem_jitter(**kwargs) -> PoliticaModelo:
    return PoliticaModelo(sortear=lambda: 1.0, **kwargs)


@pytest.mark.parametrize(
    "erro",
    [
        SOBRECARGA,
        _erro_api(errors.ServerError, 500, "INTERNAL"),
        _erro_api(errors.ServerError, 504, "DEADLINE_EXCEEDED"),
        COTA_MINUTO,
        TimeoutError(),
        httpx.ReadTimeout("lento"),
        httpx.ConnectError("caiu"),
    ],
)
def test_falhas_passageiras(erro):
    assert transitoria(erro)


@pytest.mark.parametrize(
    "erro",
    [
        _erro_api(errors.ClientError, 400, "INVALID_ARGUMENT"),
        _erro_api(errors.ClientError, 403, "PERMISSION_DENIED"),
        RuntimeError("503 UNAVAILABLE"),
        ValueError("saída fora do schema"),
    ],
)
def test_falhas_definitivas(erro):
    assert not transitoria(erro)


def test_dica_de_espera_vem_do_retry_info():
    assert dica_de_espera(COTA_MINUTO) == 12.0
    assert dica_de_espera(COTA_DIARIA) == 54360.0
    assert dica_de_espera(SOBRECARGA) is None
    assert dica_de_espera(TimeoutError()) is None


def test_backoff_exponencial_com_teto():
    politica = _sem_jitter(base_s=2.0, teto_s=10.0, max_esperas=10, espera_total_s=1000.0)

    esperas = [politica.espera(SOBRECARGA, falha, 0.0) for falha in range(1, 6)]

    assert esperas == [2.0, 4.0, 8.0, 10.0, 10.0]


def test_jitter_fica_entre_metade_e_o_valor_cheio():
    menor = PoliticaModelo(base_s=4.0, sortear=lambda: 0.0).espera(SOBRECARGA, 1, 0.0)
    maior = PoliticaModelo(base_s=4.0, sortear=lambda: 1.0).espera(SOBRECARGA, 1, 0.0)

    assert (menor, maior) == (2.0, 4.0)


def test_erro_definitivo_nao_espera():
    politica = _sem_jitter()

    assert politica.espera(ValueError("x"), 1, 0.0) is None
    assert politica.espera(_erro_api(errors.ClientError, 400, "INVALID_ARGUMENT"), 1, 0.0) is None


def test_limite_de_esperas():
    politica = _sem_jitter(max_esperas=2)

    assert politica.espera(SOBRECARGA, 2, 0.0) is not None
    assert politica.espera(SOBRECARGA, 3, 0.0) is None


def test_tempo_total_limita_a_espera():
    politica = _sem_jitter(base_s=8.0, teto_s=30.0, espera_total_s=20.0)

    assert politica.espera(SOBRECARGA, 1, 15.0) == 5.0
    assert politica.espera(SOBRECARGA, 1, 20.0) is None


def test_cota_curta_espera_ao_menos_a_dica():
    politica = _sem_jitter(base_s=2.0)

    assert politica.espera(COTA_MINUTO, 1, 0.0) == 12.0


def test_cota_diaria_nao_cabe_no_tempo_total_e_nao_espera():
    assert _sem_jitter(espera_total_s=120.0).espera(COTA_DIARIA, 1, 0.0) is None
