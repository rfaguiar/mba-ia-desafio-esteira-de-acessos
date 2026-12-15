"""Clientes idempotentes dos quatro sistemas da Nimbus (e-mail, GitHub, chat, nuvem)."""

from esteira.sistemas.fachada import Sistemas
from esteira.sistemas.modelos import Desfecho, Tentativa
from esteira.sistemas.retentativa import PoliticaRetentativa

__all__ = ["Desfecho", "PoliticaRetentativa", "Sistemas", "Tentativa"]
