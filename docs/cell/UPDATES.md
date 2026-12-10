# ATUALIZAÇÕES DO APP (ANDROID) — como funciona

**Data:** 07/12/2026
**Versão deste documento:** 2.0 (download e instalação pelo próprio app)

---

## 1. O que o usuário vê

1. Abre o app **mauxSI**.
2. O app consulta um arquivo JSON público no GitHub (aba **Status**).
3. Se a versão publicada for maior que a instalada, aparece o aviso:

   > **Nova versão 1.3 disponível**
   > Correções e melhorias.
   > [ Baixar e instalar ]

4. Toca no botão → o app **baixa o APK** e mostra o progresso (`Baixando… 42%`).
5. Terminado o download, o botão vira **[ Instalar ]**.
6. Toca em Instalar → **abre o instalador do aparelho** com a tela normal de
   instalação ("Deseja instalar o app?"), onde o usuário confirma.
7. Pronto: app atualizado.

Se houver mais de um app que instale APK (o instalador do sistema, um gerenciador de arquivos,
etc.), o Android mostra a **escolha de aplicativo** — exatamente como quando se
toca num APK no gerenciador de arquivos.

## 2. Até onde vai a automação (honestidade)

- **Automático:** verificar versão, baixar o APK, validar o arquivo e chamar o
  instalador. Nada disso exige navegador nem ida ao GitHub.
- **Manual (por regra do Android):** o toque final de confirmação na tela do
  instalador. Um app comum **não** pode instalar outro APK sem essa confirmação;
  só apps com perfil privilegiado (root, sistema, dono do aparelho via MDM)
  conseguem. Fingir isso seria mentira — e quebraria na hora.
- **Play Store (futuro):** o mesmo botão passa a abrir a loja. A Play Store faz
  o download e a instalação; o manifesto continua só avisando. Basta deixar
  `apk_url` vazio e `page_url` apontando para a loja — **sem mexer no app**.

## 3. O manifesto (`updates/latest.json`)

Fica no repositório e é servido como arquivo cru:

```text
https://raw.githubusercontent.com/Malandrox0/mauxSI-agente/refs/heads/<branch>/updates/latest.json
```

```json
{
  "versionCode": 4,
  "versionName": "1.3",
  "notes": "Correções e melhorias.",
  "apk_url": "https://github.com/Malandrox0/mauxSI-agente/releases/download/v1.3/mauxsi-1.3.apk",
  "apk_sha256": "cole-aqui-o-sha256-do-apk",
  "page_url": "https://github.com/Malandrox0/mauxSI-agente/releases"
}
```

| Campo | Obrigatório | Significado |
|---|---|---|
| `versionCode` | sim | inteiro comparado com o instalado. **Só maior que o instalado dispara o aviso.** |
| `versionName` | sim | texto mostrado ao usuário (ex.: `1.3`). |
| `notes` | não | uma linha curta do que mudou. |
| `apk_url` | não | link **HTTPS do GitHub** para o APK (asset de Release). Vazio = não baixa, abre `page_url`. |
| `apk_sha256` | recomendado | hash SHA-256 do APK. Se não conferir, o app **descarta** o arquivo. |
| `page_url` | não | página de releases (fallback e caso Play Store). |

Endereço usado pelo app: `apps/android/mauxsi/app/src/main/res/values/config.xml`
(`update_manifest_url`).

> **PENDENTE:** hoje aponta para a branch `cell/import-apk-v0`. Ao integrar na
> `main`, trocar para `.../refs/heads/main/updates/latest.json` e gerar versão nova.

## 4. Publicar uma atualização (checklist completo)

1. **Aumentar** `versionCode` e `versionName` em `apps/android/mauxsi/app/module.toml`.
2. Testes passando (`python3 tests/test_core.py -v`, `python3 tests/test_capabilities.py -v`).
3. Gerar o APK no CodeAssist: tarefa `assemble:app:release` (ou `assemble:app:debug`
   para teste). Saída: `app/build/outputs/apk/<tipo>/`.
4. Copiar o APK para uma pasta que o navegador alcance.
5. No GitHub: **Releases → Draft a new release**, tag `v1.3`, anexar o APK, publicar.
6. Pegar a URL do asset (`.../releases/download/v1.3/mauxsi-1.3.apk`).
7. Calcular o hash (Termux: `sha256sum mauxsi-1.3.apk`).
8. Editar `updates/latest.json` com `versionCode`, `versionName`, `apk_url`, `apk_sha256`.
9. Commit + push na branch da missão.
10. No aparelho: app → aba **Status** → **Verificar atualização**.

`versionCode` repetido = ninguém recebe aviso. É o erro mais comum.

### 4.1 Publicar em um comando (Termux) — sem token no repositório

O script `runtimes/android/publish_release.sh` faz os passos 5 a 9 acima de uma
vez: cria/reaproveita a Release, envia o APK, calcula o SHA-256 e atualiza
`updates/latest.json` (commit direto pela API, na branch informada).

**Preparar o token, uma única vez** (fine-grained, só este repositório,
permissão `Contents: Read and write`):

```bash
mkdir -p ~/.mauxsi && chmod 700 ~/.mauxsi
printf '%s' 'COLE_O_TOKEN_AQUI' > ~/.mauxsi/token
chmod 600 ~/.mauxsi/token
```

O arquivo fica **fora do repositório** e **fora do APK**. Para trocar/revogar,
basta apagar o arquivo e gerar outro token.

**Publicar:**

```bash
cd ~/mauxSI-agente
git pull
bash runtimes/android/publish_release.sh ~/storage/downloads/mauxsi-1.2.apk \
     --notes "O app agora baixa e instala a atualização."
```

- `versionCode` e `versionName` vêm de `module.toml` (aumente antes!).
- `--dry-run` mostra versão, tamanho e SHA sem enviar nada.
- `--no-manifest` publica só a Release.
- `--branch main` para quando a branch for integrada.
- Para pegar o APK do CodeAssist sem procurar: `termux-setup-storage` uma vez, e
  copie com um gerenciador de arquivos para `Download/` (o Termux lê `~/storage/downloads`).

Se o token estiver com permissão de leitura para outros apps, o script avisa.

**Depois de publicar**, o manifesto já foi comitado direto no GitHub. Para o
repositório local não ficar com diferença pendente:

```bash
git checkout -- updates/latest.json && git pull --ff-only
```


### Teste sem publicar versão nova

Dá para provar o fluxo inteiro com um único APK:

1. Instalar o app 1.2 (`versionCode` 3).
2. Publicar o **mesmo** APK como asset de release.
3. Manifesto com `versionCode` 4 apontando para esse APK.
4. Abrir o app → "Nova versão 1.3 disponível" → Baixar e instalar → Instalar.
5. O instalador do sistema abre e reinstala o mesmo APK (assinatura igual): a
   tela "App instalado" prova que o caminho download → instalador funciona.

## 5. O que o app faz com o arquivo baixado

- Baixa **streaming** (sem carregar o APK na memória), com progresso em %.
- Grava em `cache/apk/`, com extensão `.part` até terminar.
- Limites: só HTTPS; **somente hosts do GitHub** (`github.com`,
  `*.githubusercontent.com`); máximo 120 MB.
- Confere se o arquivo é um ZIP válido (todo APK é) e, se o manifesto trouxer
  `apk_sha256`, confere o hash. Divergência = apaga e avisa.
- **Confere a versão do próprio APK baixado** (`versionCode` lido do arquivo). Se
  não for maior que a instalada, descarta e explica — é a proteção contra
  manifesto errado ou APK publicado trocado (foi assim que um teste pegou um
  laço de "atualizar" que nunca atualizava).
- **PARAR TUDO** cancela o download em andamento.
- O APK é entregue ao instalador por `content://` (provider interno, não exposto
  a outros apps), então não precisa de permissão de armazenamento.
- Permissão necessária: **"instalar apps desconhecidos"** para o mauxSI. Na
  primeira vez o app abre a tela certa do Android para o usuário liberar.

## 6. Segurança (não negociável)

- O manifesto é **conteúdo externo**: DADO, nunca instrução. Só os campos da
  tabela são lidos; o resto é ignorado.
- Endereço de APK fora do GitHub ou sem HTTPS é **recusado**.
- Hash confere → instala; hash diverge → descarta (proteção contra arquivo trocado).
- O app nunca instala em silêncio: o sistema sempre pergunta.
- Nenhum token, chave ou keystore entra no repositório (ele é público).

## 7. Limitações conhecidas

- **Assinatura:** o APK novo precisa ser assinado com a **mesma chave** do
  instalado. Builds de debug do mesmo CodeAssist usam a mesma chave (funciona);
  misturar debug e release quebra ("app não instalado") e exige desinstalar.
  Para distribuir de verdade, criar uma chave de release e guardá-la fora do Git.
- **Downgrade:** Android não instala `versionCode` menor por cima do maior.
- **Cache do GitHub:** `raw.githubusercontent.com` pode demorar alguns minutos
  para refletir um push.
- **Play Store:** publicar o app lá torna este caminho de APK proibido pelas
  regras da loja; nesse momento, usar `page_url` (a loja cuida de tudo).

## 8. Segredos e automação (leia antes de pensar em "token escondido")

**Token dentro do APK não existe.** O APK é um ZIP: qualquer pessoa baixa,
descompacta e roda `strings` (ou abre no jadx/apktool — que estão instalados no
próprio aparelho de teste). Comprimir, criptografar e ofuscar não muda isso: se
o app precisa usar o token, ele precisa decifrá-lo em execução, e a chave para
isso também vai no APK. O tempo para extrair é de minutos, não de dias.

Além do risco técnico, o GitHub **varre repositórios públicos** em busca de
tokens válidos e **revoga automaticamente** o que encontra. Pior: um token com
poder de escrita vazado permite apagar o repositório.

Regra do projeto (não negociável): **nenhum token, chave ou keystore no
repositório nem no APK**. O repositório é público.

O que fazer no lugar:

| Necessidade | Onde o segredo fica | Como funciona |
|---|---|---|
| App verificar/baixar atualização | **nenhum segredo** | asset de Release público + `apk_url` no manifesto |
| Publicar APK automaticamente ao dar push | *Secrets* do GitHub Actions | o workflow assina e publica; o token nunca aparece no código |
| Publicar APK a partir do celular (Termux) | arquivo privado do Termux (`~/.mauxsi/token`) ou variável de ambiente | `runtimes/android/publish_release.sh`; token **fine-grained**, só neste repositório, só `Contents: write` |
| Chave de API de modelo (LLM) usada pelo agente | digitada pelo usuário no app, guardada no **Android Keystore** | nunca empacotada; cada usuário usa a própria chave |

Se um token vazar, mesmo que "escondido": **revogar na hora** em
GitHub → Settings → Developer settings → Tokens.

