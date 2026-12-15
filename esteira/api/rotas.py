"""As quatro rotas do contrato (DESAFIO.md). Não renomear caminhos nem status."""

from uuid import uuid4

from fastapi import APIRouter, Request, status

from esteira.api.schemas import ItemTrilha, NovaResposta, NovoPedido, RespostaPedido
from esteira.workflow.executor import ServicoPedidos

router = APIRouter()


def _servico(request: Request) -> ServicoPedidos:
    return request.app.state.servico


@router.post("/pedidos", status_code=status.HTTP_201_CREATED, response_model=RespostaPedido)
async def abrir_pedido(corpo: NovoPedido, request: Request) -> RespostaPedido:
    registro = await _servico(request).executar_pedido(uuid4().hex, corpo.texto)
    return RespostaPedido.do_registro(registro)


@router.post("/pedidos/{pedido_id}/respostas", response_model=RespostaPedido)
async def responder_pendencia(
    pedido_id: str, corpo: NovaResposta, request: Request
) -> RespostaPedido:
    registro = await _servico(request).responder(pedido_id, corpo.pendencia_id, corpo.resposta)
    return RespostaPedido.do_registro(registro)


@router.get("/pedidos/{pedido_id}", response_model=RespostaPedido)
async def consultar_pedido(pedido_id: str, request: Request) -> RespostaPedido:
    return RespostaPedido.do_registro(_servico(request).consultar(pedido_id))


@router.get("/pedidos/{pedido_id}/trilha", response_model=list[ItemTrilha])
async def consultar_trilha(pedido_id: str, request: Request) -> list[dict]:
    return _servico(request).trilha(pedido_id)
