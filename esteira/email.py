"""Regra do endereço de e-mail: primeiro nome + "." + último sobrenome."""

import re
import unicodedata

DOMINIO = "nimbus.dev"

_FORA_DO_ENDERECO = re.compile(r"[^a-z0-9]")


class NomeInvalido(ValueError):
    """O nome não tem ao menos duas partes depois da normalização."""


def gerar_email(nome: str) -> str:
    """Ex.: "José da Silva Souza" → "jose.souza@nimbus.dev".

    Acentos saem por NFKD; em cada parte fica só `[a-z0-9]`, o que remove
    apóstrofo e hífen. Nome com menos de duas partes não gera endereço.
    """
    sem_acentos = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode()
    partes = [_FORA_DO_ENDERECO.sub("", parte) for parte in sem_acentos.lower().split()]
    partes = [parte for parte in partes if parte]
    if len(partes) < 2:
        raise NomeInvalido(nome)
    return f"{partes[0]}.{partes[-1]}@{DOMINIO}"
