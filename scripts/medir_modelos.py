"""Mede latência e acerto do agente extrator em modelos Gemini candidatos.

Uso (a partir da raiz, com `uv run nimbus-diretorio` no ar e o `.env` preenchido):

    uv run python scripts/medir_modelos.py gemini-3.5-flash-lite gemini-3.5-flash

Para cada modelo, roda o entendimento real da esteira (diretório pelo MCP e
extração pelo modelo, sem tocar nos sistemas) nos 4 pedidos de admissão do
roteiro do avaliador, com um banco temporário. Compara o pedido obtido com o
esperado e grava a tabela em
`docs/F05-agente-extrator-e-conferencia-no-diretorio/medicao-modelos.md`.
Gasta uma chamada ao modelo por pedido (mais as repetições, se houver).
"""

import asyncio
import sys
import tempfile
import time
from dataclasses import dataclass, replace
from datetime import datetime
from functools import partial
from pathlib import Path

from esteira.agente import criar_extrator
from esteira.app import criar_runner
from esteira.auditoria import Etapa, GravadorTrilha
from esteira.config import aplicar_credenciais_gemini, carregar_config
from esteira.diretorio import abrir_diretorio
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.entendimento import DependenciasEntendimento
from esteira.workflow.executor import ServicoPedidos
from esteira.workflow.grafo import criar_workflow

RAIZ = Path(__file__).resolve().parent.parent
RELATORIO = RAIZ / "docs" / "F05-agente-extrator-e-conferencia-no-diretorio" / "medicao-modelos.md"


@dataclass(frozen=True)
class Caso:
    nome: str
    texto: str
    esperado: dict[str, str | None]
    situacao: str  # situação esperada nesta feature (fim provisório ou pausa)


def _admissao(pessoa: str, time: str | None, cargo: str, nivel: str) -> dict[str, str | None]:
    return {"tipo": "admissao", "pessoa": pessoa, "time": time, "cargo": cargo, "nivel": nivel}


CASOS = [
    Caso(
        "Carla",
        "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03.",
        _admissao("Carla Mendes", "risco", "engenheiro-de-software", "pleno"),
        "falhou",
    ),
    Caso(
        "Rodrigo",
        "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem.",
        _admissao("Rodrigo Salles", None, "analista-de-produto", "pleno"),
        "aguardando_resposta",
    ),
    Caso(
        "Beatriz",
        "Admissão da Beatriz Nunes, engenheira de software sênior no time de Plataforma, "
        "entra dia 01/04.",
        _admissao("Beatriz Nunes", "plataforma", "engenheiro-de-software", "senior"),
        "falhou",
    ),
    Caso(
        "Renata",
        "Admissão da Renata Duarte, analista de produto júnior no time de Pagamentos.",
        _admissao("Renata Duarte", "pagamentos", "analista-de-produto", "junior"),
        "falhou",
    ),
]


@dataclass
class Resultado:
    modelo: str
    caso: Caso
    segundos: float
    situacao: str
    pedido: dict
    tentativas_extraidas: int
    motivo: str

    @property
    def acertou(self) -> bool:
        return self.pedido == self.caso.esperado and self.situacao == self.caso.situacao


async def medir_modelo(modelo: str, pasta: Path) -> list[Resultado]:
    config = carregar_config()
    aplicar_credenciais_gemini(config)
    banco = pasta / f"{modelo}.db"
    preparar_banco(banco)
    gravador = GravadorTrilha(banco)
    dependencias = DependenciasEntendimento(
        gravador=gravador,
        abrir_diretorio=partial(abrir_diretorio, config.nimbus_diretorio_url),
        extrator=criar_extrator(modelo),
    )
    runner = criar_runner(
        replace(config, caminho_banco=banco),
        criar_workflow(dependencias),
    )
    servico = ServicoPedidos(runner, RepositorioPedidos(banco), gravador)
    resultados = []
    try:
        for numero, caso in enumerate(CASOS, start=1):
            pedido_id = f"medicao-{numero}"
            inicio = time.perf_counter()
            registro = await servico.executar_pedido(pedido_id, caso.texto)
            segundos = time.perf_counter() - inicio
            trilha = gravador.listar(pedido_id)
            extraidos = sum(1 for item in trilha if item["etapa"] == Etapa.PEDIDO_EXTRAIDO)
            falhas = [i["detalhe"]["motivo"] for i in trilha if i["etapa"] == Etapa.PEDIDO_FALHOU]
            resultados.append(
                Resultado(
                    modelo,
                    caso,
                    segundos,
                    registro.situacao,
                    registro.pedido,
                    extraidos,
                    falhas[-1] if falhas else "",
                )
            )
            print(f"{modelo} {caso.nome}: {segundos:.1f}s {registro.situacao} {registro.pedido}")
    finally:
        await runner.close()
    return resultados


def _celula(texto: str) -> str:
    return texto.replace("|", "\\|").replace("\n", " ")


def relatorio(resultados: list[Resultado], modelos: list[str]) -> str:
    gerado = f"{datetime.now().astimezone():%Y-%m-%d %H:%M %z}"
    linhas = [
        "# Medição de modelos do agente extrator (F05)",
        "",
        f"Gerado por `scripts/medir_modelos.py` em {gerado}.",
        "Uma rodada por pedido e modelo, com o diretório real pelo MCP e sem tocar nos sistemas.",
        "O acerto compara o `pedido` obtido com o esperado e a situação desta feature",
        "(`falhou` pelo fim provisório; `aguardando_resposta` no pedido sem time).",
        "",
        "| Modelo | Pedido | Latência (s) | Situação | Acertou | Pedido obtido / motivo |",
        "|---|---|---|---|---|---|",
    ]
    for r in resultados:
        obtido = (
            ", ".join(f"{k}={v}" for k, v in r.pedido.items())
            if r.tentativas_extraidas
            else r.motivo
        )
        linhas.append(
            f"| `{r.modelo}` | {r.caso.nome} | {r.segundos:.1f} | {r.situacao} | "
            f"{'sim' if r.acertou else 'não'} | {_celula(obtido)} |"
        )
    linhas += ["", "## Resumo", "", "| Modelo | Acertos | Latência média (s) |", "|---|---|---|"]
    for modelo in modelos:
        do_modelo = [r for r in resultados if r.modelo == modelo]
        acertos = sum(r.acertou for r in do_modelo)
        media = sum(r.segundos for r in do_modelo) / len(do_modelo)
        linhas.append(f"| `{modelo}` | {acertos}/{len(do_modelo)} | {media:.1f} |")
    return "\n".join(linhas) + "\n"


async def principal(modelos: list[str]) -> None:
    resultados: list[Resultado] = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as pasta:
        for modelo in modelos:
            resultados += await medir_modelo(modelo, Path(pasta))
    RELATORIO.write_text(relatorio(resultados, modelos), encoding="utf-8")
    print(f"Relatório em {RELATORIO.relative_to(RAIZ)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("uso: uv run python scripts/medir_modelos.py <modelo> [<modelo> ...]")
    asyncio.run(principal(sys.argv[1:]))
