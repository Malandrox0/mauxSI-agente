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

## Aba Extensões (app 1.10)

A aba **Extensões** reúne Skills, Plugins e Conectores num só lugar (Skills | Plugins | Conectores), com busca, filtro por categoria, liga/desliga das instaladas e ficha de detalhe com permissões e custo sempre ligado em tokens. O conjunto padrão ligado para vibecoding é: frontend-design, webapp-testing, code-review, run, verify, docx, xlsx, pptx, pdf, conector GitHub (leitura), plugins playwright, context7 e commit-commands. A skill doctor existe no catálogo mas fica desligada (uso manual). Opções pro — importar manifesto JSON, cadastrar conector por URL, temas e voz — continuam em Mais (Ajustes).

### Cliente MCP real

O cliente MCP (`McpClient.kt`) fala **Streamable HTTP** apenas (sem stdio no Android): `initialize` → `notifications/initialized` → `tools/list` → `tools/call`, versão de protocolo `2025-06-18`, com `mcp-session-id` e token do SecureStore (Bearer / X-Api-Key) quando o conector tiver um. O teste real de conexão está na aba Extensões (botão "Testar MCP"). As ferramentas MCP ainda NÃO estão ligadas ao loop do agente nem à Policy Engine: o cliente lista e chama ferramentas, mas o agente ainda não as usa.

### Painel do token MCP (v1.17)

Em **Mais > Abrir servidor MCP**, o cartao **Token do servidor MCP** explica
em portugues simples o que o token e ("a senha deste servidor"), que ele
anda no cabecalho `Authorization: Bearer <token>` e que quem tiver o token
acessa o servidor. O valor aparece mascarado por padrao; **Mostrar** revela,
**Esconder** volta, **Copiar token** copia, **Gerar novo token** cria outro
de 64 caracteres (o antigo para de funcionar na hora, porque o servidor
confere o token a cada chamada) e **Apagar token** remove. O cartao **Como
um agente se conecta** lista os passos, mostra o exemplo JSON do cliente MCP
e traz os botoes de copiar URL, copiar exemplo e copiar o comando
`adb forward tcp:8766 tcp:8766` para o PC por USB. Nada disso vai para log:
o historico registra so "token copiado/gerado/salvo/apagado".

### Servidor MCP na nuvem (v1.16)

`runtimes/cloud/` traz o servidor MCP para rodar fora do aparelho (Manufact,
Docker). Ele é **somente leitura por padrão** (`list_dir`, `read_file`,
`search_text`), exige `MAUXSI_MCP_TOKEN` com no mínimo 32 caracteres (sem
token o processo nem sobe), confina tudo em `MAUXSI_CLOUD_ROOT` e recusa
fuga por `..`/link simbólico. Escrita e criação de pasta só aparecem com
`MAUXSI_CLOUD_ALLOW_WRITES=1` e cada chamada ainda exige `approve: true`;
`run_command`, `delete`, `copy`, `move` e `apk_sign` não existem na nuvem.
Sem token, `/mcp` responde 401; `/health` não pede token e não expõe
segredo. O servidor escuta em `0.0.0.0:$PORT` **dentro do container**, e a
proteção de rede fica no gateway (HTTPS, IP allowlist, rate limit).
Passo a passo em `runtimes/cloud/README.md`; testes em
`tests/cell/test_mcp_cloud.py`.

### Roteador multi-modelo e pasta de projeto

Ver `docs/cell/ROADMAP.md`, seção 8 (App 1.10): papéis visão/texto/voz com o GGUF de cada papel registrado em preferências (a troca real de modelo depende do motor de inferência, C3.4, que ainda não existe) e organizador de pasta de projeto com confirmação antes de mover.

## Ferramentas de IA (v1.14)

As 18 ferramentas de IA entraram como skills declarativas na categoria
**Ferramentas IA** (`ExtensionsCatalog.openTools()`):
Chat IA, Ajuda de Escrita, Tradutor, Transcritor, Detector de Golpes,
Gerador de Imagens, Gerador de video, VibeCode, Personas, Melhorar imagem,
Borracha de objetos, Chat de voz, Camera ao vivo, Agente, Texto para voz,
Gerador de Musica, Busca de midia e Momentos do video.

Todas nascem **desligadas** e nao executam nada so por estarem listadas.
As que dependem de motor que o mauxSI ainda nao tem (imagem, video, musica,
upscale, inpainting, ASR/TTS do catalogo) dizem isso na propria descricao.
Nada depende de outro app instalado; todo o codigo e do mauxSI.

## Conector do WhatsApp (v1.16)

Aba **Extensoes > Conectores > WhatsApp (mauxSI)**. A tela principal tem um
botao grande **Conectar WhatsApp**: ele liga o conector, pede o Acesso a
notificacoes quando falta e abre o WhatsApp; quando o usuario volta, o
cartao mostra **Conectado**, o numero do dono e **Desconectar**. Todo o
resto fica em **Avancado**, fechado por padrao.

A v1.15 trocou o conector unico por **tres transportes** que o usuario
escolhe em Avancado:

| Transporte | Como entra | Como sai |
| --- | --- | --- |
| Notificacoes | Acesso a notificacoes + `RemoteInput` | botao **Responder** |
| Cloud API | webhook HTTPS oficial da Meta | Graph API (`/messages`) |
| Ponte Baileys | QR do WhatsApp Web | socket Baileys no PC |

O modo **Notificacoes** continua o fallback sem PC e sem tunel: le a
notificacao, aceita filtro de chat e prefixo (`mauxsi`) e responde pelo
proprio botao. O modo **Cloud API** sobe um webhook local em
`127.0.0.1:8767/whatsapp/webhook`, confere `X-Hub-Signature-256`
(HMAC-SHA256 com o app secret) e envia pela Graph API. O modo **Ponte
Baileys** conversa com `services/whatsapp-bridge` em `127.0.0.1:8770`
(servico Node separado no PC, token no SecureStore, so loopback).

Recursos dos caminhos com API (Cloud e Ponte): texto, citacao pelo id,
reacao (receber e enviar), imagem, audio, arquivo, link e ate 3 botoes de
resposta rapida; toque no botao vira mensagem do usuario. O evento
normalizado leva id, remetente, texto, id citado e anexos.

A politica de destino e a mesma nos tres modos: so o **chat do dono** e os
chats explicitamente autorizados recebem resposta direta. Qualquer outro
destino vira **rascunho** persistido, com aviso ao dono e aprovacao no app
(ou `/aprovar <id>`, ou reacao 👍/❤️ no aviso). O conector nunca responde
como o dono, nunca envia em nome dele e nunca le outras conversas.
Escrita, execucao e exclusao continuam pedindo aprovacao no app.

O avatar do mini Mauricio (PNG estatico) vai em
`app/src/main/assets/mini-mauricio.png` (na raiz de assets — subpasta com
barra invertida no build do Windows quebra o `AssetManager`) e pode ser
salvo em `Pictures/mauxSI/` pelo botao da ficha. Guia completo, comandos e limites
em `docs/cell/WHATSAPP.md`; a ponte do PC fica em
`services/whatsapp-bridge`.
