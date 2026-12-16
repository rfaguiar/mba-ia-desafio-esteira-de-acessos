"""Preparação do clone limpo: `git clone`, SHA e `.env` montado a partir do exemplo.

Os valores do `.env` nunca são impressos nem gravados em log: as mensagens de erro
citam só o nome da variável.
"""

import subprocess
from pathlib import Path


class EnvInvalido(ValueError):
    """O `.env` de origem não tem o que o clone precisa."""


class CloneFalhou(RuntimeError):
    """`git clone` ou `git checkout` saiu com erro."""


def ler_env(caminho: Path) -> dict[str, str]:
    """Lê `NOME=valor` de um arquivo `.env`, ignorando comentários e aspas nas pontas."""
    return _valores(Path(caminho).read_text(encoding="utf-8"))


def _valores(texto: str) -> dict[str, str]:
    valores = {}
    for linha in texto.splitlines():
        linha = linha.strip()
        if not linha or linha.startswith("#") or "=" not in linha:
            continue
        nome, valor = linha.split("=", 1)
        nome = nome.strip().removeprefix("export ").strip()
        valor = valor.strip()
        if len(valor) >= 2 and valor[0] == valor[-1] and valor[0] in "\"'":
            valor = valor[1:-1]
        valores[nome] = valor
    return valores


def montar_env(
    exemplo: str, origem_env: dict[str, str], modelo: str | None = None
) -> tuple[str, str]:
    """O `.env` do clone e o modelo usado, como no passo 1 do `DESAFIO.md`.

    O avaliador copia o exemplo e preenche só a chave: `GOOGLE_API_KEY` vem do
    `.env` de origem e `MODELO_AGENTE` fica o do exemplo, salvo se `modelo`
    for informado. As demais linhas do exemplo ficam como estão.
    """
    chave = origem_env.get("GOOGLE_API_KEY", "").strip()
    if not chave:
        raise EnvInvalido("o .env de origem não tem GOOGLE_API_KEY preenchido")
    modelo = (modelo or _valores(exemplo).get("MODELO_AGENTE", "")).strip()
    if not modelo:
        raise EnvInvalido("MODELO_AGENTE vazio no .env.example (e sem --modelo)")
    valores = {"GOOGLE_API_KEY": chave, "MODELO_AGENTE": modelo}
    linhas = []
    preenchidas = set()
    for linha in exemplo.splitlines():
        nome = linha.split("=", 1)[0].strip()
        if "=" in linha and nome in valores and not linha.lstrip().startswith("#"):
            linhas.append(f"{nome}={valores[nome]}")
            preenchidas.add(nome)
        else:
            linhas.append(linha)
    linhas += [f"{n}={v}" for n, v in valores.items() if n not in preenchidas]
    return "\n".join(linhas) + "\n", modelo


def _git(*argumentos: str, cwd: Path | None = None) -> str:
    resultado = subprocess.run(
        ["git", *argumentos], cwd=cwd, capture_output=True, text=True, encoding="utf-8"
    )
    if resultado.returncode != 0:
        raise CloneFalhou(f"git {' '.join(argumentos)}: {resultado.stderr.strip()[-500:]}")
    return resultado.stdout.strip()


def clonar(origem: str, ref: str | None, destino: Path) -> None:
    """Clona `origem` (caminho local ou URL) em `destino` e, se pedido, faz checkout de `ref`."""
    _git("clone", "--quiet", str(origem), str(destino))
    if ref and ref != "HEAD":
        _git("checkout", "--quiet", ref, cwd=destino)


def sha(destino: Path) -> str:
    """O SHA curto do `HEAD` do clone."""
    return _git("rev-parse", "--short", "HEAD", cwd=destino)


def preparar_env(clone: Path, origem_env: Path, modelo: str | None) -> str:
    """Copia o `.env.example` do clone para o `.env` do clone com a chave; devolve o modelo."""
    exemplo = (clone / ".env.example").read_text(encoding="utf-8")
    texto, modelo_usado = montar_env(exemplo, ler_env(origem_env), modelo)
    (clone / ".env").write_text(texto, encoding="utf-8")
    return modelo_usado
