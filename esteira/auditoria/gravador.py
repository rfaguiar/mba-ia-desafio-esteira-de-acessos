"""Ponto único de gravação da trilha de auditoria.

A gravação nunca interrompe o pedido: se o banco falhar, o erro vai para o log
`esteira.auditoria` e quem chamou segue normalmente.

Nós que rodam em paralelo no workflow usam `registrar_async`: a escrita vai
para uma thread, e o loop do asyncio segue livre para o `DatabaseSessionService`
(aiosqlite, mesmo arquivo) concluir a transação que segura o bloqueio de
escrita. Gravar de forma síncrona ali bloquearia o loop até o `busy_timeout`,
e a etapa se perderia com `database is locked`.
"""

import asyncio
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

    async def registrar_async(
        self, pedido_id: str, etapa: Etapa, detalhe: dict[str, Any] | None = None
    ) -> None:
        await asyncio.to_thread(self.registrar, pedido_id, etapa, detalhe)

    def listar(self, pedido_id: str) -> list[dict[str, Any]]:
        return listar_trilha(self.caminho_banco, pedido_id)
