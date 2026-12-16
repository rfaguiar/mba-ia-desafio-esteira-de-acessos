"""Relatório markdown da execução do roteiro."""

from scripts.avaliador.relatorio import Conferencia, Execucao, ResultadoPasso, montar_relatorio


def _execucao(passos, **extra):
    return Execucao(
        origem="C:/repo",
        ref="HEAD",
        sha="abc1234",
        modelo="gemini-x",
        inicio="2026-12-16T18:00:00Z",
        fim="2026-12-16T18:20:00Z",
        passos=passos,
        **extra,
    )


def _passos():
    return [
        ResultadoPasso(1, "Ambiente limpo", [Conferencia("reset responde 200", True, "200")], 95.4),
        ResultadoPasso(
            2,
            "Admissão da Carla",
            [Conferencia("verificador sai com 0", False, "saiu com 1: faltou canal")],
            30.0,
        ),
    ]


def test_relatorio_tabela_de_passos():
    texto = montar_relatorio(_execucao(_passos()))
    assert "| 1 | Ambiente limpo | ok | 95 s |" in texto
    assert "| 2 | Admissão da Carla | falhou | 30 s |" in texto
    assert "1/2 passos ok" in texto


def test_relatorio_cabecalho_com_origem_ref_sha_e_modelo():
    texto = montar_relatorio(_execucao(_passos()))
    assert "`C:/repo`" in texto
    assert "`HEAD`" in texto
    assert "`abc1234`" in texto
    assert "`gemini-x`" in texto


def test_relatorio_lista_conferencias_e_evidencias():
    texto = montar_relatorio(_execucao(_passos()))
    assert "reset responde 200" in texto
    assert "saiu com 1: faltou canal" in texto


def test_relatorio_registra_erro_e_avisos():
    texto = montar_relatorio(_execucao([], erro="clone falhou", avisos=["API morta à força"]))
    assert "clone falhou" in texto
    assert "API morta à força" in texto
    assert "0/0 passos ok" in texto


def test_resultado_passo_ok_so_com_todas_as_conferencias():
    assert _passos()[0].ok is True
    assert _passos()[1].ok is False
    assert ResultadoPasso(3, "vazio", [], 0).ok is False


def test_relatorio_nao_vaza_chave():
    chave = "chave-secreta-de-teste-123"
    passos = [ResultadoPasso(1, "Ambiente", [Conferencia(f"log {chave}", True, chave)], 1)]
    texto = montar_relatorio(_execucao(passos, avisos=[chave]), segredos=[chave])
    assert chave not in texto
    assert "***" in texto
