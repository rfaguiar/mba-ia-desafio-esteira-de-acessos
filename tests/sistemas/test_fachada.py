import httpx

from esteira.config import Config
from esteira.sistemas import PoliticaRetentativa, Sistemas
from esteira.sistemas.chat import ClienteChat
from esteira.sistemas.email import ClienteEmail
from esteira.sistemas.github import ClienteGithub
from esteira.sistemas.nuvem import ClienteNuvem


def _config(tmp_path, url="http://sistemas.exemplo:8100"):
    return Config(
        google_api_key="chave-falsa",
        modelo_agente="modelo-falso",
        nimbus_sistemas_url=url,
        nimbus_diretorio_url="http://localhost:8765/mcp",
        caminho_banco=tmp_path / "esteira.db",
    )


async def test_de_config_usa_url_e_timeout(tmp_path):
    async with Sistemas.de_config(_config(tmp_path)) as sistemas:
        assert str(sistemas.http.base_url) == "http://sistemas.exemplo:8100"
        assert sistemas.http.timeout == httpx.Timeout(30.0)
        assert sistemas.politica == PoliticaRetentativa()
        assert isinstance(sistemas.email, ClienteEmail)
        assert isinstance(sistemas.github, ClienteGithub)
        assert isinstance(sistemas.chat, ClienteChat)
        assert isinstance(sistemas.nuvem, ClienteNuvem)
        clientes = (sistemas.email, sistemas.github, sistemas.chat, sistemas.nuvem)
        assert all(c.http is sistemas.http and c.politica is sistemas.politica for c in clientes)


async def test_de_config_com_politica_ajusta_timeout(tmp_path):
    politica = PoliticaRetentativa(timeout_s=1.0)

    async with Sistemas.de_config(_config(tmp_path), politica=politica) as sistemas:
        assert sistemas.politica is politica
        assert sistemas.http.timeout == httpx.Timeout(1.0)


async def test_de_config_com_transport_usa_o_sistema_falso(tmp_path, falso, dormir_falso):
    falso.programar("POST", "/email/contas", (201, {"email": "carla.mendes@nimbus.dev"}))
    politica = PoliticaRetentativa(dormir=dormir_falso)
    transport = httpx.MockTransport(falso)

    async with Sistemas.de_config(
        _config(tmp_path), politica=politica, transport=transport
    ) as sistemas:
        desfecho = await sistemas.email.criar("carla.mendes@nimbus.dev")

    assert desfecho.resultado == "criado"
    assert str(falso.requisicoes[0].url) == "http://sistemas.exemplo:8100/email/contas"


async def test_async_with_fecha_cliente(tmp_path):
    async with Sistemas.de_config(_config(tmp_path)) as sistemas:
        assert not sistemas.http.is_closed

    assert sistemas.http.is_closed


async def test_aclose_fecha_cliente(tmp_path):
    sistemas = Sistemas.de_config(_config(tmp_path))

    await sistemas.aclose()

    assert sistemas.http.is_closed
