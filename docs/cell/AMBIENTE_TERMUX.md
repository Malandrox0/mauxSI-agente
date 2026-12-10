# AMBIENTE DO TERMUX — o que já quebrou e como contornar

**Data:** 07/12/2026
**Escopo:** aparelho de teste (Redmi, Android 14) rodando Termux + CodeAssist.
Fatos **medidos**, não suposições. Serve para a próxima sessão não redescobrir tudo.

---

## 1. DNS instável (o vilão mais frequente)

**Sintoma:** `Could not resolve host: api.github.com`, `[Errno 7] No address
associated with hostname`, `git fetch` morrendo no meio.

**O que foi observado:**
- O `resolv.conf` do Termux vinha com `8.8.8.8` / `8.8.4.4`, que a rede do
  aparelho bloqueia em parte.
- Trocar para `1.1.1.1` resolveu por um tempo, mas a falha é **intermitente por
  nome**: no mesmo minuto, `api.github.com` falhava no `curl` e funcionava no
  `python3`, ou vice-versa.
- `ping 1.1.1.1` sempre funciona → **não é falta de internet**; é resolução.

**Contorno aplicado:**
```bash
echo "nameserver 1.1.1.1" > $PREFIX/etc/resolv.conf
echo "nameserver 8.8.8.8" >> $PREFIX/etc/resolv.conf
```
E, no `publish_release.sh`: resolver os hosts com `python3` e fixar o IP no
`curl` (`--resolve`), além de repetir chamadas com `HTTP 000`.

**Correção de fundo:** Android → Configurações → Rede e internet → **DNS
privado** → "Nome do provedor" → `one.one.one.one`.

## 2. `github.com` bloqueado em algumas redes

**Sintoma:** `curl https://github.com` dá timeout, enquanto `api.github.com` e
`raw.githubusercontent.com` respondem.

**Consequência:** `git fetch/pull/push` **não funciona** nessas redes, porque o
protocolo do `git` passa em `github.com`. Não é configuração do aparelho.

**Contorno:** arquivos do repositório podem ser lidos/gravados pela API
(`api.github.com`), que funciona:

```bash
# baixar um arquivo do repo sem git
python3 - <<'PY'
import base64, json, os, urllib.request
tok = open(os.path.expanduser('~/.mauxsi/token')).read().strip()
url = "https://api.github.com/repos/Malandrox0/mauxSI-agente/contents/CAMINHO?ref=cell/import-apk-v0"
req = urllib.request.Request(url, headers={"Authorization": "Bearer " + tok,
        "Accept": "application/vnd.github+json", "User-Agent": "mauxsi"})
d = json.load(urllib.request.urlopen(req, timeout=30))
open(os.path.expanduser("~/arquivo"), "wb").write(base64.b64decode(d["content"]))
PY
```

O `publish_release.sh` usa só a API — por isso publica mesmo com `git` morto.

## 3. Termux não lê `Android/data` de outro app

**Sintoma:** `cp` do APK compilado dá `Permission denied`.

**Causa:** Android 11+ bloqueia `/Android/data/<outro app>`.

**Contorno:** copiar com um gerenciador de arquivos que tenha acesso a `Android/data` para
`/storage/emulated/0/Download/` e usar `~/storage/downloads/...` no Termux.
Caminho do build do app:

```text
/storage/emulated/0/Android/data/com.tyron.code/files/codeassist/projects/mauxsi/app/build/outputs/apk/debug/app-debug.apk
```

## 4. Clone do repositório pode estar velho

Se o `git` não atualiza, o `module.toml` local continua na versão antiga — e o
`publish_release.sh`, sem argumentos, publica a **versão errada** (aconteceu:
publicou 1.0 quando o app era 1.3).

**Proteções:**
- o script imprime `versão lida de: …`;
- o script **aborta** se o `versionCode` for menor que o publicado (`--force` para
  casos intencionais);
- o app **confere o `versionCode` do APK baixado** e recusa instalar se não for
  mais novo.

Quando o clone estiver velho, passe a versão explícita:
`--version 1.3 --code 4`.

## 5. Tokens de publicação

- **Fine-grained:** acesso a *Only select repositories* → este repositório, e
  permissão **Contents: Read and write**. Sem isso, criar Release dá
  `403 Resource not accessible by personal access token`.
- **Clássico:** escopo `repo` funciona, mas dá acesso a todos os repositórios.
- Guardar em `~/.mauxsi/token` com `chmod 600`; nunca no repositório nem no APK.
- Não usar `printf 'token' > arquivo` no terminal (fica no histórico). Usar:
  `read -rsp "token: " T && printf '%s' "$T" > ~/.mauxsi/token && chmod 600 ~/.mauxsi/token && unset T`

## 6. CodeAssist via MCP

- O relay pode responder `Session not found`: o cliente perdeu a sessão, mas o
  servidor no celular continua vivo. Um `initialize` novo no relay cria outra
  sessão e as ferramentas voltam a responder.
- Build/edição são feitos pelas ferramentas MCP; não há shell no CodeAssist.
