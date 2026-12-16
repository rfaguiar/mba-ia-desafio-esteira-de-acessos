"""Mapeamento das exceções do domínio para os erros do contrato (sempre com corpo JSON)."""

import logging

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from esteira.workflow.executor import PedidoNaoEncontrado, PendenciaInexistente, RespostaInvalida

logger = logging.getLogger(__name__)

DETALHE_404 = "pedido não encontrado"
DETALHE_409 = "não existe pendência com esse id nesse pedido"
DETALHE_422 = 'resposta inválida: informe {"texto": "..."} ou {"aprovado": true|false}'
DETALHE_500 = "erro interno"


async def _pedido_nao_encontrado(request: Request, erro: Exception) -> JSONResponse:
    return JSONResponse(status_code=404, content={"detail": DETALHE_404})


async def _pendencia_inexistente(request: Request, erro: Exception) -> JSONResponse:
    return JSONResponse(status_code=409, content={"detail": DETALHE_409})


async def _resposta_invalida(request: Request, erro: Exception) -> JSONResponse:
    return JSONResponse(status_code=422, content={"detail": DETALHE_422})


async def _erro_interno(request: Request, erro: Exception) -> JSONResponse:
    logger.exception("erro interno em %s %s", request.method, request.url.path, exc_info=erro)
    return JSONResponse(status_code=500, content={"detail": DETALHE_500})


def registrar_handlers(app: FastAPI) -> None:
    app.add_exception_handler(PedidoNaoEncontrado, _pedido_nao_encontrado)
    app.add_exception_handler(PendenciaInexistente, _pendencia_inexistente)
    app.add_exception_handler(RespostaInvalida, _resposta_invalida)
    app.add_exception_handler(Exception, _erro_interno)
