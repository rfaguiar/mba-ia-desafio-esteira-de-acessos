"""O próprio `NimbusFalso` segue a semântica dos sistemas que os testes da F06 assumem."""

import httpx

from tests.conftest import NimbusFalso, sistemas_sobre

EMAIL = "carla.mendes@nimbus.dev"


async def _http(nimbus: NimbusFalso) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        base_url="http://sistemas.teste", transport=httpx.MockTransport(nimbus)
    )


async def test_escrita_repetida_sem_idempotencia_e_duplicado(nimbus):
    async with await _http(nimbus) as http:
        await http.post("/nuvem/papeis", json={"email": EMAIL, "papel": "leitura-basica"})
        await http.post("/nuvem/papeis", json={"email": EMAIL, "papel": "leitura-basica"})
        await http.post("/chat/canais/geral/membros", json={"email": EMAIL})
        await http.post("/chat/canais/geral/membros", json={"email": EMAIL})

    assert [c["efeito"] for c in nimbus.escritas()] == ["criado", "duplicado"] * 2
    assert nimbus.estado(EMAIL)["nuvem"] == {"leitura-basica": 2}


async def test_chat_com_mesma_chave_nao_duplica(nimbus):
    chave = {"Idempotency-Key": "p1:geral:" + EMAIL}
    async with await _http(nimbus) as http:
        primeira = await http.post(
            "/chat/canais/geral/membros", json={"email": EMAIL}, headers=chave
        )
        segunda = await http.post(
            "/chat/canais/geral/membros", json={"email": EMAIL}, headers=chave
        )

    assert (primeira.status_code, segunda.status_code) == (201, 200)
    assert nimbus.estado(EMAIL)["chat"] == {"geral": 1}


async def test_email_recusa_duplicado_e_github_e_idempotente(nimbus):
    async with await _http(nimbus) as http:
        assert (await http.post("/email/contas", json={"email": EMAIL})).status_code == 201
        assert (await http.post("/email/contas", json={"email": EMAIL})).status_code == 409
        await http.put(f"/github/times/risco/membros/{EMAIL}")
        segunda = await http.put(f"/github/times/risco/membros/{EMAIL}")

    assert segunda.json() == {"ja_era_membro": True}
    assert nimbus.estado(EMAIL)["github"] == ["risco"]


async def test_falhas_afetam_so_escritas(nimbus):
    nimbus.programar_falha("chat", "indisponivel", 1)
    nimbus.programar_falha("nuvem", "grava_e_falha", 1)
    async with await _http(nimbus) as http:
        assert (await http.get("/chat/canais/geral/membros")).status_code == 200
        chat = await http.post("/chat/canais/geral/membros", json={"email": EMAIL})
        nuvem = await http.post("/nuvem/papeis", json={"email": EMAIL, "papel": "leitura-basica"})
        depois = await http.post("/chat/canais/geral/membros", json={"email": EMAIL})

    assert (chat.status_code, nuvem.status_code, depois.status_code) == (503, 504, 201)
    assert nimbus.estado(EMAIL) == {
        "email": False,
        "github": [],
        "chat": {"geral": 1},
        "nuvem": {"leitura-basica": 1},
    }


async def test_clientes_reais_sobre_o_falso_reconciliam_o_504(nimbus):
    nimbus.programar_falha("nuvem", "grava_e_falha", 1)
    async with sistemas_sobre(nimbus) as sistemas:
        desfecho = await sistemas.nuvem.atribuir(EMAIL, "leitura-basica")

    assert desfecho.resultado == "criado"
    assert nimbus.estado(EMAIL)["nuvem"] == {"leitura-basica": 1}
    assert all(c["efeito"] != "duplicado" for c in nimbus.registro)


async def test_latencia_registra_intervalo(nimbus):
    nimbus.latencia = 0.05
    async with await _http(nimbus) as http:
        await http.post("/email/contas", json={"email": EMAIL})

    chamada = nimbus.escritas("email")[0]
    assert chamada["fim"] - chamada["inicio"] >= 0.04
