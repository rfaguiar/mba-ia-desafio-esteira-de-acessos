import pytest

from esteira.diretorio import DiretorioIndisponivel, Falta, conferir_pedido, montar_mensagem
from tests.conftest import DiretorioFalso


def _extraido(**campos):
    base = {"tipo": None, "pessoa": None, "time": None, "cargo": None, "nivel": None}
    return {**base, **campos}


CARLA = _extraido(
    tipo="admissao",
    pessoa="Carla Mendes",
    time="risco",
    cargo="engenheiro-de-software",
    nivel="pleno",
)
RODRIGO_SEM_TIME = _extraido(
    tipo="admissao", pessoa="Rodrigo Salles", cargo="analista-de-produto", nivel="pleno"
)


@pytest.fixture
def diretorio(diretorio_falso):
    return diretorio_falso.cliente()


async def test_admissao_completa_valida(diretorio):
    conferencia = await conferir_pedido(CARLA, None, diretorio)

    assert conferencia.completo is True
    assert conferencia.faltantes == []
    assert conferencia.pedido == CARLA
    assert conferencia.gestor == {"nome": "Otávio Lins", "email": "otavio.lins@nimbus.dev"}
    assert conferencia.email is None
    assert conferencia.mensagem == ""


async def test_admissao_normaliza_nomes(diretorio):
    extraido = _extraido(
        tipo="Admissão",
        pessoa="Beatriz Nunes",
        time="time de Plataforma",
        cargo="engenheira de software",
        nivel="Sênior",
    )

    conferencia = await conferir_pedido(extraido, None, diretorio)

    assert conferencia.completo is True
    assert conferencia.pedido == {
        "tipo": "admissao",
        "pessoa": "Beatriz Nunes",
        "time": "plataforma",
        "cargo": "engenheiro-de-software",
        "nivel": "senior",
    }


async def test_admissao_sem_time_pede_time(diretorio):
    conferencia = await conferir_pedido(RODRIGO_SEM_TIME, None, diretorio)

    assert conferencia.completo is False
    assert conferencia.faltantes == [Falta("time")]
    assert conferencia.pedido == {**RODRIGO_SEM_TIME, "time": None}
    assert "Rodrigo Salles" in conferencia.mensagem
    for nome in ("Pagamentos", "Risco", "Plataforma", "Dados"):
        assert nome in conferencia.mensagem


async def test_time_inexistente_vira_falta_com_valor_citado(diretorio):
    extraido = {**RODRIGO_SEM_TIME, "time": "Jurídico"}

    conferencia = await conferir_pedido(extraido, None, diretorio)

    assert conferencia.faltantes == [Falta("time", "Jurídico")]
    assert conferencia.pedido["time"] is None
    assert '"Jurídico" não existe' in conferencia.mensagem
    assert "Dados" in conferencia.mensagem


async def test_cargo_e_nivel_trocados_nao_passam(diretorio):
    extraido = {**CARLA, "cargo": "pleno", "nivel": "engenheiro-de-software"}

    conferencia = await conferir_pedido(extraido, None, diretorio)

    assert [falta.campo for falta in conferencia.faltantes] == ["cargo", "nivel"]
    assert conferencia.pedido["cargo"] is None
    assert conferencia.pedido["nivel"] is None


async def test_cargo_inexistente_cita_cargos_disponiveis(diretorio):
    conferencia = await conferir_pedido({**CARLA, "cargo": "advogado"}, None, diretorio)

    assert conferencia.faltantes == [Falta("cargo", "advogado")]
    assert "Analista de produto" in conferencia.mensagem


async def test_varios_faltantes_numa_pergunta(diretorio):
    extraido = {**RODRIGO_SEM_TIME, "nivel": None}

    conferencia = await conferir_pedido(extraido, None, diretorio)

    assert [falta.campo for falta in conferencia.faltantes] == ["time", "nivel"]
    assert "time" in conferencia.mensagem
    assert "nível" in conferencia.mensagem


async def test_desligamento_encontra_email(diretorio):
    extraido = _extraido(tipo="desligamento", pessoa="Marcos Vieira")

    conferencia = await conferir_pedido(extraido, None, diretorio)

    assert conferencia.completo is True
    assert conferencia.email == "marcos.vieira@nimbus.dev"
    assert conferencia.gestor is None
    assert conferencia.pedido == {**extraido}


async def test_desligamento_pessoa_inexistente(diretorio):
    extraido = _extraido(tipo="desligamento", pessoa="Fulano Inexistente da Silva")

    conferencia = await conferir_pedido(extraido, None, diretorio)

    assert conferencia.completo is False
    assert conferencia.faltantes == [Falta("pessoa", "Fulano Inexistente da Silva")]
    assert "Não encontrei" in conferencia.mensagem
    assert conferencia.pedido["pessoa"] is None


@pytest.mark.parametrize("tipo", [None, "transferência"])
async def test_tipo_ausente_pede_tipo(diretorio, tipo):
    conferencia = await conferir_pedido({**CARLA, "tipo": tipo}, None, diretorio)

    assert [falta.campo for falta in conferencia.faltantes] == ["tipo"]
    assert "admissão ou de desligamento" in conferencia.mensagem


async def test_pessoa_sem_sobrenome_pede_nome_completo(diretorio):
    conferencia = await conferir_pedido({**CARLA, "pessoa": "Carla"}, None, diretorio)

    assert [falta.campo for falta in conferencia.faltantes] == ["pessoa"]


async def test_fusao_mantem_campo_validado(diretorio):
    anterior = {**RODRIGO_SEM_TIME}
    nova = _extraido(time="Dados")

    conferencia = await conferir_pedido(nova, anterior, diretorio)

    assert conferencia.completo is True
    assert conferencia.pedido == {**RODRIGO_SEM_TIME, "time": "dados"}


async def test_fusao_novo_valor_valido_vale(diretorio):
    anterior = {**CARLA}

    conferencia = await conferir_pedido({**CARLA, "time": "dados"}, anterior, diretorio)

    assert conferencia.pedido["time"] == "dados"


async def test_diretorio_indisponivel_propaga():
    diretorio = DiretorioFalso(falhar=True).cliente()

    with pytest.raises(DiretorioIndisponivel):
        await conferir_pedido(CARLA, None, diretorio)


async def test_consultas_avisadas(diretorio_falso):
    consultas = []
    diretorio = diretorio_falso.cliente(lambda *args: consultas.append(args[0]))

    await conferir_pedido(CARLA, None, diretorio)

    assert "consultar_time" in consultas
    assert "listar_cargos" in consultas


def test_montar_mensagem_sem_pessoa():
    mensagem = montar_mensagem([Falta("time")], None, ["Risco", "Dados"])

    assert mensagem == "Qual é o time da pessoa? Times disponíveis: Risco, Dados."
