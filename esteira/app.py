"""Composição da esteira: Runner ADK com sessões persistidas e a API FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from google.adk import Runner, Workflow
from google.adk.sessions import DatabaseSessionService

from esteira.api.erros import registrar_handlers
from esteira.api.rotas import router
from esteira.config import Config
from esteira.persistencia import RepositorioPedidos, preparar_banco
from esteira.workflow.executor import ServicoPedidos
from esteira.workflow.grafo import criar_app_adk


def url_sessoes(config: Config) -> str:
    """URL do SQLAlchemy para o mesmo arquivo SQLite dos pedidos e da trilha."""
    return f"sqlite+aiosqlite:///{config.caminho_banco.resolve().as_posix()}"


def criar_runner(config: Config, workflow: Workflow | None = None) -> Runner:
    """Runner do `App` retomável com sessões ADK persistidas no banco da esteira."""
    return Runner(
        app=criar_app_adk(workflow),
        session_service=DatabaseSessionService(db_url=url_sessoes(config)),
    )


def criar_api(config: Config, workflow: Workflow | None = None) -> FastAPI:
    """API com ciclo de vida que prepara o banco e monta o serviço de pedidos."""

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI) -> AsyncIterator[None]:
        preparar_banco(config.caminho_banco)
        runner = criar_runner(config, workflow)
        app.state.servico = ServicoPedidos(
            runner, RepositorioPedidos(config.caminho_banco), config.caminho_banco
        )
        try:
            yield
        finally:
            await runner.close()

    app = FastAPI(title="Esteira de acessos da Nimbus", lifespan=ciclo_de_vida)
    registrar_handlers(app)
    app.include_router(router)
    return app
