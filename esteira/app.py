"""Composição da esteira: Runner ADK com sessões persistidas e a API FastAPI."""

import io
import sys
from collections.abc import AsyncIterator, Sequence
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial

import uvicorn
from fastapi import FastAPI
from google.adk import Runner, Workflow
from google.adk.plugins.base_plugin import BasePlugin
from google.adk.sessions import DatabaseSessionService

from esteira.agente import criar_extrator
from esteira.api.erros import registrar_handlers
from esteira.api.rotas import router
from esteira.auditoria import GravadorTrilha, PluginTrilha
from esteira.config import Config, ConfigInvalida, aplicar_credenciais_gemini, carregar_config
from esteira.diretorio import abrir_diretorio
from esteira.persistencia import BancoIndisponivel, RepositorioPedidos, preparar_banco
from esteira.politica import Politica, carregar_politica
from esteira.sistemas import Sistemas
from esteira.workflow.desligamento import DependenciasDesligamento
from esteira.workflow.entendimento import DependenciasEntendimento
from esteira.workflow.executor import ServicoPedidos
from esteira.workflow.grafo import criar_app_adk, criar_workflow
from esteira.workflow.provisionamento import DependenciasProvisionamento

HOST = "127.0.0.1"
PORTA = 8000


def url_sessoes(config: Config) -> str:
    """URL do SQLAlchemy para o mesmo arquivo SQLite dos pedidos e da trilha."""
    return f"sqlite+aiosqlite:///{config.caminho_banco.resolve().as_posix()}"


def criar_workflow_real(
    config: Config, gravador: GravadorTrilha, sistemas: Sistemas, politica: Politica
) -> Workflow:
    """Grafo com o diretório pelo MCP, o extrator no modelo de `MODELO_AGENTE` e os
    quatro sistemas da Nimbus, compartilhados pela admissão e pelo desligamento."""
    aplicar_credenciais_gemini(config)
    return criar_workflow(
        DependenciasEntendimento(
            gravador=gravador,
            abrir_diretorio=partial(abrir_diretorio, config.nimbus_diretorio_url),
            extrator=criar_extrator(config.modelo_agente),
        ),
        DependenciasProvisionamento(gravador=gravador, sistemas=sistemas, politica=politica),
        DependenciasDesligamento(gravador=gravador, sistemas=sistemas, politica=politica),
    )


def criar_runner(config: Config, workflow: Workflow, plugins: Sequence[BasePlugin] = ()) -> Runner:
    """Runner do `App` retomável com sessões ADK persistidas no banco da esteira."""
    return Runner(
        app=criar_app_adk(workflow, plugins),
        session_service=DatabaseSessionService(db_url=url_sessoes(config)),
    )


def criar_api(config: Config, workflow: Workflow | None = None) -> FastAPI:
    """API com ciclo de vida que prepara o banco e monta o serviço de pedidos.

    Sem `workflow` injetado (testes injetam um com modelo, diretório e sistemas
    falsos), usa o grafo real: abre o cliente `httpx` dos sistemas e carrega a
    política aqui, e fecha o cliente no desligamento da API.
    """

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        preparar_banco(config.caminho_banco)
        gravador = GravadorTrilha(config.caminho_banco)
        async with AsyncExitStack() as pilha:
            grafo = workflow
            if grafo is None:
                sistemas = await pilha.enter_async_context(Sistemas.de_config(config))
                grafo = criar_workflow_real(config, gravador, sistemas, carregar_politica())
            runner = criar_runner(config, grafo, plugins=[PluginTrilha(gravador)])
            pilha.push_async_callback(runner.close)
            app.state.servico = ServicoPedidos(
                runner, RepositorioPedidos(config.caminho_banco), gravador
            )
            yield

    app = FastAPI(title="Esteira de acessos da Nimbus", lifespan=ciclo_de_vida)
    registrar_handlers(app)
    app.include_router(router)
    return app


def main() -> None:
    """Entry point `uv run esteira-api`: valida config e banco antes de subir o uvicorn."""
    try:
        config = carregar_config()
        preparar_banco(config.caminho_banco)
    except (ConfigInvalida, BancoIndisponivel) as erro:
        # No Windows o stderr redirecionado usaria cp1252; a mensagem sai em UTF-8.
        if isinstance(sys.stderr, io.TextIOWrapper):
            sys.stderr.reconfigure(encoding="utf-8")
        print(erro, file=sys.stderr)
        raise SystemExit(1) from None
    uvicorn.run(criar_api(config), host=HOST, port=PORTA)
