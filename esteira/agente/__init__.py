"""Agente extrator do pedido (a única chamada ao modelo na esteira)."""

from esteira.agente.extrator import PedidoExtraido, criar_extrator, instrucao, montar_prompt

__all__ = ["PedidoExtraido", "criar_extrator", "instrucao", "montar_prompt"]
