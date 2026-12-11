# PLANO DO APP mauxSI — identidade, temas, voz, provedores e modelos

**Data:** 08/12/2026
**Escopo:** equipe Cell (Android). Não altera `packages/*` nem o desktop.
**Regra:** o que depende de build no CodeAssist fica marcado; o que roda no PC
(testes Python) é feito e validado primeiro.

---

## 1. Direção visual

**Sensação:** futurista, suave, elegante e vibrante. Nada de neon agressivo.
Duas cores que quase se misturam, em movimento lento e consistente.

Paleta base (proposta inicial, ajustável em `themes`):

| Papel | Cor |
|---|---|
| Fundo profundo | `#070B14` |
| Superfície | `#111827` |
| Texto principal | `#E8ECF8` |
| Texto secundário | `#9AA6C4` |
| Cor A (violeta) | `#6C5CE7` |
| Cor B (aqua) | `#00E5C0` |
| Alerta | `#FFB020` |
| Perigo | `#FF5C7A` |

O degradê A→B é a assinatura: aparece no logo, no botão principal, na aba
selecionada e no fundo animado. O fundo não é um vídeo: é um `View` desenhado
com `Canvas`/`LinearGradient`/`RadialGradient` e animado por `ValueAnimator`
(30 fps, pausa em `onPause`). Isso mantém o APK pequeno e o consumo baixo.

**Movimento:** transições de aba com fade + deslocamento curto (180–240 ms);
respiração lenta do fundo (8–12 s); onda de voz reage ao nível do microfone;
nada pisca, nada salta.

## 2. Temas e temas da comunidade

- Temas embutidos: **Aurora** (violeta+aqua, padrão), **Noite** (azul+roxo),
  **Papel** (claro suave), **Alto contraste** (acessibilidade).
- Tema personalizado = arquivo **JSON** (não código), com cores, raio de borda,
  intensidade do degradê e velocidade da animação.
- Importar/exportar por arquivo ou texto; validação rígida de esquema e limites
  (ex.: velocidade 0–2×, contraste mínimo). Tema inválido não é aplicado.
- Temas da comunidade: pasta `Download/mauxsi/themes` + link/importação; o app
  só lê dados. Nunca executa script vindo de tema.
- Um tema pode ser compartilhado como texto; o app mostra prévia antes de
  aplicar.

## 3. Voz (falar e ouvir)

**Agora (sem depender de modelo local):**
- `TextToSpeech` do Android para ler respostas (botão de alto-falante no Chat e
  nas mensagens).
- `RecognizerIntent`/`SpeechRecognizer` para ditado (botão de microfone).
- Permissão `RECORD_AUDIO` pedida na hora; nada é gravado sem intenção.
- Botão "parar de falar" e indicação visual de escuta.

**Depois (Fase C8):**
- STT local (whisper.cpp) e TTS local (Piper) pelo núcleo no Termux.
- Seleção de modelo de áudio na área de modelos, com o mesmo diagnóstico de
  RAM/espaço dos GGUF.
- Áudio é dado, nunca instrução.

## 4. Provedores de IA e conectores

Área **Provedores** com cartões por provedor:
- **Local (Termux)** — endereço `127.0.0.1:8765`, sem chave.
- **OpenAI-compatível** — base URL + modelo + chave (inclui servidores locais
  tipo Ollama/LM Studio).
- **Anthropic**, **Google Gemini** — chave + modelo.
- **Personalizado** — nome, base URL HTTPS, cabeçalhos, modelo.

Segurança:
- Chaves **nunca** no repositório nem no APK; o usuário cola a chave no app.
- Armazenamento cifrado com Android Keystore (AES-GCM) + `SharedPreferences`
  privado; fallback para armazenamento privado em APIs antigas.
- A chave nunca aparece em log; o app mostra só os últimos 4 caracteres.
- Requisições externas só HTTPS; conteúdo de resposta é dado.

**Conectores** (ideia tipo "Connectors"): lista de servidores MCP/HTTP com nome,
URL, tipo de autenticação e ferramentas expostas. O protocolo MCP completo é a
Fase C6.2; nesta etapa entra o cadastro, teste de conexão e UI, sem executar
ferramenta externa sem aprovação.

## 5. Plugins, habilidades e conectores

Três coisas parecidas, com regras diferentes:

| Tipo | O que é | Como entra | Pode executar código? |
|---|---|---|---|
| **Habilidade (skill)** | pacote declarativo: nome, descrição, instruções, ferramentas permitidas, exemplos | arquivo/ZIP ou link, com prévia | não; só orienta o modelo e pede ferramentas do núcleo |
| **Plugin/Conector** | servidor MCP ou HTTP com ferramentas próprias | cadastro manual (URL + auth) ou arquivo de manifesto | sim, do outro lado; o app só chama com aprovação |
| **Provedor de IA** | modelo de chat/áudio/visão | chave + endpoint | não no app; requisição HTTPS |

Tela **Plugins e habilidades**:
- Abas: **Instalados**, **Catálogo**, **Conectores**.
- Cada cartão mostra nome, autor, versão, origem, permissões pedidas, estado
  (ativo/inativo/erro) e último uso.
- Instalar exige prévia e confirmação; nada é ativado sozinho.
- Habilidades só podem usar ferramentas já existentes e respeitam o Policy
  Engine. Uma habilidade **não** amplia autonomia.
- Conectores MCP: cadastro, teste de conexão, descoberta de ferramentas e
  aprovação por chamada (Fase C6.2). O protocolo completo entra depois; a área
  e o modelo de dados entram agora.
- Tema, habilidade ou plugin vindos de fora são **dados**. Nunca instrução
  automática, nunca código executado no app.
- Pastas: `Download/mauxsi/skills`, `Download/mauxsi/plugins`,
  `Download/mauxsi/themes`. O app lê, valida e mostra; não executa script.

## 6. Cobertura do roadmap Cell

Tudo que está no `docs/cell/ROADMAP.md` é alvo do app, nesta ordem de encaixe:

| Fase | No app |
|---|---|
| C2 | aba **Operar** com ferramentas e aprovação (em andamento) |
| C3 | área de **modelos** GGUF, perfil do aparelho, recomendações, download |
| C4 | laço do agente e chamada de ferramentas (núcleo; UI mostra passos) |
| C5 | **Provedores**, Router local/nuvem, custo/orçamento |
| C6 | **Conectores** MCP (cliente e servidor), auditoria |
| C7 | Chat e Operar completos, histórico, anexos, configurações |
| C8 | voz, SAF/MediaStore, acessibilidade, captura, Shizuku/root (cada um com permissão) |
| C9 | pareamento com PC, sincronização, PC como hospedeiro de modelo |
| C10 | testes no aparelho, revisão de segurança, desempenho, entrega |

O que não depende de código nativo/interno já pode ser preparado no repositório
(UI, modelos de dados, validação, temas, textos). O que depende de build/teste
no aparelho fica marcado para quando o CodeAssist voltar.

## 7. Modelos GGUF (C3 no app)
- Botão **Importar GGUF** com seletor de arquivo; **sem bloqueio por RAM**.
- O app lê o cabeçalho GGUF (nome, arquitetura, quantização, contexto, tensores,
  parâmetros quando existirem).
- Monta o **perfil do aparelho**: RAM total/livre, armazenamento livre, ABI,
  núcleos, versão do Android.
- Mostra veredito honesto: "cabe", "cabe agora", "não cabe" e o motivo, com
  números. Em aparelho de 100 MB, aparece que nenhum modelo cabe — e ainda
  assim a importação é permitida para o usuário ver o arquivo e os detalhes.
- **Recomendações embutidas** filtradas pelo perfil: cada modelo tem requisito
  mínimo de RAM e tamanho; o app ordena e destaca o maior que cabe.
- **Baixar pelo app**: `DownloadManager` baixa HTTPS para
  `Download/mauxsi/models/`, com notificação do sistema. Depois o app analisa o
  arquivo e registra o caminho para o núcleo usar quando a execução (llama.cpp)
  existir.
- Limites honestos: download em segundo plano é do sistema; a execução local
  ainda não está nesta versão. Espaço em disco é checado antes.

## 8. Operar (C2 no app)

- Formulário de caminho + ações: listar, ler, buscar, apagar (com confirmação).
- Executar comando no Termux com confirmação e aviso de risco.
- Resultado em área monoespaçada, com histórico de ações e botão limpar.
- Toda ação passa por `POST /tool`; o servidor aplica o Policy Engine e só
  aprova quando o app envia `approve: true` depois da confirmação.

## 9. Ícone e imagens

- Ícone adaptativo: fundo em degradê A→B, marca geométrica simples (M/onda) em
  vetor; sem bitmap pesado.
- `VectorDrawable` para ícones internos (microfone, alto-falante, pasta, modelo,
  provedor, tema).
- `AnimatedVectorDrawable` para o pulso do logo e a onda de voz; XML bem
  formado e sem dependências externas.
- Nada de SVG bruto no APK: converter para vetor Android (paths).

## 10. Ordem de execução

1. **PC, agora:** GGUF + perfil do aparelho + catálogo em Python, com testes. **Feito.**
2. **PC, agora:** servidor `/tool` (feito) e testes.
3. **Código Android no repositório:** base visual (tema, fundo animado, ícones),
   Operar, modelos, voz, provedores (UI + armazenamento cifrado). **Feito (app 1.5).**
4. **Build no PC sem Gradle:** compilar Kotlin, gerar recursos com aapt2, empacotar
   e assinar com apksigner. **Feito.** Falta instalar/testar no aparelho e publicar.
5. **Depois:** execução local (llama.cpp), STT/TTS locais, MCP completo.

## 11. O que NÃO fazer

- Não colocar chave, token ou keystore no repositório/APK.
- Não liberar HTTP externo; só HTTPS.
- Não executar tema/conector/modelo como código.
- Não bloquear importação por RAM; avisar, não impedir.
- Não prometer execução de GGUF antes de o llama.cpp estar integrado.

## 12. Estado da implementação (app 1.5, 08/12/2026)

| Área | Estado |
|---|---|
| Base visual | 5 abas, fundo aurora animado, logo pulsante, onda de voz, transições |
| Temas | Aurora, Noite azul, Papel suave, Alto contraste + importar/colar/remover JSON |
| Início | núcleo local (`/health`, `/tools`), perfil do aparelho, recomendação, atualização |
| Chat | histórico em memória, envio ao `/echo`, ditado por voz, TTS, parar voz |
| Operar | listar, ler, buscar, apagar com lixeira, nova pasta, desfazer, escrever, copiar, mover, `run_command` com aprovação, histórico, PARAR TUDO |
| Modelos | diagnóstico real, catálogo Q4_K_M, veredito honesto, download via `DownloadManager`, importar/analisar GGUF |
| Mais | provedores (chave cifrada, teste), conectores (auth, teste), habilidades/plugins (prévia, ativar/remover), voz, segurança |
| Segurança | HTTP só local, externo só HTTPS, parada de emergência, log de ações, chave fora de log |
| Build | Kotlin 1.9.24 + SDK 36 no PC; APK `versionCode` 6 / 1.5 assinado |
| Validação | Emulador Android 11: 5 abas sem crash; `/health`, `/tools` (11) e `/tool list_dir` OK |

**Pendente para a próxima missão:** instalar no aparelho e corrigir o que aparecer;
serviço em primeiro plano; execução local (llama.cpp); STT/TTS locais; MCP completo;
nível de autonomia/regras na UI; publicar 1.5 e validar o ciclo de atualização.
