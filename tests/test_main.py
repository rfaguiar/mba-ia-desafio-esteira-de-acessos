from pathlib import Path

import pytest
from fastapi import FastAPI

from esteira import app as modulo_app

FIXTURES_ENV = Path(__file__).parent / "fixtures" / "env"


@pytest.fixture
def uvicorn_falso(monkeypatch):
    chamadas = []
    monkeypatch.setattr(
        modulo_app.uvicorn, "run", lambda app, **kwargs: chamadas.append((app, kwargs))
    )
    return chamadas


@pytest.mark.parametrize(
    ("arquivo", "ausente"),
    [("sem-chave.env", "GOOGLE_API_KEY"), ("sem-modelo.env", "MODELO_AGENTE")],
)
def test_main_sem_variavel_obrigatoria_sai_com_1(
    ambiente_limpo, uvicorn_falso, capsys, arquivo, ausente
):
    ambiente_limpo.setenv("ESTEIRA_ENV_FILE", str(FIXTURES_ENV / arquivo))

    with pytest.raises(SystemExit) as saida:
        modulo_app.main()

    assert saida.value.code == 1
    assert f"Variável obrigatória ausente: {ausente}" in capsys.readouterr().err
    assert uvicorn_falso == []


def test_main_banco_invalido_sai_com_1(ambiente_limpo, uvicorn_falso, capsys, tmp_path):
    arquivo = tmp_path / "um-arquivo"
    arquivo.write_text("x", "utf-8")
    caminho = arquivo / "esteira.db"
    ambiente_limpo.setenv("GOOGLE_API_KEY", "chave-falsa")
    ambiente_limpo.setenv("MODELO_AGENTE", "modelo-falso")
    ambiente_limpo.setenv("ESTEIRA_DB", str(caminho))

    with pytest.raises(SystemExit) as saida:
        modulo_app.main()

    assert saida.value.code == 1
    erro = capsys.readouterr().err
    assert "Não foi possível criar o banco em" in erro
    assert str(caminho) in erro
    assert uvicorn_falso == []


def test_main_sobe_uvicorn_na_8000(ambiente_limpo, uvicorn_falso, tmp_path):
    ambiente_limpo.setenv("GOOGLE_API_KEY", "chave-falsa")
    ambiente_limpo.setenv("MODELO_AGENTE", "modelo-falso")
    ambiente_limpo.setenv("ESTEIRA_DB", str(tmp_path / "esteira.db"))

    modulo_app.main()

    [(app, kwargs)] = uvicorn_falso
    assert isinstance(app, FastAPI)
    assert kwargs == {"host": "127.0.0.1", "port": 8000}
    assert (tmp_path / "esteira.db").is_file()
