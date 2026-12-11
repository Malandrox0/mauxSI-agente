# mauxSI no WhatsApp

**Estado:** conector nativo do app (v1.16), desligado por padrao.
**O que ele e:** uma ponte nossa para mandar ordens ao mauxSI e receber a
resposta dentro do WhatsApp, com o mini Mauricio como persona.
**O que ele nao e:** nao usa o codigo do WhatsApp, nao pede root, nao le
outras conversas e nao depende de aplicativo de terceiros.

---

## 0. Tela do conector (v1.17)

A ficha em **Extensoes > Conectores > WhatsApp** comeca com um botao so:
**Conectar WhatsApp**. No primeiro uso ele pergunta o seu numero (o dono) e
depois abre o WhatsApp de verdade; ao voltar, o cartao mostra **Conectado**,
o **transporte** usado, o **numero do dono** e **Desconectar**.

O Acesso a notificacoes nao e pedido no meio da conexao: o WhatsApp abre
primeiro. Se o transporte por notificacoes ainda nao tiver o acesso, o
cartao explica em portugues simples para que ele serve ("e por ele que o
mini Mauricio ve a mensagem e responde") e oferece o botao **Permitir
acesso as notificacoes**. Sem o acesso o WhatsApp abre, mas o mauxSI nao
recebe nada.

Transporte, dono/regras, Cloud API, ponte Baileys, testar conector, foto e
rascunhos ficam em **Avancado**, fechado por padrao. Quem nunca mexeu em
API nao precisa ver nada disso.

---

## 1. Os tres caminhos

O usuario escolhe em **Extensoes > Conectores > WhatsApp (mauxSI)**.

| Caminho | Como entra | Como sai | Quando usar |
| --- | --- | --- | --- |
| **Notificacoes** | Acesso a notificacoes do Android | botao **Responder** (RemoteInput) | fallback simples, sem tunel e sem PC |
| **Cloud API** | webhook HTTPS oficial da Meta | Graph API oficial | numero dedicado, uso profissional |
| **Ponte Baileys** | QR code do WhatsApp Web | socket Baileys no PC | numero pessoal, sem tunel e sem API oficial |

Os tres convivem no codigo; so um fica ativo por vez. O conector nasce
**desligado** e sem permissao.

## 2. Cloud API (oficial)

1. Crie um app de desenvolvedor na Meta e um numero no WhatsApp Business.
2. Copie o **phone number ID**, o **token permanente**, o **verify token**
   (voce inventa) e o **app secret**.
3. No mauxSI, escolha **Cloud API**, cole os quatro valores e salve.
4. Toque em **Iniciar webhook**. O receptor local sobe em
   `127.0.0.1:8767/whatsapp/webhook`.
5. Para a Meta alcancar o celular, rode um tunel HTTPS para a porta 8767:

   ```powershell
   cloudflared tunnel --url http://127.0.0.1:8767
   ```

6. Cole no painel da Meta a URL publica `https://.../whatsapp/webhook`, o
   mesmo verify token e assine o campo **messages**.
7. Toque em **Testar conector** e mande `mauxsi /status` para o numero.

O POST do webhook **exige** `X-Hub-Signature-256` (HMAC-SHA256 do corpo com
o app secret). Sem assinatura valida, responde 403 e nao processa nada.

## 3. Ponte Baileys (local, PC)

A ponte fica em `services/whatsapp-bridge` no repositorio do PC.

```powershell
cd services/whatsapp-bridge
npm install
npm start
```

O terminal mostra o QR code. No WhatsApp: **Dispositivos conectados >
Conectar dispositivo** e leia o QR. O token da ponte fica em
`services/whatsapp-bridge/data/token.txt`.

No celular, escolha **Ponte Baileys** e informe a URL e o token. A ponte so
aceita `127.0.0.1`, `localhost` ou `::1`; para usar o PC com o celular por
USB, rode `adb reverse tcp:8770 tcp:8770` (ou rode a ponte no proprio
aparelho com Termux + Node). Nada e exposto na rede local.

A ponte usa o protocolo multi-dispositivo do WhatsApp Web (Baileys), pareia
por QR e escuta apenas eventos novos (`messages.upsert`), sem baixar o
historico. Ela nao e uma API oficial e pode quebrar quando o WhatsApp mudar
o protocolo.

## 4. Dono, terceiros e aprovacao

O campo **Dono** e o seu numero (ex.: `5511999999999`) ou o titulo exato do
seu chat. E a unica conversa com resposta direta.

- **Dono:** resposta direta (o chat do agente).
- **Chat autorizado:** o campo "Chat com resposta direta" funciona como
  aprovacao previa daquele chat.
- **Qualquer outro chat:** a resposta vira **rascunho**. Nada e enviado.
  O dono recebe um aviso e aprova no app ou responde `/aprovar <id>`.
- **Reacao 👍/❤️ do dono** no aviso de rascunho tambem aprova.

O mauxSI nunca responde como se fosse o dono, nunca envia em nome dele,
nunca agenda envio automatico para terceiros e nunca le outras conversas.
Ferramentas de leitura rodam sozinhas; escrita, execucao e exclusao pedem
aprovacao no app.

## 5. Mensagens, citacao, reacoes e midia

O evento normalizado carrega: **id**, **remetente**, **texto**, **id da
mensagem citada** e **anexos** (imagem, audio, video, documento, sticker).
A sessao e por conversa.

| Recurso | Cloud API | Ponte Baileys | Notificacoes |
| --- | --- | --- | --- |
| Responder texto | sim | sim | sim |
| Citar mensagem | sim (`context.message_id`) | sim (`quoted`) | nao |
| Reagir | sim (`reaction`) | sim (`react`) | nao |
| Imagem / arquivo | sim (upload) | sim | nao |
| Audio (voz) | TTS do Android (WAV; a API pode exigir OGG) | TTS do PC (WAV/AIFF) | nao |
| Botoes de resposta rapida | sim (ate 3) | sim (com fallback para texto) | nao |
| Interpretar botao tocado | sim | sim | nao |

Reacoes tambem sao lidas: o emoji que o usuario poe numa mensagem vira
contexto para o agente. Reacoes automaticas: coracao para carinho e
agradecimento, risada para engraçado, joinha para confirmacao, check para
concluido.

O agente pode emitir diretivas no texto:

```text
[[reagir:❤️]]
[[botoes:Sim|Não|Depois]]
```

Elas sao removidas da mensagem e viram reacao/botoes de verdade.

## 6. Comandos

```text
mauxsi /status
mauxsi /listar /storage/emulated/0/Download
mauxsi /ler /storage/emulated/0/Download/relatorio.txt
mauxsi /buscar contrato /storage/emulated/0/Projeto
mauxsi resuma o arquivo relatorio.txt
mauxsi /rascunho 5511999999999 oi, tudo bem?
mauxsi /rascunhos
mauxsi /aprovar r12345678
mauxsi /cancelar r12345678
mauxsi /reagir ❤️
mauxsi /botoes Posso ajudar? | Sim | Não
mauxsi /audio bom dia
mauxsi /perfil
```

No chat do dono o prefixo e opcional. O `/perfil` salva a foto estatica do
mini Mauricio (PNG 1024x1024) em `Pictures/mauxSI/`; o WhatsApp nao tem foto
de perfil animada, entao o usuario a define manualmente.

## 7. O que o mini Mauricio faz

- conversa como amigo, curto e direto, em portugues brasileiro;
- resume projeto e arquivos;
- lembra de tarefas e avisa de coisa nova no projeto;
- prepara ordem pronta para copiar;
- rascunha mensagem para terceiro e espera aprovacao;
- manda print, imagem e arquivo do projeto (quando o transporte permite);
- usa as ferramentas do nucleo com aprovacao por risco.

## 8. Limites honestos

- **Cloud API:** so conversa com quem mandou mensagem nas ultimas 24h
  (janela de atendimento). Fora disso, a Meta exige template aprovado.
  Cloud API nao entrega grupos; para grupo, use Baileys.
- **Baileys:** nao oficial; quebra quando o protocolo muda e pode levar
  banimento se usado em massa. Use com moderacao.
- **Notificacoes:** depende do formato da notificacao; conversa aberta,
  mensagem silenciosa ou conteudo oculto podem impedir a leitura.
- **Audio:** o TTS gera WAV. A Cloud API costuma exigir OGG/Opus; se
  recusar, o app manda como documento ou texto. A ponte Baileys tenta WAV.
- **Anexos recebidos** sao baixados, mas o modelo atual nao analisa imagem
  nem transcreve audio sozinho; o agente diz isso em vez de inventar.
- O nucleo precisa estar ligado para ferramentas; sem modelo, o agente
  avisa em vez de responder.
- Nada disso e uma API oficial do WhatsApp no modo Baileys/notificacoes.

## 9. Privacidade e seguranca

- Desligado por padrao; so funciona com permissao/chave e com a chave
  ligada em Extensoes.
- Token e app secret no Keystore (SecureStore); nada vai para log.
- O webhook compara assinatura e verify token em tempo constante.
- A ponte escuta so loopback e exige Bearer token.
- Rascunhos ficam no armazenamento privado do app.
- Toda acao passa pelo nucleo com aprovacao por risco.

## 10. Teste no celular

1. Instale a versao 1.17 ou mais nova.
2. Abra **Extensoes > Conectores > WhatsApp (mauxSI)**.
3. Toque em **Conectar WhatsApp**: informe seu numero quando o app perguntar
   (ou pule) e confirme que o **WhatsApp abre de verdade**, nao a tela de
   Ajustes. Ao voltar, o cartao mostra **Conectado**, o transporte, o numero
   do dono e **Desconectar**.
4. Se o transporte por notificacoes ainda nao tiver o acesso, leia a
   explicacao no cartao e toque em **Permitir acesso as notificacoes**.
   Sem esse passo o WhatsApp abre, mas o mauxSI nao recebe mensagem.
5. Toque em **Desconectar** e confirme que o cartao volta ao botao unico.
6. Abra **Avancado** e confira transporte, dono/regras, Cloud API, ponte,
   testar, foto e rascunhos (fechado por padrao).
7. **Notificacoes:** mande `mauxsi /status` para o seu proprio chat.
8. **Cloud API:** salve os quatro valores, inicie o webhook, suba o tunel e
   mande `mauxsi /status`. Confira a resposta e o `/health` local.
9. **Ponte Baileys:** rode a ponte no PC, leia o QR, copie o token, salve e
   mande `mauxsi /status` pelo WhatsApp.
9. Mande `mauxsi /listar /storage/emulated/0/Download` com o nucleo ligado.
10. Peca uma escrita (`mauxsi crie um arquivo teste.txt`) e confirme que o
    app pede aprovacao.
11. De um terceiro (outro numero), mande `mauxsi oi`; confirme que **nada**
    e enviado e que aparece um rascunho para aprovar.
12. Aprove o rascunho no app e confirme que so entao a mensagem sai.
13. Role ate o fim de uma aba longa, toque em varios botoes seguidos e
    confirme que a pagina nao sobe.
14. Toque em **Salvar foto do perfil** e confira `Pictures/mauxSI/`.
15. Desligue o conector e confirme que ele para de responder.
