"""Fixtures compartilhadas dos testes da solução."""

import asyncio.proactor_events
import asyncio.selector_events
import ipaddress
import socket
import unicodedata
from contextlib import asynccontextmanager
from typing import Any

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
from esteira.workflow.entendimento import DependenciasEntendimento
from esteira.workflow.grafo import criar_workflow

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
    """API completa (lifespan incluído) com o grafo da F05 sobre modelo e diretório falsos.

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


# --- grafo da F05 montado com os falsos ---

CARLA_JSON = (
    '{"tipo": "admissao", "pessoa": "Carla Mendes", "time": "risco",'
    ' "cargo": "engenheiro-de-software", "nivel": "pleno"}'
)


def montar_workflow(config: Config, *respostas, llm=None, diretorio=None):
    """Grafo real da F05 com `LlmFalso` (respostas na ordem) e `DiretorioFalso`."""
    return criar_workflow(
        DependenciasEntendimento(
            gravador=GravadorTrilha(config.caminho_banco),
            abrir_diretorio=diretorio or DiretorioFalso(),
            extrator=criar_extrator(llm or LlmFalso(list(respostas))),
        )
    )
