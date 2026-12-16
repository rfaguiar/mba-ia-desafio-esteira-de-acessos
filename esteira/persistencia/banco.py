"""Conexão e schema do arquivo SQLite da esteira (pedidos e trilha)."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

VERSAO_SCHEMA = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS pedidos (
    pedido_id     TEXT PRIMARY KEY,
    texto         TEXT NOT NULL,
    situacao      TEXT NOT NULL
                  CHECK (situacao IN ('aguardando_resposta','concluido','falhou')),
    pendencia     TEXT,
    pedido        TEXT NOT NULL,
    acessos       TEXT NOT NULL,
    criado_em     TEXT NOT NULL,
    atualizado_em TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS trilha (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    pedido_id TEXT NOT NULL REFERENCES pedidos(pedido_id),
    horario   TEXT NOT NULL,
    etapa     TEXT NOT NULL,
    detalhe   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_trilha_pedido ON trilha(pedido_id, id);
"""


class BancoIndisponivel(Exception):
    """O arquivo SQLite não pôde ser criado ou aberto."""

    def __init__(self, caminho: Path, erro: Exception | str):
        self.caminho = caminho
        self.erro = erro
        super().__init__(f"Não foi possível criar o banco em {caminho}: {erro}")


def agora_utc() -> str:
    """Horário atual em ISO-8601 UTC com microssegundos."""
    return datetime.now(UTC).isoformat(timespec="microseconds")


def agora_local() -> str:
    """Horário atual em ISO-8601 no fuso local, com milissegundos e offset."""
    return datetime.now().astimezone().isoformat(timespec="milliseconds")


def conectar(caminho: Path) -> sqlite3.Connection:
    """Conexão com espera de bloqueio, chaves estrangeiras e linhas acessíveis por nome."""
    conexao = sqlite3.connect(caminho, timeout=5.0)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA busy_timeout = 5000")
    conexao.execute("PRAGMA foreign_keys = ON")
    return conexao


@contextmanager
def transacao(caminho: Path) -> Iterator[sqlite3.Connection]:
    """Conexão curta: confirma ao sair sem erro, desfaz em erro e sempre fecha."""
    with closing(conectar(caminho)) as conexao, conexao:
        yield conexao


def preparar_banco(caminho: Path) -> None:
    """Cria a pasta, ativa WAL e cria as tabelas; pode ser chamado várias vezes."""
    caminho = Path(caminho)
    try:
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with transacao(caminho) as conexao:
            conexao.execute("PRAGMA journal_mode = WAL")
            conexao.executescript(SCHEMA)
            conexao.execute(f"PRAGMA user_version = {VERSAO_SCHEMA}")
    except (OSError, sqlite3.Error) as erro:
        raise BancoIndisponivel(caminho, erro) from erro
