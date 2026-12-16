"""Gate: o README da entrega aponta arquivos, funções e trechos que existem."""

from pathlib import Path

from scripts.avaliador.readme import conferir_readme, referencias_de_garantias, secoes

RAIZ = Path(__file__).resolve().parents[1]
README = (RAIZ / "README.md").read_text(encoding="utf-8")


def _referencias(numero: int) -> set[tuple[str, str]]:
    garantia = next(g for g in referencias_de_garantias(README) if g.numero == numero)
    return {(r.caminho, r.funcao) for r in garantia.referencias}


def test_readme_real_sem_problemas():
    assert conferir_readme(README, RAIZ) == []


def test_readme_nao_e_mais_o_enunciado():
    assert not README.startswith("# Acesso na medida")
    assert "DESAFIO.md" in README


def test_readme_cita_f06_e_f07():
    assert ("esteira/workflow/provisionamento.py", "pedir_aprovacao") in _referencias(2)
    assert ("esteira/workflow/grafo.py", "criar_workflow") in _referencias(4)
    assert any(caminho == "esteira/workflow/desligamento.py" for caminho, _ in _referencias(5))


def test_arquitetura_tem_o_grafo_em_mermaid():
    arquitetura = secoes(README)["Arquitetura"]
    assert "```mermaid" in arquitetura
    for no in ("calcular_acessos", "pedir_aprovacao", "juntar", "planejar_revogacao"):
        assert no in arquitetura


def test_como_rodar_basta_para_subir_tudo():
    como_rodar = secoes(README)["Como rodar"]
    exemplo = (RAIZ / ".env.example").read_text(encoding="utf-8")
    variaveis = [
        linha.lstrip("# ").split("=", 1)[0]
        for linha in exemplo.splitlines()
        if "=" in linha and linha.lstrip("# ").split("=", 1)[0].isupper()
    ]
    assert variaveis
    for variavel in variaveis:
        assert f"`{variavel}`" in como_rodar
    for trecho in (
        "Python 3.12",
        "uv",
        "uv sync",
        "uv run nimbus-sistemas",
        "uv run nimbus-diretorio",
        "uv run esteira-api",
        "http://localhost:8000",
        "gemini-3.5-flash-lite",
        "gemini-3.8-flash",
        "uv run python scripts/fluxo_avaliador.py",
    ):
        assert trecho in como_rodar
