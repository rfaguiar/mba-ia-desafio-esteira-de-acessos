"""Fixtures compartilhadas dos testes da solução."""

import asyncio.proactor_events
import asyncio.selector_events
import ipaddress
import json
import socket
import time as relogio
import unicodedata
from contextlib import asynccontextmanager
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient
from google.adk.models.base_llm import BaseLlm
from google.adk.models.llm_response import LlmResponse
from google.genai import types
from mcp.types import CallToolResult

from esteira.agente import criar_extrator
from esteira.app import criar_api
from esteira.auditoria import GravadorTrilha
from esteira.config import Config
from esteira.diretorio import ClienteDiretorio, DiretorioIndisponivel
from esteira.politica import carregar_politica
from esteira.sistemas import PoliticaRetentativa, Sistemas
from esteira.workflow.desligamento import DependenciasDesligamento
from esteira.workflow.entendimento import DependenciasEntendimento
from esteira.workflow.grafo import criar_workflow
from esteira.workflow.provisionamento import DependenciasProvisionamento

VARIAVEIS = (
    "GOOGLE_API_KEY",
    "MODELO_AGENTE",
    "NIMBUS_SISTEMAS_URL",
    "NIMBUS_DIRETORIO_URL",
    "ESTEIRA_DB",
    "ESTEIRA_ENV_FILE",
)

# --- guarda de rede: nenhum teste alcança o Gemini, o MCP, os sistemas ou a API ---

PORTAS_PROIBIDAS = frozenset({8000, 8100, 8765})
HOSTS_LOCAIS = frozenset({"localhost"})


class ConexaoBloqueada(RuntimeError):
    """Um teste tentou abrir conexão de rede proibida pela guarda."""


def _loopback(host: str) -> bool:
    if host in HOSTS_LOCAIS:
        return True
    try:
        return ipaddress.ip_address(host.split("%")[0]).is_loopback
    except ValueError:
        return False


def verificar_destino(endereco) -> None:
    """Recusa hosts fora do loopback e as portas dos serviços da Nimbus e da API."""
    if not isinstance(endereco, tuple) or len(endereco) < 2:
        return  # socket de arquivo (AF_UNIX) ou formato desconhecido: não é rede
    host, porta = str(endereco[0]), endereco[1]
    if not _loopback(host):
        raise ConexaoBloqueada(f"conexão externa bloqueada nos testes: {host}:{porta}")
    if porta in PORTAS_PROIBIDAS:
        raise ConexaoBloqueada(f"conexão a serviço real bloqueada nos testes: {host}:{porta}")


@pytest.fixture(autouse=True)
def guarda_de_rede(monkeypatch):
    """Troca `connect` (síncrono e do asyncio) por versões que passam pela guarda."""
    connect = socket.socket.connect
    connect_ex = socket.socket.connect_ex

    def connect_vigiado(self, endereco):
        verificar_destino(endereco)
        return connect(self, endereco)

    def connect_ex_vigiado(self, endereco):
        verificar_destino(endereco)
        return connect_ex(self, endereco)

    monkeypatch.setattr(socket.socket, "connect", connect_vigiado)
    monkeypatch.setattr(socket.socket, "connect_ex", connect_ex_vigiado)
    for classe in (
        asyncio.selector_events.BaseSelectorEventLoop,
        asyncio.proactor_events.BaseProactorEventLoop,
    ):
        original = classe.sock_connect

        async def sock_connect_vigiado(self, sock, endereco, _original=original):
            verificar_destino(endereco)
            return await _original(self, sock, endereco)

        monkeypatch.setattr(classe, "sock_connect", sock_connect_vigiado)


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
    """API completa (lifespan incluído) com o grafo sobre modelo, diretório e sistemas falsos.

    O modelo falso devolve o pedido completo da Carla em toda chamada.
    """
    workflow = montar_workflow(config_teste, *[CARLA_JSON] * 30)
    with TestClient(criar_api(config_teste, workflow)) as cliente:
        yield cliente


# --- diretório falso: dados escritos aqui, nunca lidos de dados/ ---


def _sem_acento(texto: str) -> str:
    decomposto = unicodedata.normalize("NFKD", texto.strip().casefold())
    return "".join(c for c in decomposto if not unicodedata.combining(c))


def _time(id_: str, nome: str, gestor: str) -> dict[str, Any]:
    email = ".".join(_sem_acento(gestor).split()) + "@nimbus.dev"
    return {"id": id_, "nome": nome, "gestor": {"id": f"g-{id_}", "nome": gestor, "email": email}}


TIMES_TESTE = [
    _time("pagamentos", "Pagamentos", "Ana Prado"),
    _time("risco", "Risco", "Otávio Lins"),
    _time("plataforma", "Plataforma", "Bruno Reis"),
    _time("dados", "Dados", "Lia Torres"),
]
CARGOS_TESTE = [
    {"id": "engenheiro-de-software", "nome": "Engenheiro de software"},
    {"id": "engenheiro-de-dados", "nome": "Engenheiro de dados"},
    {"id": "analista-de-produto", "nome": "Analista de produto"},
]
NIVEIS_TESTE = ["junior", "pleno", "senior"]
COLABORADORES_TESTE = [
    {
        "id": "c1",
        "nome": "Marcos Vieira",
        "email": "marcos.vieira@nimbus.dev",
        "time": "pagamentos",
        "cargo": "engenheiro-de-software",
        "nivel": "senior",
        "situacao": "ativo",
    },
]


class SessaoMcpFalsa:
    """Imita as quatro ferramentas do `nimbus-diretorio` sobre os dados de teste."""

    def __init__(self, falhar: bool = False):
        self.falhar = falhar
        self.chamadas: list[tuple[str, dict[str, Any]]] = []

    async def call_tool(self, name: str, arguments: dict[str, Any] | None = None):
        argumentos = arguments or {}
        self.chamadas.append((name, argumentos))
        if self.falhar:
            raise ConnectionError("diretório fora do ar (simulado)")
        return CallToolResult(content=[], structuredContent=self._responder(name, argumentos))

    def _responder(self, nome: str, argumentos: dict[str, Any]) -> dict[str, Any]:
        if nome == "listar_times":
            return {"times": TIMES_TESTE}
        if nome == "listar_cargos":
            return {"cargos": CARGOS_TESTE, "niveis": NIVEIS_TESTE}
        if nome == "consultar_time":
            procurado = _sem_acento(argumentos["nome_ou_id"])
            for time in TIMES_TESTE:
                if procurado in (_sem_acento(time["id"]), _sem_acento(time["nome"])):
                    return {"encontrado": True, **time}
            return {"encontrado": False}
        if nome == "consultar_colaborador":
            procurado = _sem_acento(argumentos["nome_ou_email"])
            for pessoa in COLABORADORES_TESTE:
                if procurado in (_sem_acento(pessoa["email"]), _sem_acento(pessoa["nome"])):
                    return {"encontrado": True, **pessoa}
            return {"encontrado": False}
        raise AssertionError(f"ferramenta desconhecida: {nome}")


class DiretorioFalso:
    """Fábrica no formato de `abrir_diretorio`, com o cliente real sobre a sessão falsa."""

    def __init__(self, falhar: bool = False):
        self.sessao = SessaoMcpFalsa(falhar)
        self.aberturas = 0

    def cliente(self, ao_consultar=None) -> ClienteDiretorio:
        return ClienteDiretorio(self.sessao, ao_consultar)

    @asynccontextmanager
    async def __call__(self, ao_consultar=None):
        self.aberturas += 1
        if self.sessao.falhar:
            raise DiretorioIndisponivel("ConnectError: diretório fora do ar (simulado)")
        yield self.cliente(ao_consultar)

    @property
    def chamadas(self) -> list[tuple[str, dict[str, Any]]]:
        return self.sessao.chamadas


@pytest.fixture
def diretorio_falso() -> DiretorioFalso:
    return DiretorioFalso()


# --- modelo falso: respostas roteirizadas, sem chamar o Gemini ---


class LlmFalso(BaseLlm):
    """Devolve as respostas na ordem: `str` vira texto, `Exception` é lançada.

    Guarda as requisições recebidas para conferir prompt e instrução.
    """

    def __init__(self, respostas: list[str | Exception]):
        super().__init__(model="modelo-falso")
        self._respostas = list(respostas)
        self._requisicoes: list[Any] = []

    @property
    def chamadas(self) -> int:
        return len(self._requisicoes)

    @property
    def prompts(self) -> list[str]:
        """O texto do conteúdo enviado em cada chamada."""
        return [
            "".join(p.text or "" for c in r.contents for p in (c.parts or []))
            for r in self._requisicoes
        ]

    @property
    def instrucoes(self) -> list[str]:
        return [str(r.config.system_instruction or "") for r in self._requisicoes]

    async def generate_content_async(self, llm_request, stream=False):
        self._requisicoes.append(llm_request)
        if not self._respostas:
            raise AssertionError("o modelo falso foi chamado mais vezes do que o roteiro")
        resposta = self._respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        yield LlmResponse(content=types.Content(role="model", parts=[types.Part(text=resposta)]))


@pytest.fixture
def llm_falso():
    """Fábrica: `llm_falso(resposta1, resposta2, ...)` devolve um `LlmFalso`."""
    return lambda *respostas: LlmFalso(list(respostas))


# --- grafo completo montado com os falsos ---

CARLA_JSON = (
    '{"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco",'
    ' "cargo": "engenheiro-de-software", "nivel": "pleno"}'
)


def montar_workflow(
    config: Config, *respostas, llm=None, diretorio=None, nimbus=None, max_tentativas=30
):
    """Grafo real com `LlmFalso` (respostas na ordem), `DiretorioFalso` e `NimbusFalso`."""
    gravador = GravadorTrilha(config.caminho_banco)
    sistemas = sistemas_sobre(nimbus if nimbus is not None else NimbusFalso(), max_tentativas)
    politica = carregar_politica()
    return criar_workflow(
        DependenciasEntendimento(
            gravador=gravador,
            abrir_diretorio=diretorio or DiretorioFalso(),
            extrator=criar_extrator(llm or LlmFalso(list(respostas))),
        ),
        DependenciasProvisionamento(gravador=gravador, sistemas=sistemas, politica=politica),
        DependenciasDesligamento(gravador=gravador, sistemas=sistemas, politica=politica),
    )


# --- sistemas falsos com estado: a semântica dos quatro sistemas do DESAFIO.md ---

ESCRITAS = ("POST", "PUT", "DELETE")


class NimbusFalso:
    """Os quatro sistemas em memória, para `httpx.MockTransport` (sem rede).

    Cada chamada fica em `registro` com início, fim (`perf_counter`),
    status e efeito, como o `/admin/registro` real: inclusive `duplicado`
    quando uma escrita repete o efeito sem idempotência. As escritas esperam
    `latencia` segundos; `programar_falha(sistema, modo, vezes)` faz as
    próximas escritas do sistema falharem (`indisponivel`: `503` sem efeito;
    `grava_e_falha`: aplica o efeito e responde `504`). Consultas nunca falham.
    `semear` monta o estado inicial de quem será desligado.
    """

    def __init__(self, latencia: float = 0.0):
        self.latencia = latencia
        self.registro: list[dict[str, Any]] = []
        self.contas: set[str] = set()
        self.times: dict[str, set[str]] = {}
        self.canais: dict[str, list[dict[str, str]]] = {}
        self.chaves_chat: dict[tuple[str, str], dict[str, str]] = {}
        self.papeis: list[dict[str, str]] = []
        self._falhas: dict[str, list[str]] = {}
        self._seq = 0

    def programar_falha(self, sistema: str, modo: str, vezes: int = 1) -> None:
        self._falhas.setdefault(sistema, []).extend([modo] * vezes)

    def semear(self, email: str, times: list[str], canais: list[str], papeis: list[str]) -> None:
        """Dá à pessoa os acessos informados sem passar pelo registro (estado inicial)."""
        self.contas.add(email)
        for time_ in times:
            self.times.setdefault(time_, set()).add(email)
        for canal in canais:
            self.canais.setdefault(canal, []).append({"id": self._novo_id("chat"), "email": email})
        for papel in papeis:
            self.papeis.append({"id": self._novo_id("nuvem"), "email": email, "papel": papel})

    def _novo_id(self, prefixo: str) -> str:
        self._seq += 1
        return f"{prefixo}-{self._seq}"

    def escritas(self, sistema: str | None = None) -> list[dict[str, Any]]:
        return [
            c
            for c in self.registro
            if c["metodo"] in ESCRITAS and (sistema is None or c["sistema"] == sistema)
        ]

    def estado(self, email: str) -> dict[str, Any]:
        """Como o `/admin/estado?email=`: contagem por canal e por papel."""
        canais: dict[str, int] = {}
        for canal, registros in self.canais.items():
            total = sum(1 for r in registros if r["email"] == email)
            if total:
                canais[canal] = total
        papeis: dict[str, int] = {}
        for atribuicao in self.papeis:
            if atribuicao["email"] == email:
                papeis[atribuicao["papel"]] = papeis.get(atribuicao["papel"], 0) + 1
        return {
            "email": email in self.contas,
            "github": sorted(t for t, membros in self.times.items() if email in membros),
            "chat": canais,
            "nuvem": papeis,
        }

    async def __call__(self, request: httpx.Request) -> httpx.Response:
        inicio = relogio.perf_counter()
        partes = request.url.path.strip("/").split("/")
        sistema = partes[0]
        if request.method == "GET":
            status, efeito, corpo = 200, "nenhum", self._ler(request, partes)
        else:
            fila = self._falhas.get(sistema) or []
            modo = fila.pop(0) if fila else "nenhum"
            if modo == "indisponivel":
                status, efeito, corpo = 503, "nenhum", {"erro": "sistema indisponível"}
            else:
                status, efeito, corpo = self._escrever(request, partes)
                if modo == "grava_e_falha":
                    status, corpo = 504, {"erro": "tempo de resposta esgotado"}
            if self.latencia:
                await asyncio.sleep(self.latencia)
        self.registro.append(
            {
                "sistema": sistema,
                "metodo": request.method,
                "caminho": request.url.path,
                "status": status,
                "efeito": efeito,
                "inicio": inicio,
                "fim": relogio.perf_counter(),
            }
        )
        if status == 204:
            return httpx.Response(204)
        return httpx.Response(status, json=corpo)

    def _ler(self, request: httpx.Request, partes: list[str]) -> dict[str, Any]:
        match partes:
            case ["email", "contas"]:
                return {"contas": sorted(self.contas)}
            case ["github", "times", time_, "membros"]:
                return {"time": time_, "membros": sorted(self.times.get(time_, set()))}
            case ["chat", "canais", canal, "membros"]:
                return {"canal": canal, "registros": list(self.canais.get(canal, []))}
            case ["nuvem", "papeis"]:
                email = request.url.params.get("email")
                return {
                    "atribuicoes": [
                        dict(a) for a in self.papeis if email is None or a["email"] == email
                    ]
                }
        raise AssertionError(f"consulta desconhecida: {request.url.path}")

    def _escrever(self, request: httpx.Request, partes: list[str]) -> tuple[int, str, Any]:
        corpo = json.loads(request.content) if request.content else {}
        match request.method, partes:
            case "POST", ["email", "contas"]:
                if corpo["email"] in self.contas:
                    return 409, "ja_existia", {"erro": "conta já existe"}
                self.contas.add(corpo["email"])
                return 201, "criado", {"email": corpo["email"]}
            case "PUT", ["github", "times", time_, "membros", email]:
                membros = self.times.setdefault(time_, set())
                ja = email in membros
                membros.add(email)
                return 200, "ja_existia" if ja else "criado", {"ja_era_membro": ja}
            case "POST", ["chat", "canais", canal, "membros"]:
                chave = request.headers.get("Idempotency-Key")
                if chave is not None and (canal, chave) in self.chaves_chat:
                    return 200, "ja_existia", self.chaves_chat[(canal, chave)]
                registros = self.canais.setdefault(canal, [])
                ja = any(r["email"] == corpo["email"] for r in registros)
                registro = {"id": self._novo_id("chat"), "email": corpo["email"]}
                registros.append(registro)
                if chave is not None:
                    self.chaves_chat[(canal, chave)] = registro
                return 201, "duplicado" if ja else "criado", registro
            case "POST", ["nuvem", "papeis"]:
                ja = any(
                    a["email"] == corpo["email"] and a["papel"] == corpo["papel"]
                    for a in self.papeis
                )
                atribuicao = {"id": self._novo_id("nuvem"), **corpo}
                self.papeis.append(atribuicao)
                return 201, "duplicado" if ja else "criado", atribuicao
            case "DELETE", ["email", "contas", email]:
                if email not in self.contas:
                    return 404, "nao_encontrado", {"erro": "conta não encontrada"}
                self.contas.discard(email)
                return 204, "removido", None
            case "DELETE", ["github", "times", time_, "membros", email]:
                membros = self.times.get(time_, set())
                if email not in membros:
                    return 204, "nao_encontrado", None
                membros.discard(email)
                return 204, "removido", None
            case "DELETE", ["chat", "canais", canal, "membros", email]:
                registros = self.canais.get(canal, [])
                if not any(r["email"] == email for r in registros):
                    return 204, "nao_encontrado", None
                self.canais[canal] = [r for r in registros if r["email"] != email]
                return 204, "removido", None
            case "DELETE", ["nuvem", "papeis", id_]:
                if not any(a["id"] == id_ for a in self.papeis):
                    return 404, "nao_encontrado", {"erro": "atribuição não encontrada"}
                self.papeis = [a for a in self.papeis if a["id"] != id_]
                return 204, "removido", None
        raise AssertionError(f"escrita desconhecida: {request.method} {request.url.path}")


async def _sem_espera(_segundos: float) -> None:
    return None


def sistemas_sobre(nimbus: NimbusFalso, max_tentativas: int = 30) -> Sistemas:
    """`Sistemas` reais sobre o `NimbusFalso`, com a espera da retentativa zerada."""
    http = httpx.AsyncClient(
        base_url="http://sistemas.teste", transport=httpx.MockTransport(nimbus)
    )
    return Sistemas(http, PoliticaRetentativa(max_tentativas=max_tentativas, dormir=_sem_espera))


@pytest.fixture
def nimbus() -> NimbusFalso:
    return NimbusFalso()
