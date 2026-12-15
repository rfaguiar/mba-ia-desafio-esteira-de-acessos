"""Tipos em memória das chamadas aos sistemas da Nimbus.

`Tentativa` registra cada chamada (escrita ou consulta) com status ou erro,
horários e a decisão tomada; `Desfecho` é o resultado final de uma operação,
com todas as tentativas. A gravação na trilha é de quem orquestra (F06/F07).
"""

from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, Literal

Sistema = Literal["email", "github", "chat", "nuvem"]
Resultado = Literal["criado", "ja_existia", "removido", "nao_encontrado", "falhou"]
Decisao = Literal["sucesso", "repetir", "reconciliar", "consulta", "falhar"]
Erro = Literal["timeout", "conexao", "leitura"]


def agora_iso() -> str:
    """Horário local em ISO 8601 com fuso e milissegundos."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


@dataclass(frozen=True)
class Tentativa:
    sistema: Sistema
    operacao: str
    recurso: str
    numero: int
    status: int | None
    erro: Erro | None
    inicio: str
    fim: str
    decisao: Decisao

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Desfecho:
    sistema: Sistema
    recurso: str
    resultado: Resultado
    tentativas: tuple[Tentativa, ...]
    motivo: str | None = None

    @property
    def sucesso(self) -> bool:
        return self.resultado != "falhou"

    def as_dict(self) -> dict[str, Any]:
        return {
            "sistema": self.sistema,
            "recurso": self.recurso,
            "resultado": self.resultado,
            "motivo": self.motivo,
            "tentativas": [t.as_dict() for t in self.tentativas],
        }
