from esteira.workflow.grafo import MOTIVO_PROVISORIO, criar_app_adk, no_provisorio


def test_no_provisorio_devolve_falhou():
    assert no_provisorio("qualquer") == {"situacao": "falhou", "motivo": MOTIVO_PROVISORIO}


def test_app_adk_e_retomavel():
    app = criar_app_adk()

    assert app.name == "esteira"
    assert app.resumability_config.is_resumable is True
    assert app.root_agent.name == "esteira"
