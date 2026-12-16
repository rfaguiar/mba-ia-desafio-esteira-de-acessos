"""Relatório markdown de uma execução do roteiro do avaliador."""

from collections.abc import Iterable
from dataclasses import dataclass, field

OCULTO = "***"


@dataclass
class Conferencia:
    """Uma verificação de um passo, com uma evidência curta."""

    descricao: str
    ok: bool
    evidencia: str = ""


@dataclass
class ResultadoPasso:
    numero: int
    titulo: str
    conferencias: list[Conferencia] = field(default_factory=list)
    duracao: float = 0.0

    @property
    def ok(self) -> bool:
        return bool(self.conferencias) and all(c.ok for c in self.conferencias)


@dataclass
class Execucao:
    origem: str
    ref: str
    sha: str
    modelo: str
    inicio: str
    fim: str = ""
    passos: list[ResultadoPasso] = field(default_factory=list)
    clone: str = ""
    avisos: list[str] = field(default_factory=list)
    erro: str | None = None

    @property
    def ok(self) -> bool:
        return self.erro is None and len(self.passos) == 12 and all(p.ok for p in self.passos)


def _celula(texto: str) -> str:
    return " ".join(str(texto).split()).replace("|", "\\|")


def montar_relatorio(execucao: Execucao, segredos: Iterable[str] = ()) -> str:
    """O texto markdown do relatório; cada valor de `segredos` vira `***`."""
    total = len(execucao.passos)
    passaram = sum(1 for p in execucao.passos if p.ok)
    linhas = [
        f"# Verificação do fluxo do avaliador — {execucao.inicio}",
        "",
        f"- Origem: `{execucao.origem}` · Ref: `{execucao.ref}` · SHA: `{execucao.sha}`",
        f"- Modelo: `{execucao.modelo}`",
        f"- Início: {execucao.inicio} · Fim: {execucao.fim}",
    ]
    if execucao.clone:
        linhas.append(f"- Clone: `{execucao.clone}`")
    linhas.append(f"- Resultado: **{passaram}/{total} passos ok**")
    if execucao.erro:
        linhas.append(f"- Erro: {_celula(execucao.erro)}")
    linhas += ["", "| Passo | Título | Resultado | Duração |", "|---|---|---|---|"]
    for passo in execucao.passos:
        resultado = "ok" if passo.ok else "falhou"
        linhas.append(
            f"| {passo.numero} | {_celula(passo.titulo)} | {resultado} | {passo.duracao:.0f} s |"
        )
    for passo in execucao.passos:
        linhas += ["", f"## Passo {passo.numero} — {passo.titulo}", ""]
        for c in passo.conferencias:
            marca = "ok" if c.ok else "FALHOU"
            evidencia = f" — {_celula(c.evidencia)}" if c.evidencia else ""
            linhas.append(f"- [{marca}] {_celula(c.descricao)}{evidencia}")
    if execucao.avisos:
        linhas += ["", "## Avisos", ""]
        linhas += [f"- {_celula(a)}" for a in execucao.avisos]
    texto = "\n".join(linhas) + "\n"
    for segredo in segredos:
        if segredo:
            texto = texto.replace(segredo, OCULTO)
    return texto
