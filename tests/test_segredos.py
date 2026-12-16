"""Gate: nenhum segredo versionado (o valor da chave nunca é impresso)."""

import subprocess
from pathlib import Path

import pytest

from scripts.avaliador.clone import ler_env

RAIZ = Path(__file__).resolve().parents[1]
FORMATO_CHAVE_GOOGLE = r"AIza[0-9A-Za-z_-]{35}"
SEGREDOS = ("GOOGLE_API_KEY",)


def _git(*argumentos: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *argumentos], cwd=RAIZ, capture_output=True, text=True, encoding="utf-8"
    )


def _arquivos_que_contem(*argumentos: str) -> list[str]:
    """`git grep -l`: só os nomes dos arquivos, nunca a linha (que traria o valor)."""
    resultado = _git("grep", "-l", *argumentos)
    assert resultado.returncode in (0, 1), resultado.stderr
    return resultado.stdout.split()


def test_env_nao_versionado():
    assert _git("ls-files", ".env").stdout.strip() == ""


def test_nenhuma_chave_google_versionada():
    assert _arquivos_que_contem("-E", FORMATO_CHAVE_GOOGLE) == []


def test_valor_do_env_local_nao_versionado():
    env = RAIZ / ".env"
    if not env.is_file():
        pytest.skip("sem .env local")
    valor = ler_env(env).get("GOOGLE_API_KEY", "")
    if not valor:
        pytest.skip("o .env local não tem GOOGLE_API_KEY")
    arquivos = _arquivos_que_contem("-F", "-e", valor)
    assert arquivos == [], "o valor de GOOGLE_API_KEY do .env aparece em arquivos versionados"


def test_env_example_sem_valores_secretos():
    valores = ler_env(RAIZ / ".env.example")
    for nome in SEGREDOS:
        assert nome in valores
        assert valores[nome] == "", f"{nome} precisa estar vazio no .env.example"


def test_env_example_traz_o_modelo_preenchido():
    """O avaliador só preenche a chave (passo 1): o modelo precisa vir no exemplo."""
    assert ler_env(RAIZ / ".env.example").get("MODELO_AGENTE", "").strip()
