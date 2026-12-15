import ast
from pathlib import Path

PACOTE = Path(__file__).resolve().parent.parent / "esteira"


def _modulos_importados(arquivo: Path) -> set[str]:
    arvore = ast.parse(arquivo.read_text("utf-8"), filename=str(arquivo))
    modulos = set()
    for no in ast.walk(arvore):
        if isinstance(no, ast.Import):
            modulos.update(alias.name for alias in no.names)
        elif isinstance(no, ast.ImportFrom) and no.module:
            modulos.add(no.module)
    return modulos


def test_esteira_nao_importa_nimbus():
    arquivos = sorted(PACOTE.rglob("*.py"))
    assert arquivos

    violacoes = [
        f"{arquivo.relative_to(PACOTE.parent)}: {modulo}"
        for arquivo in arquivos
        for modulo in _modulos_importados(arquivo)
        if modulo == "nimbus" or modulo.startswith("nimbus.")
    ]

    assert violacoes == []
