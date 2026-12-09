# Perfil do dispositivo — equipe PC (P0.6)

**Data da medição:** 2026-12-07
**Worktree:** `C:\Users\Xavier\Desktop\projetoagenteia\mauxSI-app-desktop-work`
**Branch:** `pc/app-desktop-composition`
**Sistema:** Windows 11 Home, 64 bits
**Shell:** PowerShell (`pwsh`) no Windows

Este arquivo cumpre a missão **P0.6** do `docs/ROADMAP_PC.md`. Todos os valores
foram medidos na máquina real; nada foi presumido.

## 1. Sistema e hardware

| Item | Valor |
|---|---|
| Edição | Microsoft Windows 11 Home |
| Versão | 10.0.26200 |
| Build | 26200 |
| Arquitetura | 64 bits (AMD64) |
| CPU | Intel(R) Core(TM) i5-7300HQ CPU @ 2.50GHz |
| Núcleos físicos | 4 |
| Processadores lógicos | 4 |
| RAM total | 7,9 GB |
| Disco `C:` | 930,2 GB no total, ~256 GB livres (após a toolchain) |

## 2. Ferramentas de desenvolvimento

| Ferramenta | Versão / estado | Observação |
|---|---|---|
| Python | 3.14.7 | `python --version` |
| Git | 2.56.1.windows.2 | `git --version` |
| Node.js | 24.21.0 | `node --version` |
| npm | 11.19.0 | `npm --version` |
| Rust (`rustc`) | 1.100.1 (host `x86_64-pc-windows-msvc`) | instalado em 2026-12-09 |
| Cargo (`cargo`) | 1.100.1 | instalado em 2026-12-09 |
| MSVC Build Tools | 14.44.35207 + Windows SDK 10.0.26100.0 | `%ProgramFiles(x86)%\Microsoft Visual Studio\2022\BuildTools` |
| Tauri CLI | 2.13.0 | `npx @tauri-apps/cli --version` |
| WebView2 Runtime | 158.0.4370.61 | registro `EdgeUpdate\Clients` |

## 3. Situação das missões P0

| Missão | Situação | Evidência |
|---|---|---|
| P0.1 Versão/arquitetura/CPU/RAM/armazenamento | concluída | seções 1 e 2 |
| P0.2 Verificar Python/Git/Node/Rust/ferramentas | concluída | Rust/cargo/MSVC instalados em 2026-12-09 |
| P0.3 Verificar Tauri/WebView2 | concluída | WebView2, Tauri CLI, Rust e MSVC presentes |
| P0.4 Clonar e validar repositório | concluída | worktree e branch ativos |
| P0.5 Inspecionar contratos e estrutura | concluída | `packages/contracts`, `packages/*`, `runtimes/desktop` |
| P0.6 Criar `docs/pc/DEVICE_PROFILE.md` | concluída | este arquivo |
| P0.7 Registrar comandos de build/teste | concluída | seção 5 |

## 4. Bloqueio conhecido

~~O lado Rust/Tauri não estava validado porque `rustc`/`cargo` e o MSVC Build
Tools não estavam instalados.~~ **Resolvido em 2026-12-09 (COM-PC-01/02):** a
toolchain foi instalada com UAC e o build release, o sidecar embutido e o
instalador NSIS foram gerados e validados.

O núcleo Python, o composition root (A-02) e a ponte REST local (P9.8a) **foram**
validados no Windows real, com e sem o Tauri:

```bash
python -m unittest tests.pc.test_composition_root -v
python -m unittest tests.pc.test_desktop_bridge -v
python -m apps.desktop --workspace <workspace> --audit <audit> --json
python -m apps.desktop.bridge --workspace <workspace> --audit <audit> --port 8765 --print-token
```

## 5. Comandos de build e teste registrados

### Núcleo Python (validado)

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q packages runtimes apps tests
python -m apps.desktop --workspace <workspace> --audit <audit> --json
```

### Interface Vite/TypeScript (validada)

```bash
cd apps/desktop/ui
npm install
npm run build
npm run dev -- --host 127.0.0.1
```

- `npm install`: 18 pacotes; `esbuild` aprovado/reconstruído.
- `npm run build`: `tsc && vite build` OK.
- Fluxo Vite + ponte Python validado no navegador: health, `/tools` e
  `describe_capabilities` com dados reais.

### Interface Tauri (validada em 2026-12-09)

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\build-desktop.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\validate-app.ps1
```

- `mauxSI.exe` release: 9.224.704 bytes.
- Instalador NSIS: 11,89 MiB, instalado por usuário em `%LOCALAPPDATA%\mauxSI`.
- `validate-app.ps1` OK no release e no app instalado (sidecar, token, `/health`,
  `/info`, `/tools`, limpeza ao fechar).

## 6. Observações

- O ambiente é modesto (4 núcleos, ~8 GB de RAM). Modelos locais grandes (P5)
  exigirão avaliação de RAM/CPU e, provavelmente, modelos quantizados pequenos.
- O disco tem espaço livre suficiente para a toolchain Rust e para builds.
- O WebView2 já está presente, o que reduz uma dependência do Tauri no Windows.
