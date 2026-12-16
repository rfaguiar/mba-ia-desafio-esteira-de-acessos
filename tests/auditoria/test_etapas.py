from esteira.auditoria import Etapa

ETAPAS_DO_PRD = {
    "pedido_recebido",
    "pedido_extraido",
    "consulta_diretorio",
    "pergunta_rh",
    "resposta_rh",
    "acessos_calculados",
    "acessos_encontrados",
    "aprovacao_solicitada",
    "decisao_gestor",
    "chamada_sistema",
    "acesso_concluido",
    "pedido_concluido",
    "pedido_falhou",
}
ETAPAS_DO_PLUGIN = {"no_executado", "ferramenta_chamada", "erro_execucao"}


def test_etapas_do_prd_existem():
    assert {etapa.value for etapa in Etapa} == ETAPAS_DO_PRD | ETAPAS_DO_PLUGIN


def test_etapa_e_texto():
    assert Etapa.PEDIDO_EXTRAIDO == "pedido_extraido"
    assert str(Etapa.CHAMADA_SISTEMA) == "chamada_sistema"
