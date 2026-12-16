"""Processos do clone: subida, prontidão e parada dos dois serviços da Nimbus e da API.

A parada equivale ao Ctrl+C do avaliador e alcança o Python filho do `uv run`:
no Windows o processo nasce num grupo próprio (`CREATE_NEW_PROCESS_GROUP`) e
recebe `CTRL_BREAK_EVENT`; no POSIX nasce numa sessão própria e o grupo recebe
`SIGINT`. Se não parar no prazo, o grupo inteiro é morto.
"""

import os
import signal
import socket
import subprocess
import sys
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO

import httpx

from scripts.avaliador import PORTA_API, PORTA_DIRETORIO, PORTA_SISTEMAS, URL_API, URL_SISTEMAS

WINDOWS = sys.platform == "win32"
PRAZO_PRONTO_S = 120.0
PRAZO_PARADA_S = 20.0

# Variáveis que o clone precisa ler do próprio `.env`, nunca do ambiente de quem roda.
VARIAVEIS_DA_ESTEIRA = (
    "GOOGLE_API_KEY",
    "MODELO_AGENTE",
    "NIMBUS_SISTEMAS_URL",
    "NIMBUS_DIRETORIO_URL",
    "ESTEIRA_DB",
    "ESTEIRA_ENV_FILE",
    "VIRTUAL_ENV",
)


def porta_aberta(porta: int, host: str = "127.0.0.1", espera: float = 0.5) -> bool:
    """Alguém aceita conexão TCP em `host:porta`."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as conexao:
        conexao.settimeout(espera)
        return conexao.connect_ex((host, porta)) == 0


def portas_ocupadas(portas: Iterable[int]) -> list[int]:
    return [p for p in portas if porta_aberta(p)]


def _responde(url: str, status: int) -> bool:
    try:
        return httpx.get(url, timeout=5).status_code == status
    except httpx.HTTPError:
        return False


@dataclass(frozen=True)
class Servico:
    nome: str
    comando: tuple[str, ...]
    porta: int
    pronto: Callable[[], bool]


SISTEMAS = Servico(
    "nimbus-sistemas",
    ("uv", "run", "nimbus-sistemas"),
    PORTA_SISTEMAS,
    lambda: _responde(f"{URL_SISTEMAS}/admin/falhas", 200),
)
DIRETORIO = Servico(
    "nimbus-diretorio",
    ("uv", "run", "nimbus-diretorio"),
    PORTA_DIRETORIO,
    lambda: porta_aberta(PORTA_DIRETORIO),
)
API = Servico(
    "esteira-api",
    ("uv", "run", "esteira-api"),
    PORTA_API,
    lambda: _responde(f"{URL_API}/pedidos/__inexistente__", 404),
)


@dataclass
class Processo:
    servico: Servico
    popen: subprocess.Popen
    log: Path
    _arquivo: IO = field(repr=False, default=None)

    @property
    def vivo(self) -> bool:
        return self.popen.poll() is None


def ambiente_do_clone() -> dict[str, str]:
    """O ambiente atual sem as variáveis da esteira e do venv de quem roda o roteiro."""
    ambiente = {k: v for k, v in os.environ.items() if k not in VARIAVEIS_DA_ESTEIRA}
    ambiente.update(PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    return ambiente


def subir(servico: Servico, cwd: Path) -> Processo:
    """Sobe o serviço no clone, com stdout e stderr em `<clone>/var/logs/<nome>.log`."""
    logs = Path(cwd) / "var" / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    caminho = logs / f"{servico.nome}.log"
    arquivo = caminho.open("ab")
    extras: dict = (
        {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}
        if WINDOWS
        else {"start_new_session": True}
    )
    popen = subprocess.Popen(
        list(servico.comando),
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=arquivo,
        stderr=subprocess.STDOUT,
        env=ambiente_do_clone(),
        **extras,
    )
    return Processo(servico, popen, caminho, arquivo)


def aguardar_pronto(processo: Processo, prazo: float = PRAZO_PRONTO_S) -> str | None:
    """Espera a prontidão do serviço; devolve `None` se ficou pronto, ou o motivo."""
    limite = time.monotonic() + prazo
    while time.monotonic() < limite:
        if not processo.vivo:
            return f"{processo.servico.nome} saiu com código {processo.popen.returncode}"
        if processo.servico.pronto():
            return None
        time.sleep(1)
    return f"{processo.servico.nome} não ficou pronto em {prazo:.0f} s"


def _matar_grupo(processo: Processo) -> None:
    if WINDOWS:
        subprocess.run(
            ["taskkill", "/T", "/F", "/PID", str(processo.popen.pid)],
            capture_output=True,
        )
    else:
        try:
            os.killpg(processo.popen.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def _dono_da_porta_windows(porta: int) -> set[str]:
    """PIDs que escutam na porta, pelo `netstat -ano` (o `uv` pode ter saído antes do filho)."""
    saida = subprocess.run(
        ["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True, errors="replace"
    ).stdout
    pids = set()
    for linha in saida.splitlines():
        partes = linha.split()
        if len(partes) >= 5 and partes[1].endswith(f":{porta}") and partes[3] == "LISTENING":
            pids.add(partes[4])
    return pids


def liberar_porta(porta: int) -> None:
    """Último recurso: mata quem ainda escuta na porta de um serviço que o roteiro subiu."""
    if WINDOWS:
        for pid in _dono_da_porta_windows(porta):
            subprocess.run(["taskkill", "/T", "/F", "/PID", pid], capture_output=True)


def parar(processo: Processo, prazo: float = PRAZO_PARADA_S) -> str | None:
    """Equivalente ao Ctrl+C; devolve um aviso se precisou matar o grupo."""
    aviso = None
    if processo.vivo:
        try:
            if WINDOWS:
                processo.popen.send_signal(signal.CTRL_BREAK_EVENT)
            else:
                os.killpg(processo.popen.pid, signal.SIGINT)
            processo.popen.wait(timeout=prazo)
        except (subprocess.TimeoutExpired, OSError, ProcessLookupError):
            aviso = f"{processo.servico.nome} não parou com Ctrl+C em {prazo:.0f} s; grupo morto"
            _matar_grupo(processo)
            try:
                processo.popen.wait(timeout=prazo)
            except subprocess.TimeoutExpired:
                aviso += " (o processo ainda não saiu)"
    # No Windows, o `uv` pode sair antes do Python filho: garante a porta livre.
    limite = time.monotonic() + prazo
    while porta_aberta(processo.servico.porta) and time.monotonic() < limite:
        time.sleep(0.5)
    if porta_aberta(processo.servico.porta):
        _matar_grupo(processo)
        liberar_porta(processo.servico.porta)
        aviso = (aviso or "") + f" porta {processo.servico.porta} ainda ocupada após a parada"
    if processo._arquivo is not None:
        processo._arquivo.close()
    return aviso


def cauda(caminho: Path, linhas: int = 15) -> list[str]:
    """As últimas linhas de um log, para o relatório de uma falha."""
    try:
        texto = Path(caminho).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return texto.splitlines()[-linhas:]
