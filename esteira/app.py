"""Composição da esteira: Runner ADK com sessões persistidas."""

from google.adk import Runner, Workflow
from google.adk.sessions import DatabaseSessionService

from esteira.config import Config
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
