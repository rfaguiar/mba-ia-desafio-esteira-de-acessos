"""Vocabulário fechado das etapas gravadas na trilha de auditoria."""

from enum import StrEnum


class Etapa(StrEnum):
    # Etapas de negócio, gravadas explicitamente pelo executor e pelos nós (F05–F07).
    PEDIDO_RECEBIDO = "pedido_recebido"
    PEDIDO_EXTRAIDO = "pedido_extraido"
    CONSULTA_DIRETORIO = "consulta_diretorio"
    PERGUNTA_RH = "pergunta_rh"
    RESPOSTA_RH = "resposta_rh"
    ACESSOS_CALCULADOS = "acessos_calculados"
    ACESSOS_ENCONTRADOS = "acessos_encontrados"
    APROVACAO_SOLICITADA = "aprovacao_solicitada"
    DECISAO_GESTOR = "decisao_gestor"
    CHAMADA_SISTEMA = "chamada_sistema"
    ACESSO_CONCLUIDO = "acesso_concluido"
    PEDIDO_CONCLUIDO = "pedido_concluido"
    PEDIDO_FALHOU = "pedido_falhou"
    # Etapas gravadas pelo `PluginTrilha` a partir do Runner do ADK.
    NO_EXECUTADO = "no_executado"
    FERRAMENTA_CHAMADA = "ferramenta_chamada"
    ERRO_EXECUCAO = "erro_execucao"
