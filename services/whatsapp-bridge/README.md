# Ponte de WhatsApp do mauxSI

Servico local (Node 20+) que liga o WhatsApp ao mesmo agente do mauxSI.
Nasce **desligado** e so escuta `127.0.0.1`; nao abre porta na rede.

## Dois modos

| Modo | Entrada | Saida | Observacao |
| --- | --- | --- | --- |
| `baileys` (padrao) | QR do WhatsApp Web (`messages.upsert`) | socket Baileys | numero pessoal, sem tunel |
| `cloud` | webhook oficial da Meta | Graph API HTTPS | numero dedicado |

Cloud API tambem pode rodar dentro do app Android; esta ponte serve para
quem quer deixar o receptor ligado no PC.

## Instalar e rodar

```powershell
cd services/whatsapp-bridge
npm install
npm start -- --owner 5511999999999
```

- `--owner` e o seu numero (so digitos) ou um JID completo.
- `--mode cloud` usa a Cloud API; sem a flag, usa Baileys.
- `--port 8770` muda a porta (padrao `8770`).
- `--data <pasta>` muda onde ficam auth, rascunhos e config.

Na primeira execucao o Baileys imprime o QR no terminal. No WhatsApp:
**Dispositivos conectados > Conectar dispositivo**. O QR tambem sai em
`GET /qr` (texto) depois de autenticado com o token.

O token local e gerado sozinho e gravado em `data/token.txt` (permissao
`0600`). O `config.json` guarda dono, allowlist, prefixo e modo.

## Cloud API

Preencha em `data/config.json` (ou pelas variaveis de ambiente):

```json
{
  "mode": "cloud",
  "cloud": {
    "phoneNumberId": "000000000000000",
    "token": "EAAG...",
    "verifyToken": "invente-um",
    "appSecret": "segredo-do-app",
    "version": "v23.0"
  }
}
```

O webhook fica em `POST /webhook/whatsapp` e exige
`X-Hub-Signature-256`. Para a Meta alcancar o PC, suba um tunel HTTPS:

```powershell
cloudflared tunnel --url http://127.0.0.1:8770
```

## API local (Bearer token)

| Rota | Metodo | Para que serve |
| --- | --- | --- |
| `/health` | GET | vida do servico (sem token) |
| `/profile.png` | GET | avatar do mini Mauricio (sem token) |
| `/status` | GET | modo, conexao, dono, rascunhos |
| `/qr` | GET | QR em texto e em terminal |
| `/config` | GET/POST | dono, allowlist, prefixo, agente |
| `/send` | POST | texto (recusa terceiro com `approval_required`) |
| `/react` | POST | reacao em uma mensagem |
| `/buttons` | POST | texto com ate 3 botoes |
| `/media` | POST | imagem/audio/video/documento em base64 |
| `/draft` | POST | guarda rascunho para terceiro |
| `/drafts` | GET | lista rascunhos pendentes |
| `/approve` | POST | envia rascunho (so com `by: "owner"`) |
| `/cancel` | POST | cancela rascunho |
| `/logout` | POST | encerra a sessao Baileys e apaga a auth |

## Politica

- **Dono** (numero ou JID) e chats na **allowlist**: resposta direta.
- **Qualquer outro destino:** a resposta vira rascunho e espera aprovacao.
- `/send`, `/react`, `/buttons` e `/media` para terceiro respondem
  `403 approval_required`.
- Mensagem com `fromMe` e ignorada: a ponte nunca responde pelo dono.
- O dono aprova por `/aprovar <id>` no chat dele, por `POST /approve` ou
  reagindo 👍/❤️ no aviso do rascunho.
- Reacoes automaticas: ❤️ carinho/agradecimento, 😂 risada, 👍 confirmacao,
  ✅ concluido. Desligue com `"autoReaction": false`.
- O agente pode emitir `[[reagir:emoji]]` e `[[botoes:a|b|c]]`; as
  diretivas saem do texto e viram reacao/botoes de verdade.

## Comandos no chat

```text
mauxsi /status
mauxsi /listar <pasta>
mauxsi /ler <arquivo>
mauxsi /buscar <texto> [pasta]
mauxsi /ferramenta <nome> {json}
mauxsi /rascunho <numero> <texto>
mauxsi /rascunhos
mauxsi /aprovar <id>
mauxsi /cancelar <id>
mauxsi /reagir ❤️
mauxsi /botoes <texto> | <opcao 1> | <opcao 2>
mauxsi /audio <texto>
mauxsi /perfil
```

Ferramentas de leitura rodam sozinhas; escrita, execucao e exclusao
continuam pedindo aprovacao no app.

## Variaveis de ambiente

| Variavel | Efeito |
| --- | --- |
| `MAUXSI_WA_PORT` | porta local (padrao 8770) |
| `MAUXSI_WA_MODE` | `cloud` ou `baileys` |
| `MAUXSI_WA_OWNER` | numero do dono |
| `MAUXSI_WA_ALLOWLIST` | lista separada por virgula |
| `MAUXSI_AGENT_URL` | agente local em loopback (`/chat`) |

Sem `MAUXSI_AGENT_URL`, a ponte responde as ferramentas do nucleo em
`MAUXSI_CORE_URL` (padrao `http://127.0.0.1:8765`) mas avisa que nao ha
modelo conectado para conversa livre.

## Testes

```powershell
npm test
```

Cobrem politica de dono/allowlist, prefixo, diretivas, reacao automatica,
quebra de texto, persistencia de rascunhos, roteador (direto, rascunho,
aprovacao por reacao, `fromMe`) e o servidor HTTP (health, 401 sem token,
403 para terceiro, rascunho e listagem). Nao precisam de WhatsApp real.

## Limites honestos

- Baileys nao e API oficial: pode quebrar quando o protocolo muda e o uso
  em massa pode gerar banimento.
- Cloud API so entrega mensagem dentro da janela de 24h; fora dela exige
  template aprovado e nao entrega grupos.
- Audio gerado e WAV; a Cloud API costuma exigir OGG/Opus.
- O modelo atual nao analisa imagem nem transcreve audio sozinho.
- Nada de root, Shizuku, Termux obrigatorio ou API interna do WhatsApp.
