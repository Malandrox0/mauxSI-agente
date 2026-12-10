# mauxSI no WhatsApp

**Estado:** conector nativo do app (v1.14), desligado por padrao.
**O que ele e:** uma ponte nossa, feita com APIs publicas do Android, para
mandar ordens ao mauxSI e receber a resposta dentro do WhatsApp.
**O que ele nao e:** nao usa o codigo do WhatsApp, nao pede root, nao le
outros apps e nao depende de nenhum aplicativo de terceiros.

---

## 1. Como o Muse faz (pesquisa publica)

O Muse e o agente pessoal da Meta. No WhatsApp, a documentacao publica diz:

- O Muse conversa em **um chat proprio**. Ele le apenas esse chat (mensagens,
  fotos, arquivos e o que a pessoa encaminhar); nao le as outras conversas
  nem a lista de contatos.
- O WhatsApp e so a **janela**. O trabalho acontece em um computador virtual
  por usuario, com arquivos, terminal e navegador, inclusive em segundo plano.
- Compras, reservas e envio de e-mail passam por **aprovacao em um cartao no
  app**, fora do chat, para que uma instrucao escondida em uma pagina nao
  aprove sozinha.
- Ele chega a lojas por **conectores** com marcas parceiras e por um
  **navegador** que le a arvore de acessibilidade da pagina.
- No Brasil, o Muse chegou em 03/12/2026; a integracao com o WhatsApp esta
  em testes e depende de conta Meta e da versao mais recente do WhatsApp.

Fontes publicas: central de ajuda do WhatsApp (Muse), pagina de seguranca do
Muse e o anuncio da Meta no Brasil (03/12/2026).

### O que o mauxSI faz diferente

| | Muse no WhatsApp | mauxSI no WhatsApp |
| --- | --- | --- |
| Onde conversa | so no chat do Muse | chat permitido por voce (ou qualquer um com o prefixo) |
| Como entra | integracao nativa da Meta | Acesso a notificacoes + botao Responder |
| Onde executa | computador virtual da Meta | no seu aparelho, dentro do mauxSI |
| Modelo | modelo da Meta | GGUF local ou provedor que voce configurar |
| Aprovacao | cartao no app | escrita/execucao/exclusao barradas; aprovacao no app |
| Dados | vao para a Meta | ficam no aparelho; nenhuma chave vai para log |

O mauxSI e mais aberto (pode responder em varios chats e usar o seu modelo),
e por isso o padrao e mais conservador: **desligado**, com filtro de chat e
prefixo, e ferramentas de escrita sempre pedindo aprovacao no app.

---

## 2. Como ligar

1. Abra **Extensoes > Conectores > WhatsApp (mauxSI)**.
2. Toque em **Acesso a notificacoes** e ligue o mauxSI na lista do Android.
3. Volte e marque **Ligar conector do WhatsApp**.
4. (Opcional) Informe o **chat permitido**: o titulo exato de uma conversa
   ou grupo. Nesse chat o prefixo pode ser dispensado.
5. (Opcional) Troque o **prefixo** (padrao `mauxsi`).
6. Toque em **Salvar** e em **Testar conector**.

Sem a permissao de notificacoes, o Android nao entrega nenhuma mensagem ao
mauxSI. Sem a chave ligada, nada e lido e nada e enviado.

## 3. Como usar

Com o prefixo (em qualquer conversa):

```text
mauxsi /status
mauxsi /listar /storage/emulated/0/Download
mauxsi /ler /storage/emulated/0/Download/relatorio.txt
mauxsi /buscar contrato /storage/emulated/0/Projeto
mauxsi resuma o arquivo relatorio.txt
mauxsi organize os arquivos da pasta do projeto
```

No chat permitido, o prefixo e opcional:

```text
/status
quais arquivos tem na pasta do projeto?
```

### Comandos diretos

| Comando | O que faz |
| --- | --- |
| `/ajuda` | lista os comandos |
| `/status` | nucleo, modelo local e estado do conector |
| `/ler <caminho>` | le um arquivo de texto |
| `/listar <pasta>` | lista arquivos e pastas |
| `/buscar <texto> [pasta]` | procura texto nos arquivos |
| `/ferramenta <nome> {json}` | chama uma ferramenta do nucleo |

Texto livre (sem `/`) vai para o agente: modelo local GGUF, se estiver
carregado, ou o provedor online que voce configurou. O agente pode usar
ferramentas de **leitura** sozinho. Escrita, execucao e exclusao devolvem
`approval_required`; a confirmacao e sempre no app.

## 4. Limites honestos

- O conector depende da **notificacao do WhatsApp**. Se a conversa estiver
  aberta e a notificacao sumir antes da resposta, o mauxSI mostra a resposta
  em uma notificacao propria.
- Se o WhatsApp estiver com "mensagens silenciosas" ou o conteudo oculto na
  notificacao, o texto pode nao chegar.
- Nao ha suporte a anexos (foto/audio/documento) nesta versao: so texto.
- O nucleo precisa estar ligado (**Iniciar nucleo**) para ferramentas.
- Responder em grupo pode mencionar o mauxSI para todos; use o filtro de chat.
- Nada disso e uma API oficial do WhatsApp. E uma ponte local, com permissao
  do usuario, que usa o botao Responder da notificacao.

## 5. Privacidade e seguranca

- Desligado por padrao; so funciona com a permissao de notificacoes.
- O filtro de chat e o prefixo evitam responder onde nao foi chamado.
- Nenhuma chave, token ou conteudo de conversa vai para log.
- Ferramentas de escrita/execucao/exclusao nunca sao aprovadas pelo WhatsApp;
  a aprovacao acontece no app.
- O servidor MCP continua em `127.0.0.1`; nada e exposto na rede.

## 6. Teste no celular

1. Instale a versao 1.15 ou mais nova.
2. Ligue o conector e conceda Acesso a notificacoes.
3. Mande `mauxsi /status` para qualquer conversa (ou para o chat permitido).
4. Confira se a resposta chega pelo proprio WhatsApp.
5. Mande `mauxsi /listar /storage/emulated/0/Download` e veja a lista.
6. Peça uma escrita (`mauxsi crie um arquivo teste.txt`) e confirme que o
   mauxSI responde pedindo aprovacao no app.
7. Desligue o conector e confirme que ele para de responder.
