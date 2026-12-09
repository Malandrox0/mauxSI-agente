# Missões para quando você estiver no PC

**Projeto:** `mauxSI-app-desktop-work` (equipe PC)
**Branch:** `pc/app-desktop-composition`
**Espelho:** [`MISSOES_SEM_PC.md`](MISSOES_SEM_PC.md) — o que eu adianto sozinho.

Este arquivo lista **somente o que depende de você estar na máquina**: aprovar
UAC/admin, instalar ferramentas, tomar decisões de produto, validar visualmente e
assinar a aceitação. Cada missão tem passos, saída esperada e critério de pronto.

Legenda:

- 🔴 bloqueia o `mauxSI.exe` / build Tauri.
- 🟡 é decisão sua; sem ela eu não avanço naquela frente.
- 🟢 é validação manual/visual do que já existe.

---

## Sessão 0 — conferir o estado (5 min)

```powershell
cd C:\Users\Xavier\Desktop\projetoagenteia\mauxSI-app-desktop-work
git pull
apps\desktop\dev.cmd --self-test
```

**Pronto quando:** aparecer `SELFTEST OK: ponte, tools, capacidades, read_file e
sessoes validados.` e o git estiver sincronizado com `origin`.

Roteiro detalhado da UI: [`TESTE_NO_PC.md`](TESTE_NO_PC.md).

---

## Trilha A — destravar o `.exe`

### ✅ COM-PC-01 Instalar a toolchain Rust + MSVC

**Por que só você:** o instalador do Visual Studio Build Tools pede elevação
(UAC). Sem admin, o Tauri não compila no Windows.

**Passos (PowerShell como administrador):**

```powershell
winget install --id Rustlang.Rustup -e --accept-source-agreements --accept-package-agreements
winget install --id Microsoft.VisualStudio.2022.BuildTools -e --accept-source-agreements --accept-package-agreements --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"
```

Feche e reabra o terminal. Depois:

```powershell
rustup default stable-msvc
rustc -Vv
cargo -V
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
```

**Pronto quando:** `rustc` e `cargo` respondem, o `vswhere` imprime um caminho de
instalação e o Windows SDK aparece no Build Tools.

**Destrava:** COM-PC-02, P9.2 no shell real, P9.8b e P13.

---

### ✅ COM-PC-02 Validar build Tauri (dev e release)

```powershell
cd apps\desktop\ui
npm install
powershell -NoProfile -ExecutionPolicy Bypass -File ..\..\..\scripts\pc\prepare-sidecar.ps1
npm run tauri dev
```

O sidecar Python embutido é iniciado pelo Rust automaticamente. Para o build de
release + instalador:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\pc\build-desktop.ps1
```

Na janela do Tauri, clique em **Verificar conexão**, **Listar ferramentas**,
**Consultar capacidades**, crie uma sessão e use o explorador. Depois:

**Saída esperada:** `apps\desktop\ui\src-tauri\target\release\mauxSI.exe` e um
instalador NSIS em `src-tauri\target\release\bundle\nsis\`. A validação de
instalação limpa continua na COM-PC-05.

**Pronto quando:** a janela abre, os controles de status/sessões/explorador
funcionam e o `.exe` de release inicia sem erro.

**Registrar:** erros de console, versão do WebView2 e tempo de build.

---

### COM-PC-03 🟡 Aprovar o modo de inicialização do núcleo (P9.8b)

**Decisão tomada nesta fase:** Python **embeddable** oficial dentro dos recursos
do app (não depende de Python instalado). O shell Tauri inicia e encerra o
sidecar automaticamente.

- `scripts/pc/prepare-sidecar.ps1` baixa o runtime e copia o código.
- `apps/desktop/ui/src-tauri/src/lib.rs` inicia o sidecar, lê o handshake e
  entrega URL/token pela command `bridge_config`.
- `tauri.conf.json` empacota `resources/sidecar/` no instalador.
- Token por sessão em arquivo; nunca em `argv`; removido ao fechar.

**Sua confirmação:** abrir o app instalado e conferir visualmente; o
`scripts/pc/validate-app.ps1` já automatiza sidecar, token, diretórios e limpeza
(executado com sucesso em 2026-12-09).

---

### COM-PC-04 🟡 Definir rubrica de assinatura e atualização

- Assinatura de código (certificado) ou “não assinado” no primeiro teste?
- Canal de atualização (manual, GitHub Releases, servidor próprio)?
- O que preservar ao atualizar/desinstalar (workspace, sessões, auditoria)?

**Destrava:** COM-PC-05 e P13.3/P13.7.

---

### COM-PC-05 🟡 Gerar e testar o instalador (P13.2/P13.6/P13.7)

Depois da P13 de preparação (feita sem você):

```powershell
cd apps\desktop\ui
npm run tauri build
```

**Já validado em 2026-12-09 (silencioso, sem clique):**

- instalador gerado: `target\release\bundle\nsis\mauxSI_0.1.0_x64-setup.exe`
  (11,89 MiB);
- instalação em `%LOCALAPPDATA%\mauxSI` sem elevação;
- `mauxSI.exe` instalado + `sidecar\python.exe` presentes;
- `validate-app.ps1` no app instalado: tudo OK;
- desinstalação removeu binários e entrada do registro, preservou
  `%LOCALAPPDATA%\com.mauxsi.desktop`;
- reinstalação reutilizou os dados.

**Falta você:** abrir pelo menu Iniciar, usar Chat/Operar e confirmar
visualmente (itens 2 e 4, atualização por cima, ainda não têm versão nova).

**Testar:**

1. instalação limpa em uma pasta padrão;
2. primeiro início e criação de sessão;
3. `powershell -File scripts\pc\validate-app.ps1 -ExePath "C:\caminho\mauxSI.exe"`
   (sidecar, token, diretórios e limpeza automática);
4. atualização por cima (dados preservados conforme decisão);
5. desinstalação;
6. reinstalação.

**Pronto quando:** instalar, abrir, usar, atualizar e desinstalar sem resíduo
inesperado — com evidência registrada.

---

## Trilha B — decisões de produto

### COM-PC-06 🟡 Modelo do Chat: local, externo ou híbrido (P5/P6)

Esta é a maior lacuna funcional. O Chat ainda não conversa porque não há modelo.

| Opção | Prós | Contras |
|---|---|---|
| Local (GGUF) | offline, privacidade, sem custo por token | 4 núcleos/8 GB; modelos pequenos e lentos |
| Externo (API) | qualidade e velocidade | chave, custo, rede, privacidade |
| Híbrido | fallback e escolha por tarefa | mais complexo |

**Decisão sua:** qual caminho primeiro, e qual provedor/modelo se externo.

**Destrava:** P9.4–P9.7 e o Chat de verdade.

---

### COM-PC-07 🟡 Credenciais e política de segredo (se externo)

- Onde a chave fica (Windows Credential Manager? DPAPI? arquivo do usuário?);
- o que nunca pode ir para log/auditoria;
- rotação e revogação;
- uso por outros perfis da máquina.

**Destrava:** P6 e o cadastro de provedores.

---

### COM-PC-08 🟡 Autonomia padrão e aprovações (P7/P10/P11)

Definir:

- nível inicial (`OBSERVADOR` hoje);
- quais categorias exigem aprovação explícita;
- como o usuário aprova (modal, fila, “sempre permitir” por sessão);
- o que a parada de emergência interrompe.

**Destrava:** P10.9/P10.10 e P11.5/P11.10.

---

### COM-PC-09 🟡 Dados, retenção e backup

- onde ficam sessões/histórico (hoje auditoria em `%LOCALAPPDATA%\mauxSI`);
- retenção (dias, tamanho, rotação);
- exportar/apagar dados do usuário;
- backup/restauração.

**Destrava:** P9.5 e P11.6.

---

### COM-PC-10 🟡 Identidade, alvo e distribuição

- nome final, ícone e identidade visual;
- versão mínima do Windows (10/11) e arquitetura (x64/ARM64);
- licença de uso e aviso de terceiros;
- telemetria/crash report (opt-in ou nenhum).

**Destrava:** P13.1/P13.5/P13.8.

---

### COM-PC-11 🟡 Habilitar escrita/execução? (P3/P10)

Hoje só existe leitura. Antes de `write_file`, `run_powershell` ou terminal:

- sandbox/isolamento mínimo;
- checkpoint e reversão;
- limites de saída e timeout;
- aprovação por operação destrutiva;
- testes de falha e recuperação.

**Decisão sua:** autorizar (e com qual escopo) ou manter somente leitura por
enquanto.

---

## Trilha C — validação manual e visual

### COM-PC-12 🟢 Rodar o roteiro de teste da UI

Seguir [`TESTE_NO_PC.md`](TESTE_NO_PC.md): status/ferramentas/capacidades, sessão
com mensagem na aba Chat, explorador e leitura na aba Operar (permitida +
negada). O app instalado já está em `%LOCALAPPDATA%\mauxSI\mauxSI.exe`. O Chat
ainda **não** responde com modelo. Enviar saída se algo divergir.

---

### COM-PC-13 🟢 Validar janela, acessibilidade e DPI (P9.3)

Com o Tauri compilado:

- abrir em 100%, 125% e 150% de escala;
- navegar só com teclado (Tab/Enter);
- conferir contraste e foco visível;
- redimensionar até o mínimo (900×600);
- testar tema claro/escuro do Windows;
- verificar se o texto não corta.

**Pronto quando:** nenhum controle fica inacessível ou ilegível.

---

### COM-PC-14 🟢 Validar fronteira do workspace e auditoria

- ler arquivo dentro do workspace (permitido);
- tentar `C:\Windows\...`, `..\..`, link/junction e caminho relativo (negados);
- conferir eventos na auditoria e exportar/verificar a cadeia:
  `python -m apps.desktop.audit --verify --json` e `--export --out auditoria.jsonl`;
- confirmar que o token **não** aparece em log nem no handshake.

---

### COM-PC-15 🟢 Validar ambiente real

- com antivírus/firewall ativos (o app não deve quebrar);
- sem internet (modo offline deve ser claro);
- com o proxy do trabalho ligado/desligado;
- após reiniciar o Windows (o app abre?);
- com outro usuário padrão da máquina (sem acesso indevido).

---

### COM-PC-16 🟢 Medir recursos e comportamento

- CPU/RAM em repouso e durante uma execução;
- tempo de abertura;
- o que acontece ao fechar no meio de uma tarefa;
- logs em `%LOCALAPPDATA%\mauxSI`.

**Destrava:** P11.8/P11.9 e ajuste de expectativa para modelo local.

---

## Trilha D — aceitação e release

### COM-PC-17 🟢 Revisão de segurança com você

Ler e assinar o relatório de segurança (policy, paths, auditoria, token, CORS,
limites) e registrar riscos aceitos (ex.: sem sandbox de processo).

---

### COM-PC-18 🟢 Teste de aceitação do usuário (UAT)

Executar o roteiro completo em uma instalação limpa e registrar:

- o que funcionou;
- o que falhou;
- o que faltou;
- decisão “pronto / não pronto”.

---

### COM-PC-19 🟢 Relatório final e tag (P13.8)

Somente depois de P9 + P13 com evidência de build, instalação, atualização,
segurança e UAT. Aí sim declaramos o `.exe` pronto.

---

## Ordem sugerida

| Sessão | Tempo | Missões | Resultado |
|---|---|---|---|
| 1 | 30–60 min | Sessão 0 + COM-PC-01 | Toolchain instalada |
| 2 | 30–60 min | COM-PC-02 | `.exe` de release gerado e janela validada |
| 3 | 20–30 min | COM-PC-12/13/14 | Bugs visuais e de fronteira encontrados |
| 4 | 20 min | COM-PC-06/08/09 | Decisões que destravam Chat e Operar |
| 5 | 30 min | COM-PC-05/15/16 | Instalador e ambiente real |
| 6 | 30 min | COM-PC-17/18/19 | Aceitação e relatório |

## O que NÃO precisa de você

Tudo que é código/teste/doc sem admin e sem decisão está em
[`MISSOES_SEM_PC.md`](MISSOES_SEM_PC.md). Eu sigo por lá enquanto você estiver
fora.
