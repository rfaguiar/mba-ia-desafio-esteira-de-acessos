"""Trilha de auditoria: etapas do pedido em ordem de gravação, com horário local."""

import json
from pathlib import Path
from typing import Any

from esteira.persistencia.banco import agora_local, transacao


def registrar_etapa(caminho: Path, pedido_id: str, etapa: str, detalhe: dict[str, Any]) -> None:
    """Grava a etapa com o horário tomado já com o bloqueio de escrita.

    Assim a ordem do `id` e a do `horario` coincidem mesmo com gravações
    concorrentes (ramos paralelos do workflow).
    """
    with transacao(caminho) as conexao:
        conexao.execute("BEGIN IMMEDIATE")
        conexao.execute(
            "INSERT INTO trilha (pedido_id, horario, etapa, detalhe) VALUES (?, ?, ?, ?)",
            (pedido_id, agora_local(), etapa, json.dumps(detalhe, ensure_ascii=False, default=str)),
        )


def listar_trilha(caminho: Path, pedido_id: str) -> list[dict[str, Any]]:
    with transacao(caminho) as conexao:
        linhas = conexao.execute(
            "SELECT horario, etapa, detalhe FROM trilha WHERE pedido_id = ? ORDER BY id",
            (pedido_id,),
        ).fetchall()
    return [
        {
            "horario": linha["horario"],
            "etapa": linha["etapa"],
            "detalhe": json.loads(linha["detalhe"]),
        }
        for linha in linhas
    ]
