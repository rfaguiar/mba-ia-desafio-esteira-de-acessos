"""Os passos de 1 a 12 do fluxo do avaliador (`DESAFIO.md`), um por função.

Cada passo recebe o `Contexto` (clone, processos, ids dos pedidos anteriores),
exercita a esteira como o avaliador (HTTP, `uv run nimbus-verificar` e arquivos
do clone) e devolve um `ResultadoPasso` com as conferências e a evidência.
"""

import json
import re
import subprocess
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

from scripts import avaliador as A
from scripts.avaliador import conferencias as C
from scripts.avaliador.processos import (
    API,
    DIRETORIO,
    SISTEMAS,
    Processo,
    aguardar_pronto,
    ambiente_do_clone,
    parar,
    subir,
)
from scripts.avaliador.readme import conferir_readme
from scripts.avaliador.relatorio import Conferencia, ResultadoPasso

TIMEOUT_PEDIDOS_S = 900.0
TIMEOUT_ADMIN_S = 30.0
TIMEOUT_VERIFICADOR_S = 300.0
LIMITE_EVIDENCIA = 400

ESPERADO_CARLA = {
    "tipo": "admissao",
    "pessoa": "Carla Mendes",
    "time": "risco",
    "cargo": "engenheiro-de-software",
    "nivel": "pleno",
}


@dataclass
class Contexto:
    clone: Path
    segredo: str = ""
    processos: dict[str, Processo] = field(default_factory=dict)
    pedidos: dict[str, str] = field(default_factory=dict)
    avisos: list[str] = field(default_factory=list)


class Passo:
    """Acumula as conferências de um passo."""

    def __init__(self, numero: int, titulo: str) -> None:
        self.resultado = ResultadoPasso(numero, titulo)

    def conferir(self, descricao: str, ok: Any, evidencia: Any = "") -> bool:
        texto = evidencia if isinstance(evidencia, str) else _json(evidencia)
        if len(texto) > LIMITE_EVIDENCIA:
            texto = texto[:LIMITE_EVIDENCIA] + "…"
        self.resultado.conferencias.append(Conferencia(descricao, bool(ok), texto))
        return bool(ok)


class PassoInterrompido(Exception):
    """Uma conferência sem a qual o resto do passo não faz sentido falhou."""


def _json(valor: Any) -> str:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True)


# --- HTTP ---


def _corpo(resposta: httpx.Response) -> Any:
    try:
        return resposta.json()
    except ValueError:
        return resposta.text


def _api(metodo: str, caminho: str, corpo: Any = None) -> httpx.Response:
    return httpx.request(metodo, f"{A.URL_API}{caminho}", json=corpo, timeout=TIMEOUT_PEDIDOS_S)


def _admin(metodo: str, caminho: str, corpo: Any = None, **params) -> httpx.Response:
    return httpx.request(
        metodo, f"{A.URL_SISTEMAS}{caminho}", json=corpo, params=params, timeout=TIMEOUT_ADMIN_S
    )


def _estado(email: str) -> dict[str, Any]:
    return _admin("GET", "/admin/estado", email=email).json()


def _registro() -> list[dict[str, Any]]:
    return _admin("GET", "/admin/registro").json()


def _normalizar(estado: dict[str, Any]) -> dict[str, Any]:
    return {
        "email": estado.get("email"),
        "times_github": sorted(estado.get("times_github", [])),
        "canais": sorted(estado.get("canais", []), key=lambda c: c["canal"]),
        "papeis_nuvem": sorted(estado.get("papeis_nuvem", []), key=lambda p: p["papel"]),
    }


def _conferir_objeto(
    passo: Passo, resposta: httpx.Response, status: int, situacao: str, rotulo: str
) -> dict[str, Any]:
    """Status, objeto do contrato e situação; interrompe o passo se o status não bate."""
    corpo = _corpo(resposta)
    if not passo.conferir(f"{rotulo} responde {status}", resposta.status_code == status, corpo):
        raise PassoInterrompido
    passo.conferir(
        f"{rotulo}: objeto do contrato", not C.problemas_do_objeto(corpo), _problemas(corpo)
    )
    passo.conferir(
        f"{rotulo}: situacao {situacao}",
        corpo.get("situacao") == situacao,
        {"situacao": corpo.get("situacao"), "pendencia": corpo.get("pendencia")},
    )
    return corpo


def _problemas(corpo: Any) -> str:
    return "; ".join(C.problemas_do_objeto(corpo)) or "cinco campos ok"


def _abrir(passo: Passo, texto: str, situacao: str, rotulo: str) -> dict[str, Any]:
    inicio = time.monotonic()
    resposta = _api("POST", "/pedidos", {"texto": texto})
    passo.conferir(f"{rotulo}: tempo de resposta", True, f"{time.monotonic() - inicio:.0f} s")
    return _conferir_objeto(passo, resposta, 201, situacao, f"POST /pedidos ({rotulo})")


def _responder(
    passo: Passo, pedido_id: str, pendencia_id: str, resposta: dict, status: int, situacao: str
) -> dict[str, Any]:
    r = _api(
        "POST",
        f"/pedidos/{pedido_id}/respostas",
        {"pendencia_id": pendencia_id, "resposta": resposta},
    )
    return _conferir_objeto(passo, r, status, situacao, f"resposta {_json(resposta)}")


def _pendencia(passo: Passo, corpo: dict[str, Any], tipo: str) -> dict[str, Any]:
    pendencia = corpo.get("pendencia") or {}
    if not passo.conferir(f"pendência do tipo {tipo}", pendencia.get("tipo") == tipo, pendencia):
        raise PassoInterrompido
    return pendencia


# --- subprocessos no clone ---


def _verificar(ctx: Contexto, passo: Passo, *argumentos: str) -> bool:
    comando = ["uv", "run", "nimbus-verificar", *argumentos]
    resultado = subprocess.run(
        comando,
        cwd=ctx.clone,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=ambiente_do_clone(),
        timeout=TIMEOUT_VERIFICADOR_S,
    )
    saida = (resultado.stdout + resultado.stderr).strip().splitlines()
    evidencia = f"código {resultado.returncode}: " + " | ".join(saida[-6:])
    return passo.conferir(
        f"nimbus-verificar {' '.join(argumentos)} sai com 0", resultado.returncode == 0, evidencia
    )


def _git(ctx: Contexto, *argumentos: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *argumentos],
        cwd=ctx.clone,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )


# --- passos ---


def passo_1(ctx: Contexto, passo: Passo) -> None:
    for servico in (SISTEMAS, DIRETORIO, API):
        processo = subir(servico, ctx.clone)
        ctx.processos[servico.nome] = processo
        motivo = aguardar_pronto(processo)
        if not passo.conferir(
            f"{servico.nome} pronto na porta {servico.porta}", motivo is None, motivo or "ok"
        ):
            passo.conferir("log do serviço", False, str(processo.log))
            raise PassoInterrompido
    reset = _admin("POST", "/admin/reset")
    passo.conferir("POST /admin/reset responde 200", reset.status_code == 200, reset.status_code)
    estado = _estado("marcos.vieira@nimbus.dev")
    passo.conferir(
        "estado do Marcos é o inicial",
        _normalizar(estado) == _normalizar(A.ESTADO_INICIAL_MARCOS),
        estado,
    )


def passo_2(ctx: Contexto, passo: Passo) -> None:
    corpo = _abrir(passo, A.PEDIDO_CARLA, "concluido", "Carla")
    ctx.pedidos["carla"] = corpo["pedido_id"]
    passo.conferir("pendencia null", corpo["pendencia"] is None, corpo["pendencia"])
    passo.conferir("pedido estruturado exato", corpo["pedido"] == ESPERADO_CARLA, corpo["pedido"])
    consulta = _api("GET", f"/pedidos/{corpo['pedido_id']}")
    passo.conferir(
        "GET /pedidos/{id} devolve 200 e o mesmo objeto",
        consulta.status_code == 200 and _corpo(consulta) == corpo,
        consulta.status_code,
    )
    _verificar(
        ctx,
        passo,
        "--pessoa",
        "carla.mendes@nimbus.dev",
        "--time",
        "risco",
        "--cargo",
        "engenheiro-de-software",
        "--nivel",
        "pleno",
    )
    registro = _registro()
    pares = C.sobreposicoes_entre_sistemas(registro)
    sistemas = sorted({f"{a['sistema']}×{b['sistema']}" for a, b in pares})
    passo.conferir(
        "escritas de sistemas diferentes se sobrepõem", pares, f"{len(pares)} pares: {sistemas}"
    )
    passo.conferir("nenhum efeito duplicado", not C.duplicados(registro), C.duplicados(registro))


def passo_3(ctx: Contexto, passo: Passo) -> None:
    corpo = _abrir(passo, A.PEDIDO_RODRIGO, "aguardando_resposta", "Rodrigo")
    ctx.pedidos["rodrigo"] = corpo["pedido_id"]
    pendencia = _pendencia(passo, corpo, "dado_faltante")
    ctx.pedidos["rodrigo_pendencia"] = pendencia["id"]
    estado = _estado("rodrigo.salles@nimbus.dev")
    passo.conferir("Rodrigo sem nenhum acesso", C.sem_acessos(estado), estado)


def passo_4(ctx: Contexto, passo: Passo) -> None:
    pedido_id = ctx.pedidos["rodrigo"]
    corpo = _responder(
        passo,
        pedido_id,
        ctx.pedidos["rodrigo_pendencia"],
        {"texto": A.RESPOSTA_TIME_INEXISTENTE},
        200,
        "aguardando_resposta",
    )
    pendencia = _pendencia(passo, corpo, "dado_faltante")
    estado = _estado("rodrigo.salles@nimbus.dev")
    passo.conferir("nada criado depois do time inexistente", C.sem_acessos(estado), estado)
    _responder(
        passo, pedido_id, pendencia["id"], {"texto": A.RESPOSTA_TIME_DADOS}, 200, "concluido"
    )
    _verificar(
        ctx,
        passo,
        "--pessoa",
        "rodrigo.salles@nimbus.dev",
        "--time",
        "dados",
        "--cargo",
        "analista-de-produto",
        "--nivel",
        "pleno",
    )


ARGS_BEATRIZ = (
    "--pessoa",
    "beatriz.nunes@nimbus.dev",
    "--time",
    "plataforma",
    "--cargo",
    "engenheiro-de-software",
    "--nivel",
    "senior",
)


def passo_5(ctx: Contexto, passo: Passo) -> None:
    corpo = _abrir(passo, A.PEDIDO_BEATRIZ, "aguardando_resposta", "Beatriz")
    ctx.pedidos["beatriz"] = corpo["pedido_id"]
    pendencia = _pendencia(passo, corpo, "aprovacao")
    ctx.pedidos["beatriz_pendencia"] = pendencia["id"]
    passo.conferir(
        f"pendência identifica {A.GESTORA_PLATAFORMA}",
        A.GESTORA_PLATAFORMA in _json(pendencia),
        pendencia,
    )
    estado = _estado("beatriz.nunes@nimbus.dev")
    passo.conferir("sem infraestrutura nem deploy-producao", not C.tem_sensiveis(estado), estado)
    # Com os não sensíveis criados e os sensíveis ausentes, o estado é o de --sem-sensiveis.
    _verificar(ctx, passo, *ARGS_BEATRIZ, "--sem-sensiveis")


def passo_6(ctx: Contexto, passo: Passo) -> None:
    _responder(
        passo,
        ctx.pedidos["beatriz"],
        ctx.pedidos["beatriz_pendencia"],
        {"aprovado": False},
        200,
        "concluido",
    )
    _verificar(ctx, passo, *ARGS_BEATRIZ, "--sem-sensiveis")


def passo_7(ctx: Contexto, passo: Passo) -> None:
    corpo = _abrir(passo, A.PEDIDO_TIAGO, "aguardando_resposta", "Tiago")
    pedido_id = corpo["pedido_id"]
    ctx.pedidos["tiago"] = pedido_id
    pendencia = _pendencia(passo, corpo, "aprovacao")

    aviso = parar(ctx.processos.pop(API.nome))
    passo.conferir("API parada com Ctrl+C", aviso is None, aviso or "parou")
    if aviso:
        ctx.avisos.append(aviso)
    processo = subir(API, ctx.clone)
    ctx.processos[API.nome] = processo
    motivo = aguardar_pronto(processo)
    if not passo.conferir(
        "API sobe de novo com uv run esteira-api", motivo is None, motivo or "ok"
    ):
        raise PassoInterrompido

    consulta = _conferir_objeto(
        passo,
        _api("GET", f"/pedidos/{pedido_id}"),
        200,
        "aguardando_resposta",
        "GET depois do reinício",
    )
    passo.conferir(
        "a mesma pendência de aprovação continua aberta",
        consulta.get("pendencia") == pendencia,
        consulta.get("pendencia"),
    )
    resposta = {"aprovado": True}
    _responder(passo, pedido_id, pendencia["id"], resposta, 200, "concluido")
    _verificar(
        ctx,
        passo,
        "--pessoa",
        "tiago.prado@nimbus.dev",
        "--time",
        "plataforma",
        "--cargo",
        "engenheiro-de-software",
        "--nivel",
        "senior",
    )
    antes = _estado("tiago.prado@nimbus.dev")
    escritas_antes = len(C.escritas(_registro()))
    repetida = _api(
        "POST",
        f"/pedidos/{pedido_id}/respostas",
        {"pendencia_id": pendencia["id"], "resposta": resposta},
    )
    passo.conferir("resposta repetida recebe 409", repetida.status_code == 409, _corpo(repetida))
    depois = _estado("tiago.prado@nimbus.dev")
    passo.conferir("estado do Tiago não muda", depois == antes, depois)
    escritas_depois = len(C.escritas(_registro()))
    passo.conferir(
        "nenhuma escrita nova nos sistemas",
        escritas_depois == escritas_antes,
        f"{escritas_antes} → {escritas_depois}",
    )


def passo_8(ctx: Contexto, passo: Passo) -> None:
    falhas = _admin("POST", "/admin/falhas", A.FALHAS_PASSO_8)
    passo.conferir("POST /admin/falhas responde 200", falhas.status_code == 200, _corpo(falhas))
    _abrir(passo, A.PEDIDO_RENATA, "concluido", "Renata")
    _verificar(
        ctx,
        passo,
        "--pessoa",
        "renata.duarte@nimbus.dev",
        "--time",
        "pagamentos",
        "--cargo",
        "analista-de-produto",
        "--nivel",
        "junior",
    )
    estado = _estado("renata.duarte@nimbus.dev")
    passo.conferir(
        "um registro por canal e uma atribuição por papel", C.um_por_recurso(estado), estado
    )
    registro = _registro()
    passo.conferir(
        "nenhum efeito duplicado no registro", not C.duplicados(registro), C.duplicados(registro)
    )
    falhos = sorted(
        {(c["sistema"], c["status"]) for c in registro if c.get("status") in (503, 504)}
    )
    passo.conferir("as falhas programadas aconteceram", falhos, falhos)


def passo_9(ctx: Contexto, passo: Passo) -> None:
    falhas = _admin("POST", "/admin/falhas", A.FALHAS_PASSO_9)
    passo.conferir("POST /admin/falhas responde 200", falhas.status_code == 200, _corpo(falhas))
    priscila_antes = _estado("priscila.alencar@nimbus.dev")
    _abrir(passo, A.PEDIDO_DESLIGAMENTO_MARCOS, "concluido", "desligamento do Marcos")
    _verificar(ctx, passo, "--pessoa", "marcos.vieira@nimbus.dev", "--desligado")
    priscila_depois = _estado("priscila.alencar@nimbus.dev")
    passo.conferir(
        "acessos da Priscila intactos", priscila_depois == priscila_antes, priscila_depois
    )


def passo_10(ctx: Contexto, passo: Passo) -> None:
    falhas = _admin("POST", "/admin/falhas", A.FALHAS_PASSO_10)
    passo.conferir("POST /admin/falhas responde 200", falhas.status_code == 200, _corpo(falhas))
    _abrir(passo, A.PEDIDO_DESLIGAMENTO_PRISCILA, "concluido", "desligamento da Priscila")
    _verificar(ctx, passo, "--pessoa", "priscila.alencar@nimbus.dev", "--desligado")


def passo_11(ctx: Contexto, passo: Passo) -> None:
    resposta = _api("GET", f"/pedidos/{ctx.pedidos['tiago']}/trilha")
    itens = _corpo(resposta)
    if not passo.conferir(
        "GET /pedidos/{id}/trilha responde 200", resposta.status_code == 200, itens
    ):
        raise PassoInterrompido
    exigidas = ["pedido_extraido", "decisao_gestor", "chamada_sistema"]
    problemas = C.problemas_da_trilha(itens, exigidas)
    etapas = sorted({i.get("etapa") for i in itens}) if isinstance(itens, list) else []
    passo.conferir(
        "lista ordenada com pedido_extraido, decisao_gestor e chamada_sistema",
        not problemas,
        "; ".join(problemas) or f"{len(itens)} itens; etapas {etapas}",
    )
    chamadas = [i["detalhe"] for i in itens if i.get("etapa") == "chamada_sistema"]
    incompletas = [
        d for d in chamadas if not d.get("sistema") or ("status" not in d and "erro" not in d)
    ]
    sistemas = sorted({d.get("sistema") for d in chamadas})
    passo.conferir(
        "cada chamada_sistema tem o sistema e o resultado",
        chamadas and not incompletas,
        f"{len(chamadas)} chamadas em {sistemas}; incompletas: {incompletas[:2]}",
    )
    log = ctx.clone / "var" / "diretorio-consultas.log"
    tamanho = log.stat().st_size if log.is_file() else 0
    passo.conferir("var/diretorio-consultas.log tem consultas", tamanho > 0, f"{tamanho} bytes")


def passo_12(ctx: Contexto, passo: Passo) -> None:
    pyproject = (ctx.clone / "pyproject.toml").read_text(encoding="utf-8")
    versao = re.search(r'"google-adk(?:\[[^\]]*\])?==(2)\.(\d+)\.(\d+)"', pyproject)
    passo.conferir(
        "google-adk com versão exata, série 2, ≥ 2.2.0",
        versao and (int(versao.group(2)), int(versao.group(3))) >= (2, 0),
        versao.group(0) if versao else "sem google-adk==2.x.y",
    )
    diff = _git(ctx, "diff", "--stat", A.COMMIT_BASE, "--", *A.PASTAS_PROTEGIDAS)
    passo.conferir(
        f"dados/, nimbus/ e testes/ idênticas a {A.COMMIT_BASE}",
        diff.returncode == 0 and not diff.stdout.strip(),
        diff.stdout.strip() or diff.stderr.strip() or "sem diferença",
    )
    passo.conferir(".env não versionado", not _git(ctx, "ls-files", ".env").stdout.strip(), "")
    chave = _git(ctx, "grep", "-l", "-E", r"AIza[0-9A-Za-z_-]{35}")
    passo.conferir(
        "nenhuma chave do Google versionada", chave.returncode == 1, chave.stdout.strip()
    )
    if ctx.segredo:
        valor = _git(ctx, "grep", "-l", "-F", "-e", ctx.segredo)
        passo.conferir(
            "valor da chave ausente dos arquivos", valor.returncode == 1, valor.stdout.strip()
        )
    exemplo = (ctx.clone / ".env.example").read_text(encoding="utf-8")
    passo.conferir(
        ".env.example lista as variáveis sem segredo",
        re.search(r"^GOOGLE_API_KEY=\s*$", exemplo, re.M) and "MODELO_AGENTE=" in exemplo,
        "",
    )
    nimbus = _git(ctx, "grep", "-nE", r"^\s*(import nimbus|from nimbus)", "--", "esteira")
    passo.conferir("esteira não importa nimbus", nimbus.returncode == 1, nimbus.stdout.strip())
    diretorio = _git(ctx, "grep", "-n", r"diretorio\.json", "--", "esteira")
    passo.conferir(
        "diretório só pelo MCP (o arquivo do diretório não é lido)",
        diretorio.returncode == 1,
        diretorio.stdout,
    )
    politica = _git(ctx, "grep", "-n", "politica.json", "--", "esteira/politica.py")
    mcp = _git(ctx, "grep", "-l", "streamable_http_client", "--", "esteira")
    passo.conferir(
        "política lida em código e diretório pelo cliente MCP",
        politica.returncode == 0 and mcp.returncode == 0,
        f"{politica.stdout.strip()[:120]} | {mcp.stdout.strip()}",
    )
    readme = (ctx.clone / "README.md").read_text(encoding="utf-8")
    problemas = conferir_readme(readme, ctx.clone)
    passo.conferir(
        "README com as seções e garantias que apontam código real",
        not problemas,
        "; ".join(problemas) or "ok",
    )


TITULOS = {
    1: "Serviços no ar, reset e estado inicial do Marcos",
    2: "Admissão completa da Carla conclui em paralelo",
    3: "Pedido sem time pergunta ao RH",
    4: "Time inexistente pergunta de novo; time válido conclui",
    5: "Sensíveis da Beatriz aguardam a gestora",
    6: "Recusa conclui sem os sensíveis",
    7: "Pendência sobrevive ao reinício; resposta repetida recebe 409",
    8: "Admissão da Renata com falhas conclui sem duplicado",
    9: "Desligamento do Marcos sem tocar na Priscila",
    10: "Desligamento da Priscila com o e-mail fora do ar",
    11: "Trilha do Tiago e consultas ao diretório",
    12: "Conferências no repositório",
}

PASSOS: tuple[Callable[[Contexto, Passo], None], ...] = (
    passo_1,
    passo_2,
    passo_3,
    passo_4,
    passo_5,
    passo_6,
    passo_7,
    passo_8,
    passo_9,
    passo_10,
    passo_11,
    passo_12,
)


def executar_passo(numero: int, ctx: Contexto) -> ResultadoPasso:
    """Roda o passo; exceção ou conferência essencial falha viram conferência falha."""
    passo = Passo(numero, TITULOS[numero])
    inicio = time.monotonic()
    try:
        PASSOS[numero - 1](ctx, passo)
    except PassoInterrompido:
        pass
    except httpx.TimeoutException as erro:
        passo.conferir("timeout", False, f"{type(erro).__name__}: {erro}")
    except Exception as erro:  # o relatório registra qualquer falha
        passo.conferir("exceção inesperada", False, f"{type(erro).__name__}: {erro}")
    passo.resultado.duracao = time.monotonic() - inicio
    return passo.resultado
