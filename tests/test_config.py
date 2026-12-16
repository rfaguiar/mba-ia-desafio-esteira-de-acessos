import os
from pathlib import Path

import pytest

from esteira.config import ConfigInvalida, aplicar_credenciais_gemini, carregar_config


def test_carrega_obrigatorias_e_padroes(ambiente_limpo):
    ambiente_limpo.setenv("GOOGLE_API_KEY", "chave-falsa")
    ambiente_limpo.setenv("MODELO_AGENTE", "modelo-falso")

    config = carregar_config()

    assert config.google_api_key == "chave-falsa"
    assert config.modelo_agente == "modelo-falso"
    assert config.nimbus_sistemas_url == "http://localhost:8100"
    assert config.nimbus_diretorio_url == "http://localhost:8765/mcp"
    assert config.caminho_banco == Path("var/esteira.db").resolve()


def test_falta_google_api_key(ambiente_limpo):
    ambiente_limpo.setenv("MODELO_AGENTE", "modelo-falso")

    with pytest.raises(ConfigInvalida, match="Variável obrigatória ausente: GOOGLE_API_KEY"):
        carregar_config()


def test_falta_modelo_agente(ambiente_limpo):
    ambiente_limpo.setenv("GOOGLE_API_KEY", "chave-falsa")

    with pytest.raises(ConfigInvalida, match="MODELO_AGENTE"):
        carregar_config()


def test_vazio_conta_como_ausente(ambiente_limpo):
    ambiente_limpo.setenv("GOOGLE_API_KEY", "")
    ambiente_limpo.setenv("MODELO_AGENTE", "modelo-falso")

    with pytest.raises(ConfigInvalida, match="GOOGLE_API_KEY"):
        carregar_config()


def test_processo_vence_arquivo(ambiente_limpo, tmp_path):
    arquivo = tmp_path / "teste.env"
    arquivo.write_text("GOOGLE_API_KEY=do-arquivo\nMODELO_AGENTE=modelo-arquivo\n", "utf-8")
    ambiente_limpo.setenv("ESTEIRA_ENV_FILE", str(arquivo))
    ambiente_limpo.setenv("GOOGLE_API_KEY", "do-processo")

    config = carregar_config()

    assert config.google_api_key == "do-processo"
    assert config.modelo_agente == "modelo-arquivo"


def test_env_file_alternativo(ambiente_limpo, tmp_path):
    arquivo = tmp_path / "alternativo.env"
    arquivo.write_text(
        f"GOOGLE_API_KEY=chave-alt\nMODELO_AGENTE=modelo-alt\nESTEIRA_DB={tmp_path / 'outro.db'}\n",
        "utf-8",
    )
    ambiente_limpo.setenv("ESTEIRA_ENV_FILE", str(arquivo))

    config = carregar_config()

    assert config.google_api_key == "chave-alt"
    assert config.modelo_agente == "modelo-alt"
    assert config.caminho_banco == (tmp_path / "outro.db").resolve()


@pytest.mark.parametrize(
    ("arquivo", "ausente"),
    [("sem-chave.env", "GOOGLE_API_KEY"), ("sem-modelo.env", "MODELO_AGENTE")],
)
def test_fixtures_de_ambiente_citam_variavel_ausente(ambiente_limpo, arquivo, ausente):
    caminho = Path(__file__).parent / "fixtures" / "env" / arquivo
    ambiente_limpo.setenv("ESTEIRA_ENV_FILE", str(caminho))

    with pytest.raises(ConfigInvalida, match=f"Variável obrigatória ausente: {ausente}"):
        carregar_config()


def test_aplicar_credenciais_gemini_define_ambiente(ambiente_limpo, config_teste):
    # setenv antes do delenv: o monkeypatch passa a restaurar (apagar) no fim do teste.
    for nome in ("GOOGLE_API_KEY", "GOOGLE_GENAI_USE_VERTEXAI"):
        ambiente_limpo.setenv(nome, "x")
        ambiente_limpo.delenv(nome)

    aplicar_credenciais_gemini(config_teste)

    assert os.environ["GOOGLE_API_KEY"] == "chave-falsa-de-teste"
    assert os.environ["GOOGLE_GENAI_USE_VERTEXAI"] == "FALSE"


def test_aplicar_credenciais_gemini_nao_sobrescreve(ambiente_limpo, config_teste):
    ambiente_limpo.setenv("GOOGLE_API_KEY", "chave-do-ambiente")
    ambiente_limpo.setenv("GOOGLE_GENAI_USE_VERTEXAI", "TRUE")

    aplicar_credenciais_gemini(config_teste)

    assert os.environ["GOOGLE_API_KEY"] == "chave-do-ambiente"
    assert os.environ["GOOGLE_GENAI_USE_VERTEXAI"] == "TRUE"
