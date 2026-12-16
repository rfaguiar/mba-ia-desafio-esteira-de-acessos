"""Conferidor do README: seções, garantias, arquivos, funções e trechos."""

from scripts.avaliador.readme import conferir_readme, referencias_de_garantias, secoes

CODIGO = '''"""Módulo de exemplo."""


def calcular(time, nivel):
    acessos = []
    for item in time:
        acessos.append(item)

    return acessos


def criar_nos():
    class Interno:
        pass

    async def pedir(ctx):
        if ctx:
            yield "pausa"

    return pedir
'''


def _garantia(numero, caminho="pkg/modulo.py", funcao="calcular", trecho=None):
    trecho = trecho or "def calcular(time, nivel):\n    acessos = []"
    return (
        f"### Garantia {numero} — Título {numero}\n\n"
        f"**Onde:** [{caminho}]({caminho}), função `{funcao}`\n\n"
        f"```python\n{trecho}\n```\n\n"
        "**Por que não depende do modelo:** porque é código.\n\n"
    )


def _readme(garantias=None, sem=None):
    garantias = garantias if garantias is not None else [_garantia(n) for n in range(1, 6)]
    blocos = {
        "Arquitetura": "Texto.\n\n```mermaid\ngraph TD\n## falso titulo\n```\n",
        "Garantias": "".join(garantias),
        "Como rodar": "uv sync\n",
        "Limitações do ADK": "Nenhuma.\n",
    }
    partes = ["# Esteira\n\nVeja o [DESAFIO.md](DESAFIO.md).\n"]
    partes += [f"## {titulo}\n\n{corpo}" for titulo, corpo in blocos.items() if titulo != sem]
    return "\n".join(partes)


def _raiz(tmp_path):
    (tmp_path / "pkg").mkdir()
    (tmp_path / "pkg" / "modulo.py").write_text(CODIGO, encoding="utf-8")
    return tmp_path


def test_secoes_ignora_titulos_dentro_de_blocos_de_codigo():
    assert list(secoes(_readme())) == [
        "Arquitetura",
        "Garantias",
        "Como rodar",
        "Limitações do ADK",
    ]


def test_readme_valido_sem_problemas(tmp_path):
    assert conferir_readme(_readme(), _raiz(tmp_path)) == []


def test_referencias_de_garantias_extrai_caminho_funcao_e_trecho():
    garantias = referencias_de_garantias(_readme())
    assert [g.numero for g in garantias] == [1, 2, 3, 4, 5]
    referencia = garantias[0].referencias[0]
    assert referencia.caminho == "pkg/modulo.py"
    assert referencia.funcao == "calcular"
    assert "acessos = []" in referencia.trecho


def test_garantia_com_duas_referencias(tmp_path):
    dupla = _garantia(1) + (
        "**Onde:** [pkg/modulo.py](pkg/modulo.py), função `criar_nos`\n\n"
        "```python\ndef criar_nos():\n```\n"
    )
    texto = _readme([dupla] + [_garantia(n) for n in range(2, 6)])
    assert len(referencias_de_garantias(texto)[0].referencias) == 2
    assert conferir_readme(texto, _raiz(tmp_path)) == []


def test_readme_sem_secao(tmp_path):
    problemas = conferir_readme(_readme(sem="Garantias"), _raiz(tmp_path))
    assert any("Garantias" in p for p in problemas)


def test_readme_sem_link_para_o_desafio(tmp_path):
    texto = _readme().replace("[DESAFIO.md](DESAFIO.md)", "o enunciado")
    assert any("DESAFIO.md" in p for p in conferir_readme(texto, _raiz(tmp_path)))


def test_readme_menos_de_cinco_garantias(tmp_path):
    problemas = conferir_readme(_readme([_garantia(n) for n in range(1, 5)]), _raiz(tmp_path))
    assert any("5" in p for p in problemas)


def test_readme_garantia_sem_porque(tmp_path):
    sem_porque = _garantia(1).replace("**Por que não depende do modelo:**", "Motivo:")
    texto = _readme([sem_porque] + [_garantia(n) for n in range(2, 6)])
    assert any(
        "Por que não depende do modelo" in p for p in conferir_readme(texto, _raiz(tmp_path))
    )


def test_readme_garantia_sem_referencia(tmp_path):
    vazia = "### Garantia 1 — Vazia\n\n**Por que não depende do modelo:** x.\n\n"
    texto = _readme([vazia] + [_garantia(n) for n in range(2, 6)])
    assert any("Garantia 1" in p for p in conferir_readme(texto, _raiz(tmp_path)))


def test_readme_arquivo_inexistente(tmp_path):
    texto = _readme(
        [_garantia(1, caminho="pkg/nao_existe.py")] + [_garantia(n) for n in range(2, 6)]
    )
    problemas = conferir_readme(texto, _raiz(tmp_path))
    assert any("pkg/nao_existe.py" in p for p in problemas)


def test_readme_funcao_nao_definida(tmp_path):
    texto = _readme([_garantia(1, funcao="sumiu")] + [_garantia(n) for n in range(2, 6)])
    problemas = conferir_readme(texto, _raiz(tmp_path))
    assert any("sumiu" in p for p in problemas)


def test_readme_funcao_aninhada_e_async(tmp_path):
    trecho = "async def pedir(ctx):\n    if ctx:"
    texto = _readme(
        [_garantia(1, funcao="pedir", trecho=trecho), _garantia(2, funcao="Interno", trecho=trecho)]
        + [_garantia(n) for n in range(3, 6)]
    )
    assert conferir_readme(texto, _raiz(tmp_path)) == []


def test_readme_trecho_com_indentacao_diferente(tmp_path):
    trecho = "async def pedir(ctx):\nif ctx:\n            yield 'pausa'".replace("'", '"')
    texto = _readme(
        [_garantia(1, funcao="pedir", trecho=trecho)] + [_garantia(n) for n in range(2, 6)]
    )
    assert conferir_readme(texto, _raiz(tmp_path)) == []


def test_readme_trecho_ignora_linhas_vazias(tmp_path):
    trecho = "for item in time:\n    acessos.append(item)\nreturn acessos"
    texto = _readme([_garantia(1, trecho=trecho)] + [_garantia(n) for n in range(2, 6)])
    assert conferir_readme(texto, _raiz(tmp_path)) == []


def test_readme_trecho_inexistente(tmp_path):
    trecho = "def calcular(time, nivel):\n    acessos = {}"
    texto = _readme([_garantia(1, trecho=trecho)] + [_garantia(n) for n in range(2, 6)])
    problemas = conferir_readme(texto, _raiz(tmp_path))
    assert any("trecho" in p for p in problemas)


def test_readme_trecho_fora_de_ordem(tmp_path):
    trecho = "acessos = []\ndef calcular(time, nivel):"
    texto = _readme([_garantia(1, trecho=trecho)] + [_garantia(n) for n in range(2, 6)])
    assert conferir_readme(texto, _raiz(tmp_path))


def test_readme_trecho_com_corte(tmp_path):
    trecho = "def calcular(time, nivel):\n    ...\n    return acessos"
    texto = _readme([_garantia(1, trecho=trecho)] + [_garantia(n) for n in range(2, 6)])
    assert conferir_readme(texto, _raiz(tmp_path)) == []


def test_readme_corte_nao_aceita_partes_invertidas(tmp_path):
    trecho = "return acessos\n...\ndef calcular(time, nivel):"
    texto = _readme([_garantia(1, trecho=trecho)] + [_garantia(n) for n in range(2, 6)])
    assert conferir_readme(texto, _raiz(tmp_path))
