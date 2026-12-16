from datetime import datetime

from esteira.sistemas.modelos import Desfecho, Tentativa, agora_iso


def _tentativa(numero: int = 1, decisao: str = "sucesso") -> Tentativa:
    return Tentativa(
        sistema="email",
        operacao="criar_conta",
        recurso="carla.mendes@nimbus.dev",
        numero=numero,
        status=201,
        erro=None,
        inicio="2026-12-15T21:00:00.100-03:00",
        fim="2026-12-15T21:00:00.900-03:00",
        decisao=decisao,
    )


def test_agora_iso_tem_fuso_e_milissegundos():
    horario = datetime.fromisoformat(agora_iso())

    assert horario.utcoffset() is not None
    assert horario.microsecond % 1000 == 0


def test_desfecho_sucesso_depende_do_resultado():
    assert Desfecho("email", "x", "criado", ()).sucesso
    assert Desfecho("email", "x", "ja_existia", ()).sucesso
    assert Desfecho("email", "x", "nao_encontrado", ()).sucesso
    assert not Desfecho("email", "x", "falhou", (), "motivo").sucesso


def test_desfecho_as_dict_inclui_tentativas():
    desfecho = Desfecho("email", "carla.mendes@nimbus.dev", "criado", (_tentativa(),))

    dados = desfecho.as_dict()

    assert dados == {
        "sistema": "email",
        "recurso": "carla.mendes@nimbus.dev",
        "resultado": "criado",
        "motivo": None,
        "tentativas": [_tentativa().as_dict()],
    }
    assert dados["tentativas"][0]["numero"] == 1
    assert dados["tentativas"][0]["decisao"] == "sucesso"
