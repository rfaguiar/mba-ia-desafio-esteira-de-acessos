"""Fixtures compartilhadas dos testes da solução."""

import pytest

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
