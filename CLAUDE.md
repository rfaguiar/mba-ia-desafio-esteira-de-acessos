# CLAUDE.md

As regras do projeto, a stack, a estrutura e o fluxo de trabalho estão em
`AGENTS.md`, que vale para qualquer agente. Leia e siga:

@AGENTS.md

## Específico do Claude Code

- As skills do fluxo estão em `.claude/skills/`; acione conforme a tabela da
  seção 12 do `AGENTS.md`, sem carregá-las antecipadamente.
- Para código ADK, use `adk-agent-builder` e `adk-architecture` e confirme a API
  na versão instalada antes de escrever. Não siga o fluxo do `agents-cli`
  (seção 3 do `AGENTS.md`).
- PRs só no fork, com `--repo rfaguiar/mba-ia-desafio-esteira-de-acessos --base main`
  (seção 13 do `AGENTS.md`).
- Se um guia não cobrir uma situação, pare e reporte a lacuna em vez de
  inventar uma regra conflitante.
