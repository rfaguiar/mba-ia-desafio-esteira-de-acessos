from contextlib import asynccontextmanager
from pathlib import Path

import pytest
from mcp.types import CallToolResult, TextContent

import esteira.diretorio.cliente as modulo
from esteira.diretorio.cliente import ClienteDiretorio, DiretorioIndisponivel, abrir_diretorio


class SessaoRoteirizada:
    def __init__(self, *respostas):
        self.respostas = list(respostas)
        self.chamadas = []

    async def call_tool(self, name, arguments=None):
        self.chamadas.append((name, arguments))
        resposta = self.respostas.pop(0)
        if isinstance(resposta, BaseException):
            raise resposta
        return resposta


def _ok(conteudo):
    return CallToolResult(content=[], structuredContent=conteudo)


async def test_consultar_time_le_structured_content():
    risco = {"encontrado": True, "id": "risco", "nome": "Risco"}
    sessao = SessaoRoteirizada(_ok(risco))
    consultas = []
    cliente = ClienteDiretorio(sessao, lambda *args: consultas.append(args))

    resultado = await cliente.consultar_time("Risco")

    assert resultado == risco
    assert sessao.chamadas == [("consultar_time", {"nome_ou_id": "Risco"})]
    assert consultas == [("consultar_time", {"nome_ou_id": "Risco"}, risco)]


async def test_quatro_ferramentas_com_argumentos():
    sessao = SessaoRoteirizada(*[_ok({"x": 1})] * 4)
    cliente = ClienteDiretorio(sessao)

    await cliente.listar_times()
    await cliente.listar_cargos()
    await cliente.consultar_time("dados")
    await cliente.consultar_colaborador("Marcos Vieira")

    assert sessao.chamadas == [
        ("listar_times", {}),
        ("listar_cargos", {}),
        ("consultar_time", {"nome_ou_id": "dados"}),
        ("consultar_colaborador", {"nome_ou_email": "Marcos Vieira"}),
    ]


@pytest.mark.parametrize(
    "erro", [OSError("recusado"), ExceptionGroup("grupo", [ConnectionError("caiu")])]
)
async def test_falha_de_conexao_vira_diretorio_indisponivel(erro):
    consultas = []
    cliente = ClienteDiretorio(SessaoRoteirizada(erro), lambda *a: consultas.append(a))

    with pytest.raises(DiretorioIndisponivel):
        await cliente.listar_times()
    assert consultas == []


@pytest.mark.parametrize(
    "resultado",
    [
        CallToolResult(content=[TextContent(type="text", text="erro")], isError=True),
        CallToolResult(content=[], structuredContent=None),
    ],
)
async def test_is_error_vira_diretorio_indisponivel(resultado):
    cliente = ClienteDiretorio(SessaoRoteirizada(resultado))

    with pytest.raises(DiretorioIndisponivel):
        await cliente.listar_cargos()


async def test_abrir_diretorio_fora_do_ar_vira_indisponivel():
    """A guarda de rede recusa a conexão, que chega ao cliente como falha de conexão."""
    with pytest.raises(DiretorioIndisponivel):
        async with abrir_diretorio("http://localhost:8765/mcp") as diretorio:
            await diretorio.listar_times()


def test_nao_le_arquivo_do_diretorio():
    raiz = Path(__file__).resolve().parents[2]
    proibido = "diretorio" + ".json"
    for pasta in ("esteira", "scripts"):
        for arquivo in (raiz / pasta).rglob("*.py"):
            assert proibido not in arquivo.read_text("utf-8"), arquivo


async def test_erro_do_corpo_sobe_como_esta(monkeypatch):
    @asynccontextmanager
    async def transporte_falso(url):
        yield None, None, None

    class SessaoFalsa:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def initialize(self):
            return None

    monkeypatch.setattr(modulo, "streamable_http_client", transporte_falso)
    monkeypatch.setattr(modulo, "ClientSession", SessaoFalsa)

    with pytest.raises(ValueError, match="bug do nó"):
        async with abrir_diretorio("http://diretorio.teste/mcp"):
            raise ValueError("bug do nó")
