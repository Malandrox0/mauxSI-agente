# Checklist de release do mauxSI desktop (P13)

Use junto com [`MISSOES_COM_PC.md`](MISSOES_COM_PC.md). Nada aqui substitui o
build e a instalação reais.

## 1. Pré-requisitos de máquina

- [ ] Rust/cargo e MSVC Build Tools instalados (COM-PC-01).
- [ ] `rustup default stable-msvc` aplicado.
- [ ] WebView2 presente (já verificado no perfil).
- [ ] Node/npm e Python no PATH.
- [ ] Acesso à internet para o primeiro `npm install`/download de dependências
      do bundler (NSIS/WiX).

## 2. Antes do build

- [ ] `git pull` na branch `pc/app-desktop-composition`.
- [ ] `apps\desktop\dev.cmd --self-test` → `SELFTEST OK`.
- [ ] `python tests/test_core.py -v` → 8/8.
- [ ] `python -m unittest discover -s tests/pc -v` → tudo verde.
- [ ] `python -m compileall -q packages runtimes apps tests` → sem erro.
- [ ] `cd apps\desktop\ui && npm run build` → `tsc` + Vite OK.
- [ ] `powershell -File scripts\pc\prepare-sidecar.ps1` → `SIDECAR PRONTO`.
- [ ] `apps\desktop\ui\src-tauri\resources\sidecar\python.exe` existe.
- [ ] Versão em `package.json`, `Cargo.toml` e `tauri.conf.json` coerente.
- [ ] Ícones em `src-tauri/icons/` (placeholder atual; trocar por arte final).
- [ ] `bundle.active=true`, `targets=["nsis"]`, `icon` e `resources/sidecar/`
      configurados.

## 3. Build

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\build-desktop.ps1
```

Ou manual:

```powershell
cd apps\desktop\ui
npm run tauri build
```

- [ ] `src-tauri\target\release\mauxSI.exe` gerado.
- [ ] Instalador NSIS em `src-tauri\target\release\bundle\nsis\`.
- [ ] `sidecar\python.exe` e `sidecar\app\` presentes nos recursos do bundle.
- [ ] Build repetido gera o mesmo conjunto de artefatos (sem lixo manual).
- [ ] Log de build arquivado em `docs/pc/`.

## 3.1 Sidecar empacotado

- [ ] `powershell -File scripts\pc\validate-app.ps1` → `VALIDACAO OK`.
- [ ] O app abre **sem** console Python visível.
- [ ] A UI mostra “Conectado ✓” e lista as quatro ferramentas READ.
- [ ] Fechar a janela encerra o processo `python.exe` do sidecar.
- [ ] Os arquivos `runtime\handshake-*.json` e `runtime\token-*.txt` são
      apagados ao fechar.
- [ ] `workspace\`, `audit\` e `sessions\` são criados em
      `%LOCALAPPDATA%\<identifier>`.
- [ ] Testar em uma máquina sem Python instalado (ou com PATH sem Python).

## 4. Instalação limpa

- [ ] Instalar em máquina/pasta limpa.
- [ ] Abrir pelo menu Iniciar.
- [ ] Verificar janela, título, ícone e versão.
- [ ] Verificar criação de `%LOCALAPPDATA%\com.mauxsi.desktop`
      (`workspace`, `audit`, `sessions`, `runtime`).
- [ ] Verificar que o token é por sessão e não fica em `argv`.
- [ ] Fechar o app e confirmar que o sidecar Python encerrou.
- [ ] Reabrir e confirmar novo token.

## 5. Atualização

- [ ] Instalar versão nova por cima.
- [ ] Preservar workspace/sessões/auditoria conforme decisão (COM-PC-04).
- [ ] Confirmar migração de formato de sessão (se houver).
- [ ] Confirmar que a auditoria antiga continua verificável.

## 6. Desinstalação

- [ ] Desinstalar pelo Painel de Controle/Configurações.
- [ ] Confirmar remoção de binários e atalhos.
- [ ] Confirmar o que permaneceu em `%LOCALAPPDATA%` conforme decisão.
- [ ] Reinstalar e confirmar que dados preservados são lidos corretamente.

## 7. Segurança e aceitação

- [ ] Revisar [`THREAT_MODEL.md`](THREAT_MODEL.md).
- [ ] Rodar [`TESTE_NO_PC.md`](TESTE_NO_PC.md) na instalação nova.
- [ ] Confirmar negações: fora do workspace, `C:\Windows`, links, paths
      ambíguos, ferramenta desconhecida, token errado.
- [ ] Confirmar auditoria encadeada e exportável.
- [ ] Assinar/aceitar riscos residuais (sem sandbox, sem assinatura etc.).
- [ ] Preencher o relatório final (COM-PC-19) e só então declarar pronto.

## 8. Artefatos a anexar no relatório

- Hashes SHA-256 do `.exe` e do instalador.
- Versões de Rust, MSVC, Node, Python, WebView2.
- Saída dos testes e do self-test.
- Logs de instalação/atualização/desinstalação.
- Lista de riscos aceitos e pendências.
