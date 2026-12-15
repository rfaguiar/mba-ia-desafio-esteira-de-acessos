"""Fixtures compartilhadas dos testes da solução."""

import pytest
from fastapi.testclient import TestClient

from esteira.app import criar_api
from esteira.config import Config

VARIAVEIS = (
    "GOOGLE_API_KEY",
    "MODELO_AGENTE",
    "NIMBUS_SISTEMAS_URL",
    "NIMBUS_DIRETORIO_URL",
    "ESTEIRA_DB",
    "ESTEIRA_ENV_FILE",
)


@pytest.fixture
def ambiente_limpo(monkeypatch, tmp_path):
    """Remove as variáveis da esteira e aponta o .env para um arquivo inexistente."""
    for nome in VARIAVEIS:
        monkeypatch.delenv(nome, raising=False)
    monkeypatch.setenv("ESTEIRA_ENV_FILE", str(tmp_path / "nao-existe.env"))
    return monkeypatch


@pytest.fixture
def config_teste(tmp_path):
    """Configuração falsa com o banco em `tmp_path`; nada chama o Gemini na F01."""
    return Config(
        google_api_key="chave-falsa-de-teste",
        modelo_agente="modelo-falso",
        nimbus_sistemas_url="http://localhost:8100",
        nimbus_diretorio_url="http://localhost:8765/mcp",
        caminho_banco=tmp_path / "var" / "esteira.db",
    )


@pytest.fixture
def cliente(config_teste):
    """API completa (lifespan incluído) sobre o banco de `config_teste`."""
    with TestClient(criar_api(config_teste)) as cliente:
        yield cliente
