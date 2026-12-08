# INSPIRAÇÕES — ideias de funções de outros apps (fase "no papel")

**Data:** 07/12/2026
**Estado:** documento vivo. **Nada aqui está aprovado nem implementado** — é banco de ideias.

---

## 1. Para que serve este arquivo

Guardar ideias de **funções** que existem em outros apps e que fariam sentido no
mauxSI, com o que cada uma resolveria no nosso caso. É inspiração de
**comportamento**, não de código.

Regra de ouro: **pegar a ideia e fazer parecido, não idêntico.**

## 2. O que é permitido e o que não é

| Pode | Não pode |
|---|---|
| Estudar como o app funciona e descrever com nossas palavras | Copiar código, ícones, sons, fontes ou textos do app |
| Implementar a mesma função com nosso próprio código e visual | Usar o nome/marca do app para promover o nosso |
| Citar o app como referência em documento interno | Reproduzir a interface pixel a pixel (risco de confusão) |
| Inspirar-se em padrões de UX comuns do Android | Burlar proteções, DRM ou termos de uso do app original |

Funções que dependem de root, de brecha de segurança ou de dados privados de
outros apps **não entram** — o mauxSI pede permissão e diz o que não consegue.

## 3. Como registrar uma ideia

Copie o modelo, preencha e acrescente à tabela da seção 5:

```text
Ideia:
App de referência:
O que o app faz (em nossas palavras):
O que faria no mauxSI:
Fase do roadmap que atenderia (C0–C10):
Risco / limite:
Decisão: [A DEFINIR] | aprovada | descartada
```

## 4. Critério de prioridade

1. **Destrava o produto** (o agente precisa para operar) — prioridade alta.
2. **Reduz dependência de outro app** — média.
3. **Conforto / produtividade** — baixa, só depois do núcleo funcionando.

Ideia bonita que não ajuda o agente a operar fica no papel.

## 5. Ideias levantadas

### 5.1 MT Manager (inspiração principal, 07/12/2026)

O MT Manager é referência de "canivete suíço" de arquivos no Android. O que
interessa é o **conceito**, não a interface.

| # | Ideia | O que faz hoje | O que faria no mauxSI | Fase | Risco / limite |
|---|---|---|---|---|---|
| 1 | Duas pastas lado a lado | mover/copiar comparando origem e destino | explorador com duas colunas no modo Operar | C7.3 | tela pequena; usar só em paisagem ou aba dedicada |
| 2 | Inspector de APK | mostra pacote, versão, permissões, assinatura | "o que este APK pede?" antes de instalar/atualizar | C4/C7 | só leitura; nada de modificar APK |
| 3 | Instalador alternativo | instala APK e escolhe o instalador | já usado: o app entrega o APK ao instalador do sistema | feito (v1.2) | — |
| 4 | Servidor FTP local | transfere arquivos do PC para o celular | receber arquivos do PC sem cabo (pareamento) | C9 | só rede local, com senha; nunca exposto à internet |
| 5 | Editor de texto com destaque | edita arquivos direto no celular | editar arquivo lido pelo agente antes de aprovar | C2/C7 | risco WRITE → exige aprovação e backup |
| 6 | Cálculo de hash | MD5/SHA de qualquer arquivo | conferir integridade de APK/modelo baixado | feito no app (SHA-256 do APK) | — |
| 7 | "Abrir como…" | texto, hex, imagem, zip | visualizar conteúdo de arquivo desconhecido | C2 | só leitura |
| 8 | Suporte a arquivos compactados | zip/7z/rar | ler material recebido sem app extra | C2 | rar/7z exigem biblioteca nativa (avaliar tamanho) |
| 9 | Terminal embutido | shell na pasta atual | rodar comando já com o diretório do projeto | C2.2 | risco EXECUTE → sempre logado e com timeout |
| 10 | Acesso a `Android/data` | navega em pastas de outros apps | acessar arquivos do próprio mauxSI e do Termux | C1/C2 | Android 11+ restringe; usar só o que é permitido |
| 11 | Backup/extração de APK instalado | salva o APK de um app instalado | exportar o próprio APK para publicar release | C10.4 | pode simplificar muito a publicação de atualização |
| 12 | Multi-seleção em lote | mover/apagar vários arquivos | aprovar várias ações de uma vez | C7.3 | risco alto: lote sempre com revisão antes de aplicar |

### 5.2 Outras referências (ainda sem detalhe)

| App | Ideia que interessa | Nota |
|---|---|---|
| Termux | sessões de terminal persistentes | o núcleo já vive lá; a interface pode se inspirar |
| Tasker | gatilhos ("quando X, faça Y") | automação futura, exige política de autonomia definida |
| Obsidian | notas ligadas por referências | memória do agente com links entre fatos |
| Syncthing | sincronização entre aparelhos | pareamento PC ↔ celular sem nuvem (C9) |
| F-Droid | repositórios de apps | ideia de catálogo de ferramentas/extensões do agente |
| Aegis | cofre local criptografado | guardar chaves de API no aparelho, fora do Git |

## 6. Ideias descartadas (e por quê)

| Ideia | Motivo |
|---|---|
| Modificar APK de terceiros (nome, ícone, assinatura) | fraude/risco jurídico; nada a ver com o produto |
| Instalar silenciosamente sem confirmação | exige root ou perfil privilegiado; proibido pelas regras do Android |
| Acessar dados privados de outros apps | viola privacidade e o Estágio C não prevê isso |

## 7. Próximo passo

Nada aqui vira código sem: (a) estar ligado a uma fase do `ROADMAP.md`,
(b) passar pela regra de segurança da seção 2, (c) aprovação do usuário.
A primeira leva a avaliar, quando a C2 começar: itens **5, 7, 9 e 11**.
