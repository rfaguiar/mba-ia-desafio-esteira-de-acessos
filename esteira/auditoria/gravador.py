"""Ponto único de gravação da trilha de auditoria.

A gravação nunca interrompe o pedido: se o banco falhar, o erro vai para o log
`esteira.auditoria` e quem chamou segue normalmente.
"""

import logging
from pathlib import Path
from typing import Any

from esteira.auditoria.etapas import Etapa
from esteira.persistencia import listar_trilha, registrar_etapa

logger = logging.getLogger("esteira.auditoria")


class GravadorTrilha:
    def __init__(self, caminho_banco: Path):
        self.caminho_banco = Path(caminho_banco)

    def registrar(
        self, pedido_id: str, etapa: Etapa, detalhe: dict[str, Any] | None = None
    ) -> None:
        try:
            registrar_etapa(self.caminho_banco, pedido_id, str(etapa), detalhe or {})
        except Exception:
            logger.exception(
                "falha ao gravar a trilha: pedido_id=%s etapa=%s", pedido_id, str(etapa)
            )

    def listar(self, pedido_id: str) -> list[dict[str, Any]]:
        return listar_trilha(self.caminho_banco, pedido_id)
