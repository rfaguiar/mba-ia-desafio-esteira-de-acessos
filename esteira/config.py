"""Configuração da esteira: único módulo que lê variáveis de ambiente.

Os valores vêm do ambiente do processo e, para o que não estiver nele, do
arquivo `.env` da raiz (ou do arquivo indicado em `ESTEIRA_ENV_FILE`). O
ambiente do processo sempre prevalece e valor vazio conta como ausente.
"""

import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import dotenv_values

PADRAO_SISTEMAS_URL = "http://localhost:8100"
PADRAO_DIRETORIO_URL = "http://localhost:8765/mcp"
PADRAO_BANCO = "var/esteira.db"


class ConfigInvalida(Exception):
    """Configuração obrigatória ausente ou inválida."""


@dataclass(frozen=True)
class Config:
    google_api_key: str
    modelo_agente: str
    nimbus_sistemas_url: str
    nimbus_diretorio_url: str
    caminho_banco: Path


def _ler_arquivo_env() -> dict[str, str | None]:
    arquivo = os.environ.get("ESTEIRA_ENV_FILE") or ".env"
    caminho = Path(arquivo)
    if not caminho.is_file():
        return {}
    return dotenv_values(caminho)


def carregar_config() -> Config:
    """Monta a `Config`; lança `ConfigInvalida` citando a variável obrigatória ausente."""
    do_arquivo = _ler_arquivo_env()

    def ler(nome: str) -> str | None:
        valor = os.environ[nome] if nome in os.environ else do_arquivo.get(nome)
        valor = (valor or "").strip()
        return valor or None

    def obrigatoria(nome: str) -> str:
        valor = ler(nome)
        if valor is None:
            raise ConfigInvalida(f"Variável obrigatória ausente: {nome}")
        return valor

    return Config(
        google_api_key=obrigatoria("GOOGLE_API_KEY"),
        modelo_agente=obrigatoria("MODELO_AGENTE"),
        nimbus_sistemas_url=ler("NIMBUS_SISTEMAS_URL") or PADRAO_SISTEMAS_URL,
        nimbus_diretorio_url=ler("NIMBUS_DIRETORIO_URL") or PADRAO_DIRETORIO_URL,
        caminho_banco=Path(ler("ESTEIRA_DB") or PADRAO_BANCO).resolve(),
    )


def aplicar_credenciais_gemini(config: Config) -> None:
    """Expõe a chave do AI Studio ao SDK `google-genai`, que lê o ambiente do processo.

    Não sobrescreve o que já estiver definido no ambiente.
    """
    os.environ.setdefault("GOOGLE_API_KEY", config.google_api_key)
    os.environ.setdefault("GOOGLE_GENAI_USE_VERTEXAI", "FALSE")
