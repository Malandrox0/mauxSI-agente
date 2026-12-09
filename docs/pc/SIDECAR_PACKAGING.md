# Empacotamento do sidecar Python no `mauxSI.exe`

**Data:** 2026-12-09
**Branch:** `pc/app-desktop-composition`
**Objetivo:** explicar como o núcleo Python viaja dentro do app Tauri sem exigir
Python instalado na máquina do usuário.

## 1. Por que isso importa

O `mauxSI.exe` não é só a janela Tauri: a execução de ferramentas, a política e a
auditoria vivem no Python (`apps/desktop/sidecar.py`). Se o app depender do
Python do sistema, ele quebra em qualquer PC sem Python ou com versão diferente.

## 2. Decisão: Python embeddable oficial

O sidecar usa **somente a biblioteca padrão** do Python (verificado por análise
de imports: `contracts`, `security`, `tools`, `agent_core`, `runtimes` e
`apps` são todos locais). Por isso o pacote **embeddable** do python.org é
suficiente e mais simples que PyInstaller:

- sem pip, venv, site-packages ou dependências externas;
- `python.exe` assinado pela Python Software Foundation;
- download pequeno (~12,6 MB);
- versão fixa e reproduzível (`3.14.7` nesta fase).

PyInstaller continua como alternativa se no futuro entrarem dependências
externas, mas não é necessário agora.

## 3. Layout preparado

`scripts/pc/prepare-sidecar.ps1` monta:

```text
apps/desktop/ui/src-tauri/resources/sidecar/
  python.exe
  python314.dll
  python314.zip
  python314._pth        # python314.zip, ., app
  app/
    apps/
      __init__.py
      desktop/*.py
    packages/
      agent_core/
      contracts/
      security/
      tools/
    runtimes/
      desktop/
  VERSION.txt
```

O `_pth` é reescrito para incluir `app`, porque o pacote embeddable ignora
`PYTHONPATH`. O sidecar é iniciado com `current_dir` na raiz do sidecar.

## 4. Integração com o Tauri

`apps/desktop/ui/src-tauri/tauri.conf.json` declara:

```json
"bundle": {
  "resources": {
    "resources/sidecar/": "sidecar/"
  }
}
```

No app instalado, `resource_dir()/sidecar/python.exe` existe. O shell Rust:

1. cria `workspace`, `audit`, `sessions` e `runtime` em
   `app_local_data_dir()`;
2. gera nomes únicos para handshake e token;
3. inicia `python.exe -m apps.desktop.sidecar ...` com `CREATE_NO_WINDOW`;
4. espera o handshake JSON (até 20 s) e lê o token do arquivo indicado;
5. entrega `{url, token}` à UI pelo comando `bridge_config`;
6. encerra o processo e apaga token/handshake em `RunEvent::Exit`.

Em `tauri dev`, `resource_dir()` pode não conter os recursos. O Rust usa
`MAUXSI_SIDECAR_DIR` quando definido e, em builds de debug, cai para
`CARGO_MANIFEST_DIR/resources/sidecar`.

## 5. Como preparar e validar

```powershell
# 1. baixa/extrai o Python embeddable e copia o código
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\prepare-sidecar.ps1

# 2. valida imports e um handshake real no runtime embutido
#    (o próprio script faz isso e imprime "SIDECAR PRONTO")

# 3. build completo (testes + UI + sidecar + Tauri + instalador)
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\build-desktop.ps1
```

## 6. Segurança

- O token continua por sessão, em arquivo, e nunca em `argv`.
- O handshake não contém o token; contém apenas o caminho do arquivo.
- O runtime Python fica dentro dos recursos do app; não usa o Python do PATH
  quando empacotado.
- O sidecar herda o usuário atual; não há sandbox de processo. Isso continua
  registrado no [`THREAT_MODEL.md`](THREAT_MODEL.md).
- A assinatura de código do instalador ainda é decisão pendente (COM-PC-04).

## 7. Limitações desta fase

- O runtime é Windows x64; ARM64 exigiria outro pacote.
- Atualização do app precisa substituir o runtime inteiro (não há patch).
- O primeiro build baixa o Python embeddable e as dependências Rust/NSIS.
- Tamanho do instalador cresce ~13–20 MB por causa do runtime.
