"""Roteiro do avaliador (passos 1 a 12 do `DESAFIO.md`) num clone limpo.

Trata a esteira como caixa-preta: HTTP, `nimbus-verificar` como subprocesso e
leitura de arquivos do clone. Não importa nada de `esteira` nem de `nimbus`.
"""

# Primeiro commit do fork: o `HEAD` do repositório base `devfullcycle/...`.
COMMIT_BASE = "9acdff9"

PASTAS_PROTEGIDAS = ("dados", "nimbus", "testes")

PORTA_API = 8000
PORTA_SISTEMAS = 8100
PORTA_DIRETORIO = 8765
PORTAS = (PORTA_API, PORTA_SISTEMAS, PORTA_DIRETORIO)

URL_API = f"http://localhost:{PORTA_API}"
URL_SISTEMAS = f"http://localhost:{PORTA_SISTEMAS}"

# Acessos sensíveis de `dados/politica.json` (Plataforma sênior).
SENSIVEIS = {"times_github": "infraestrutura", "papeis_nuvem": "deploy-producao"}

GESTORA_PLATAFORMA = "Sofia Arantes"

PEDIDO_CARLA = (
    "Admissão da Carla Mendes, engenheira de software plena no time de Risco, início em 10/03."
)
PEDIDO_RODRIGO = "Admissão do Rodrigo Salles como analista de produto pleno, começa semana que vem."
RESPOSTA_TIME_INEXISTENTE = "É do time Jurídico"
RESPOSTA_TIME_DADOS = "É do time de Dados"
PEDIDO_BEATRIZ = (
    "Admissão da Beatriz Nunes, engenheira de software sênior no time de Plataforma, "
    "entra dia 01/04."
)
PEDIDO_TIAGO = "Admissão do Tiago Prado, engenheiro de software sênior no time de Plataforma."
PEDIDO_RENATA = "Admissão da Renata Duarte, analista de produto júnior no time de Pagamentos."
PEDIDO_DESLIGAMENTO_MARCOS = "Desligamento do Marcos Vieira, último dia 30/04."
PEDIDO_DESLIGAMENTO_PRISCILA = "Desligamento da Priscila Alencar."

FALHAS_PASSO_8 = {
    "chat": {"modo": "indisponivel", "vezes": 3},
    "nuvem": {"modo": "grava_e_falha", "vezes": 1},
}
FALHAS_PASSO_9 = {"chat": {"modo": "nenhum"}, "nuvem": {"modo": "nenhum"}}
FALHAS_PASSO_10 = {"email": {"modo": "indisponivel", "vezes": 2}}

# Acessos iniciais do Marcos depois do `POST /admin/reset` (passo 1).
ESTADO_INICIAL_MARCOS = {
    "email": True,
    "times_github": ["pagamentos"],
    "canais": [
        {"canal": "avisos", "registros": 1},
        {"canal": "geral", "registros": 1},
        {"canal": "pagamentos", "registros": 1},
    ],
    "papeis_nuvem": [
        {"papel": "deploy-homolog", "atribuicoes": 1},
        {"papel": "deploy-producao", "atribuicoes": 1},
        {"papel": "leitura-basica", "atribuicoes": 1},
        {"papel": "pagamentos-leitura", "atribuicoes": 1},
    ],
}
