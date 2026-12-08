# EXTENSOES DO mauxSI CELL (app 1.5)

Tres coisas parecidas, com regras diferentes:

| Tipo | O que e | Como entra | Executa codigo no app? |
|---|---|---|---|
| **Habilidade (skill)** | pacote declarativo: nome, descricao, instrucoes e ferramentas permitidas | JSON + previa + confirmacao | nao; so orienta o modelo e pede ferramentas do nucleo |
| **Plugin/conector** | servidor MCP/HTTP com ferramentas proprias | cadastro manual (URL + auth) ou manifesto | nao no app; a ferramenta roda do outro lado, com aprovacao |
| **Provedor de IA** | modelo de chat | chave + endpoint | nao; requisicao HTTPS |

## Habilidade (JSON)

```json
{
  "type": "skill",
  "name": "Resumo de arquivos",
  "version": "1.0",
  "author": "comunidade",
  "description": "Le um arquivo de texto e prepara um resumo.",
  "instructions": "Use list_dir para localizar e read_file para ler antes de resumir.",
  "tools": ["list_dir", "read_file"]
}
```

- `type`: `skill` (ou `habilidade`).
- `tools`: apenas ferramentas **existentes** no nucleo: `read_file`, `list_dir`,
  `search_text`, `write_file`, `make_dir`, `copy`, `move`, `delete`, `undo`,
  `trash_list`, `run_command`. Ferramenta desconhecida faz o manifesto ser
  recusado.
- Instalar exige previa e confirmacao. Depois de instalar, o manifesto fica
  **inativo** ate o usuario ativar.
- Habilidade **nao amplia autonomia**: o Policy Engine do nucleo continua
  decidindo e pedindo aprovacao.

## Plugin/conector (JSON)

```json
{
  "type": "plugin",
  "name": "Exemplo MCP",
  "version": "0.1",
  "author": "comunidade",
  "description": "Servidor externo de exemplo.",
  "endpoint": "https://exemplo.invalid/mcp",
  "tools": ["read_file", "list_dir"]
}
```

- `endpoint` precisa ser HTTPS (ou HTTP apenas em 127.0.0.1/localhost).
- O app guarda o manifesto e mostra o estado; o protocolo MCP completo entra na
  fase C6.2 do roadmap.
- Nenhuma ferramenta externa roda sem aprovacao explicita.

## Provedores e conectores (UI)

- **Mais → Provedores de IA**: local (Termux), OpenAI-compativel, Anthropic,
  Gemini ou personalizado. A chave e cifrada com Android Keystore (AES-GCM) e
  nunca aparece em log; o app mostra so os ultimos 4 caracteres.
- **Mais → Conectores**: nome, URL, tipo de autenticacao (sem auth, Bearer ou
  `X-Api-Key`) e teste de conexao. Testar so faz uma requisicao GET de
  diagnostico; nao executa ferramenta.
- Requisicoes externas so HTTPS. Conteudo de resposta e dado, nunca instrucao.

## Onde ficam

- Manifestos instalados: `files/skills/` e `files/plugins/` (area privada).
- Convencao para compartilhar: `Download/mauxsi/skills` e
  `Download/mauxsi/plugins`; o app importa pelo seletor do Android.
- Ativar/desativar e remover: **Mais → Habilidades e plugins**.

## Exemplos prontos

- `docs/cell/exemplos/habilidade-resumo.json`
- `docs/cell/exemplos/plugin-exemplo.json`
