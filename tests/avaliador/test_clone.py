"""Montagem do `.env` do clone a partir do `.env.example` e do `.env` de origem."""

import pytest

from scripts.avaliador.clone import EnvInvalido, ler_env, montar_env

EXEMPLO = """# Copie para .env e preencha.
GOOGLE_API_KEY=
MODELO_AGENTE=modelo-do-exemplo
NIMBUS_SISTEMAS_URL=http://localhost:8100
ESTEIRA_DB=var/esteira.db
# ESTEIRA_ENV_FILE=
"""

EXEMPLO_SEM_MODELO = EXEMPLO.replace("MODELO_AGENTE=modelo-do-exemplo", "MODELO_AGENTE=")


def test_montar_env_preenche_so_a_chave_como_o_avaliador():
    """Passo 1 do DESAFIO: o avaliador copia o exemplo e preenche só a chave."""
    texto, modelo = montar_env(EXEMPLO, {"GOOGLE_API_KEY": "chave-x", "MODELO_AGENTE": "dev"})
    linhas = texto.splitlines()
    assert "GOOGLE_API_KEY=chave-x" in linhas
    assert "MODELO_AGENTE=modelo-do-exemplo" in linhas
    assert modelo == "modelo-do-exemplo"
    originais = [linha for linha in EXEMPLO.splitlines() if not linha.startswith("GOOGLE")]
    assert [linha for linha in linhas if not linha.startswith("GOOGLE")] == originais


def test_montar_env_modelo_sobrescreve():
    texto, modelo = montar_env(EXEMPLO, {"GOOGLE_API_KEY": "k"}, modelo="x")
    assert "MODELO_AGENTE=x" in texto.splitlines()
    assert modelo == "x"


def test_montar_env_ignora_outras_variaveis_da_origem():
    origem = {"GOOGLE_API_KEY": "k", "MODELO_AGENTE": "m", "ESTEIRA_DB": "outro.db"}
    assert "ESTEIRA_DB=var/esteira.db" in montar_env(EXEMPLO, origem)[0].splitlines()


def test_montar_env_sem_chave_erro():
    with pytest.raises(EnvInvalido, match="GOOGLE_API_KEY"):
        montar_env(EXEMPLO, {"MODELO_AGENTE": "m"})


def test_montar_env_exemplo_sem_modelo_erro():
    """Exemplo sem modelo: a API do avaliador não subiria, então é pré-condição."""
    with pytest.raises(EnvInvalido, match=r"MODELO_AGENTE.*\.env\.example"):
        montar_env(EXEMPLO_SEM_MODELO, {"GOOGLE_API_KEY": "k", "MODELO_AGENTE": "m"})


def test_montar_env_erro_nao_expoe_valor():
    with pytest.raises(EnvInvalido) as erro:
        montar_env(EXEMPLO_SEM_MODELO, {"GOOGLE_API_KEY": "segredo-123"})
    assert "segredo-123" not in str(erro.value)


def test_montar_env_exemplo_sem_variavel_acrescenta():
    texto, _ = montar_env("NIMBUS_SISTEMAS_URL=x\n", {"GOOGLE_API_KEY": "k"}, modelo="m")
    assert {"GOOGLE_API_KEY=k", "MODELO_AGENTE=m"} <= set(texto.splitlines())


def test_ler_env_aceita_comentarios_aspas_e_espacos(tmp_path):
    arquivo = tmp_path / ".env"
    arquivo.write_text(
        "# comentário\nGOOGLE_API_KEY = \"abc\"\n\nMODELO_AGENTE='m'\nexport OUTRA=1\n",
        encoding="utf-8",
    )
    assert ler_env(arquivo) == {"GOOGLE_API_KEY": "abc", "MODELO_AGENTE": "m", "OUTRA": "1"}
