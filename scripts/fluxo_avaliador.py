"""Roteiro do avaliador num clone limpo: passos 1 a 12 do `DESAFIO.md`.

Uso (a partir da raiz, com as portas 8000, 8100 e 8765 livres):

    uv run python scripts/fluxo_avaliador.py [--origem <caminho|URL>] [--ref <branch|SHA>]
                                             [--env <caminho do .env>] [--modelo <nome>]
                                             [--manter-clone] [--saida <pasta do relatório>]

Clona a origem (padrão: este repositório no `HEAD` commitado) num diretório
temporário, monta o `.env` do clone a partir do `.env.example` e da chave do
`.env` de origem, roda `uv sync`, sobe os dois serviços da Nimbus e a API e
executa os passos. Para no primeiro passo que falha. Grava o relatório em
`docs/F08-documentacao-e-verificacao-da-entrega/verificacao-<ts>.md`.

Códigos de saída: 0 (12 passos ok), 1 (um passo falhou ou exceção),
2 (pré-condição: porta ocupada, `.env` ausente ou sem chave, clone ou `uv sync` falhou).
"""

import argparse
import io
import os
import shutil
import stat
import subprocess
import sys
import tempfile
from datetime import UTC, datetime
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[1]
if str(RAIZ) not in sys.path:
    sys.path.insert(0, str(RAIZ))

from scripts.avaliador import PORTAS  # noqa: E402
from scripts.avaliador.clone import (  # noqa: E402
    CloneFalhou,
    EnvInvalido,
    clonar,
    ler_env,
    preparar_env,
    sha,
)
from scripts.avaliador.passos import PASSOS, Contexto, executar_passo  # noqa: E402
from scripts.avaliador.processos import (  # noqa: E402
    ambiente_do_clone,
    cauda,
    parar,
    portas_ocupadas,
)
from scripts.avaliador.relatorio import Execucao, montar_relatorio  # noqa: E402

SAIDA_PADRAO = RAIZ / "docs" / "F08-documentacao-e-verificacao-da-entrega"
OK, FALHOU, PRECONDICAO = 0, 1, 2


def _agora() -> datetime:
    return datetime.now(UTC)


def _iso(instante: datetime) -> str:
    return instante.strftime("%Y-%m-%dT%H:%M:%SZ")


def _argumentos(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--origem", default=str(RAIZ), help="caminho ou URL a clonar")
    parser.add_argument("--ref", default="HEAD", help="branch ou SHA a verificar")
    parser.add_argument("--env", default=str(RAIZ / ".env"), help=".env com a chave")
    parser.add_argument(
        "--modelo", default=None, help="MODELO_AGENTE do clone (padrão: o do .env.example)"
    )
    parser.add_argument("--manter-clone", action="store_true", help="não apaga o clone")
    parser.add_argument("--saida", default=str(SAIDA_PADRAO), help="pasta do relatório")
    return parser.parse_args(argv)


def _apagar(caminho: Path) -> str | None:
    """Apaga o clone (no Windows, os objetos do git são somente leitura)."""

    def liberar(funcao, alvo, _erro):
        os.chmod(alvo, stat.S_IWRITE)
        funcao(alvo)

    try:
        shutil.rmtree(caminho, onexc=liberar)
    except OSError as erro:
        return f"clone não apagado ({erro}); apague {caminho} à mão"
    return None


def _uv_sync(clone: Path) -> None:
    resultado = subprocess.run(
        ["uv", "sync"],
        cwd=clone,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=ambiente_do_clone(),
    )
    if resultado.returncode != 0:
        raise CloneFalhou(f"uv sync: {resultado.stderr.strip()[-500:]}")


def _gravar(execucao: Execucao, saida: Path, segredo: str, carimbo: str) -> Path:
    saida.mkdir(parents=True, exist_ok=True)
    caminho = saida / f"verificacao-{carimbo}.md"
    caminho.write_text(montar_relatorio(execucao, [segredo]), encoding="utf-8")
    return caminho


def _executar(args: argparse.Namespace) -> int:
    ocupadas = portas_ocupadas(PORTAS)
    if ocupadas:
        print(f"Porta(s) ocupada(s): {', '.join(map(str, ocupadas))}. Pare os serviços e repita.")
        return PRECONDICAO
    env = Path(args.env)
    if not env.is_file():
        print(f"Arquivo .env não encontrado: {env}")
        return PRECONDICAO
    segredo = ler_env(env).get("GOOGLE_API_KEY", "").strip()
    if not segredo:
        print(f"O .env {env} não tem GOOGLE_API_KEY preenchido.")
        return PRECONDICAO
    modelo = args.modelo or "(do .env.example)"

    inicio = _agora()
    carimbo = inicio.strftime("%Y-%m-%dT%H-%M-%SZ")
    clone = Path(tempfile.mkdtemp(prefix="esteira-avaliador-")) / "repo"
    execucao = Execucao(
        origem=args.origem, ref=args.ref, sha="?", modelo=modelo, inicio=_iso(inicio)
    )
    ctx = Contexto(clone=clone, segredo=segredo)
    codigo = OK
    try:
        print(f"Clonando {args.origem} ({args.ref}) em {clone} ...", flush=True)
        clonar(args.origem, args.ref, clone)
        execucao.sha = sha(clone)
        execucao.modelo = preparar_env(clone, env, args.modelo)
        print(f"SHA {execucao.sha}, modelo {execucao.modelo}. Rodando uv sync ...", flush=True)
        _uv_sync(clone)
    except (CloneFalhou, EnvInvalido, OSError) as erro:
        execucao.erro = f"pré-condição: {erro}"
        codigo = PRECONDICAO
    if codigo == OK:
        try:
            for numero in range(1, len(PASSOS) + 1):
                print(f"Passo {numero} ...", flush=True)
                resultado = executar_passo(numero, ctx)
                execucao.passos.append(resultado)
                print(f"Passo {numero}: {'ok' if resultado.ok else 'FALHOU'}", flush=True)
                if not resultado.ok:
                    codigo = FALHOU
                    break
        except KeyboardInterrupt:
            execucao.erro = "interrompido pelo usuário"
            codigo = FALHOU
    for processo in list(ctx.processos.values()):
        if codigo != OK:
            ctx.avisos += [f"{processo.servico.nome}.log: {linha}" for linha in cauda(processo.log)]
        aviso = parar(processo)
        if aviso:
            ctx.avisos.append(aviso)
    ctx.processos.clear()
    if portas_ocupadas(PORTAS):
        ctx.avisos.append(f"portas ainda ocupadas no fim: {portas_ocupadas(PORTAS)}")
    if args.manter_clone:
        execucao.clone = str(clone)
    else:
        aviso = _apagar(clone.parent)
        if aviso:
            ctx.avisos.append(aviso)
    execucao.avisos = ctx.avisos
    execucao.fim = _iso(_agora())
    if codigo == OK and not execucao.ok:
        codigo = FALHOU
    relatorio = _gravar(execucao, Path(args.saida), segredo, carimbo)
    total = sum(1 for p in execucao.passos if p.ok)
    print(f"{total}/{len(execucao.passos)} passos ok. Relatório: {relatorio}")
    return codigo


def main(argv: list[str] | None = None) -> int:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    return _executar(_argumentos(argv))


if __name__ == "__main__":
    sys.exit(main())
