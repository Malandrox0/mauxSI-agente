# Missões que eu adianto sem você

**Projeto:** `mauxSI-app-desktop-work` (equipe PC)
**Branch:** `pc/app-desktop-composition`
**Espelho:** [`MISSOES_COM_PC.md`](MISSOES_COM_PC.md) — o que depende de você.

Condições reais desta fila: o PC está ligado e o OpenCode conectado, mas **você
não está na máquina**. Portanto:

- sem admin/UAC (não instalo Rust/MSVC nem assino nada);
- sem decisão de produto (modelo, provedor, autonomia, identidade);
- sem validação visual humana (eu valido DOM/build/testes, não “ficou bonito”);
- sem chave de API e sem download de modelo.

Tudo aqui é código Python/TypeScript, teste, doc ou configuração que roda nesta
máquina. Cada missão termina com teste, documentação e commit na branch — nunca
em `main`.

---

## Regras que eu sigo

- Não instalar software que exija admin.
- Não alterar `main` nem contratos compartilhados sem proposta formal.
- Não habilitar escrita/execução de ferramentas (P3/P10) sem sua autorização.
- Não declarar o `.exe` pronto sem build/instalação reais.
- Toda missão: testes + `compileall` + doc + commit + push na branch PC.

---

## Fila recomendada

| ID | Missão | Fase | Status | Entrega | Destrava |
|---|---|---|---|---|---|
| SEM-PC-01 | Handshake do sidecar em Python | P9.8b | ✅ Python + schema / ⏳ Rust | sidecar com token/sessão + testes | shell Tauri |
| SEM-PC-02 | Store de sessões/histórico | P9.5 | ✅ | JSONL atômico + testes | Chat com histórico |
| SEM-PC-03 | Endpoints de sessões + hardening da ponte | P9.8/P9.5 | ✅ | `/sessions`, `/info`, timeouts + testes | UI de histórico |
| SEM-PC-04 | Ferramentas READ `list_dir` e `search_text` | P3/P10.4 | ✅ | explorador read-only + testes | aba Operar útil |
| SEM-PC-05 | UI de sessões/explorador e estados | P9.3/P9.4 | ✅ (DOM/build) | telas reais + build | teste visual seu |
| SEM-PC-06 | Exportação/verificação de auditoria | P11.6 | ✅ | CLI + testes | diagnóstico |
| SEM-PC-07 | Harness de evals sem modelo | P11.7 | ✅ | cenários + relatório | qualidade |
| SEM-PC-08 | Matriz de segurança ampliada | P11.2/11.4 | ✅ | testes de borda | confiança |
| SEM-PC-09 | Docs P1/ADR/threat model | P1/P11 | ✅ | propostas e decisões | coordenação |
| SEM-PC-10 | Preparação do P13 (bundle, ícones, script) | P13.1/13.2 | ✅ (não validado) | config pronta | build/instalador |
| SEM-PC-11 | Workflow de CI Windows | P0/P11 | ✅ YAML válido / ⏳ não executado | `.github/workflows` | qualidade contínua |
| SEM-PC-12 | Estudo de modelo local (sem baixar) | P5 | ✅ | relatório de viabilidade | sua decisão |

> A ordem acima respeita dependências: 01 → 02 → 03 → 05 e 04 → 05. As demais
> podem entrar em paralelo.

> **Execução em 2026-12-07:** as 12 missões foram feitas até o limite sem admin.
> Detalhes, arquivos e testes em [`EXECUCAO_SEM_PC.md`](EXECUCAO_SEM_PC.md).
> A única pendência intencional é o **lado Rust do sidecar**, que só pode ser
> compilado depois da COM-PC-01; o contrato do handshake está documentado.

---

## SEM-PC-01 — Handshake do sidecar em Python (P9.8b)

**Por que agora:** é o caminho para o shell Tauri iniciar o núcleo sozinho, sem
token manual e sem variável de ambiente.

**Entrega:**

- `apps/desktop/sidecar.py`:
  - sobe `DesktopApplication` + `BridgeServer` em porta efêmera;
  - gera token por sessão em arquivo fora do workspace (nunca em `argv`);
  - emite um handshake JSON (`url`, `pid`, `started_at`) em stdout ou
    `--handshake-file`;
  - encerra de forma limpa ao fechar stdin/sinal e apaga o token;
  - detecta token/porta órfãos e falha com erro claro.
- Testes: handshake, token por sessão, porta efêmera, parada idempotente,
  arquivo ausente/corrompido, ausência de token no stdout.
- Esboço do lado Rust (`src-tauri/src/lib.rs`) para consumir o handshake,
  marcado como **não compilado** até a toolchain existir.

**Pronto quando:** testes Python passam e o handshake é reproduzível; o Rust
fica documentado como pendente de compilação.

---

## SEM-PC-02 — Store de sessões e histórico (P9.5)

**Entrega:**

- `apps/desktop/sessions.py` com raiz `%LOCALAPPDATA%\mauxSI\sessions`;
- uma sessão = arquivo JSONL com cabeçalho versionado + mensagens;
- operações: criar, listar, carregar, anexar, renomear, apagar;
- escrita atômica/append com `fsync`, lock por processo, limites de tamanho;
- sem segredos; caminhos validados; nomes de sessão sanitizados;
- testes de corrupção, concorrência, Unicode, sessão inexistente e limite.

**Pronto quando:** a suíte cobre criar/listar/anexar/carregar/apagar e falhas.

---

## SEM-PC-03 — Endpoints de sessões e hardening da ponte (P9.8/P9.5)

**Entrega:**

- rotas autenticadas:
  - `GET /sessions`, `POST /sessions`;
  - `GET /sessions/{id}`;
  - `POST /sessions/{id}/messages`;
- `GET /info` com versão/serviço/autonomia (sem expor token);
- timeout de socket, limite de cabeçalhos, erros estruturados (`code`), CORS e
  `Cache-Control` revisados;
- testes de corpo grande, JSON inválido, id inexistente, concorrência e
  desligamento no meio da requisição.

**Pronto quando:** testes da ponte passam e a UI consegue listar/criar sessão.

---

## SEM-PC-04 — Ferramentas READ `list_dir` e `search_text` (P3/P10.4)

**Por que é seguro:** continuam **somente leitura**, com `WorkspacePolicy`,
limites e auditoria. Não habilitam escrita nem terminal.

**Entrega (preferencialmente em `apps/desktop/`, sem tocar contratos
compartilhados):**

- `list_dir(path)`: nomes, tipo, tamanho e data; máx. 500 entradas; sem seguir
  link/junction; nega fora do workspace.
- `search_text(path, pattern, max_matches)`: busca literal/regex simples em
  arquivos de texto; máx. 1 MB por arquivo e 200 resultados; ignora binários.
- registro no composition root e atualização de `/tools`;
- testes de traversal, link, arquivo grande, binário, UTF-8 inválido e fora do
  workspace.

**Pronto quando:** `/tools` lista as novas ferramentas READ e os testes cobrem
permitido/negado.

---

## SEM-PC-05 — UI de sessões/explorador e estados (P9.3/P9.4)

**Entrega:**

- lista de sessões (criar, selecionar, renomear, apagar);
- painel Operar com explorador simples usando `list_dir` + `read_file`;
- Chat com estrutura de mensagens e estado explícito “modelo não configurado”
  (sem simular resposta);
- estados de erro/carregando/vazio, foco, teclado e responsividade;
- `npm run build` + validação de DOM no navegador.

**Pronto quando:** build passa e os fluxos de sessão/leitura funcionam no
navegador; o visual final continua dependendo da sua validação (COM-PC-13).

---

## SEM-PC-06 — Exportação e verificação de auditoria (P11.6)

**Entrega:**

- CLI `python -m apps.desktop.audit --verify` e `--export --out <arquivo>`;
- exportação JSONL/CSV com campos estáveis e sem token;
- relatório de integridade (primeiro/último evento, contagem, quebra de cadeia);
- testes com cadeia válida, corrompida e arquivo vazio.

**Pronto quando:** reconstruir uma execução a partir do export for possível.

---

## SEM-PC-07 — Harness de evals sem modelo (P11.7)

**Entrega:**

- cenários em JSON: chamada de ferramenta, contexto e decisão esperada;
- runner que executa pelo `DesktopApplication` e compara com o esperado;
- relatório com passa/falha e motivo da política;
- cenários de path, autonomia, ferramenta desconhecida, auditoria e limites.

**Pronto quando:** `python -m apps.desktop.evals` roda e gera relatório.

---

## SEM-PC-08 — Matriz de segurança ampliada (P11.2/P11.4)

**Entrega:** testes adicionais (sem mudar a política) para:

- caminhos com `..`, `%VAR%`, UNC, drive relativo, ponto/espaço final;
- symlink/junction/hard link no workspace;
- token ausente/curto/errado e CORS;
- corpo grande, JSON inválido, rota desconhecida;
- cadeia de auditoria corrompida e reinício;
- concorrência na ponte e encerramento com requisição em voo.

**Pronto quando:** a matriz está documentada e verde.

---

## SEM-PC-09 — Documentos P1/ADR/threat model (P1/P11)

**Entrega:**

- relatório formal PC/Cell do estado atual (contratos, fronteiras, mudanças);
- propostas em `docs/contract-changes/` para qualquer mudança compartilhada
  (nada aplicado sem coordenação);
- ADRs: ponte REST, token por sessão, storage de sessões, sidecar;
- threat model do desktop e runbook de diagnóstico.

**Pronto quando:** outro time consegue revisar sem ler o código todo.

---

## SEM-PC-10 — Preparação do P13 (P13.1/P13.2)

**Entrega (sem executar build):**

- `bundle.active: true`, alvos NSIS/MSI, metadados e versão;
- ícones placeholder gerados localmente (PNG/ICO) para o build não falhar;
- script `scripts/build-desktop.ps1` com checagens de toolchain;
- checklist de release e de instalação limpa/atualização/desinstalação.

**Limite:** nada disso é “instalador pronto” até a COM-PC-05 rodar de verdade.

---

## SEM-PC-11 — Workflow de CI Windows (P0/P11)

**Entrega:**

- `.github/workflows/pc.yml` com Python + `unittest` no Windows e build da UI;
- cache de npm e artefatos de teste;
- **aviso:** altera o repositório compartilhado; precisa de coordenação antes de
  merge em `main`.

**Pronto quando:** o workflow estiver validado em uma branch/PR, não direto na
`main`.

---

## SEM-PC-12 — Estudo de modelo local (P5, sem download)

**Entrega:**

- relatório com CPU/RAM/GPU/disco reais, candidatos GGUF, quantizações e
  estimativa de viabilidade;
- comparação com API externa (custo/privacidade/latência);
- recomendação para a sua decisão COM-PC-06.

**Limite:** não baixa modelo nem mede tokens/s de verdade sem sua autorização.

---

## O que eu NÃO faço sozinho

| Item | Motivo | Onde está |
|---|---|---|
| Instalar Rust/MSVC | exige admin/UAC | COM-PC-01 |
| Compilar o `.exe` | depende da toolchain | COM-PC-02 |
| Gerar/assinar instalador | depende do build e da sua decisão | COM-PC-04/05 |
| Chat real | depende de modelo/provedor/chave | COM-PC-06/07 |
| Habilitar escrita/terminal | exige sandbox + sua autorização | COM-PC-11 |
| Mudar contratos compartilhados | coordenação PC/Cell | SEM-PC-09 |
| Declarar “pronto” | exige build + instalação + UAT | COM-PC-18/19 |

---

## Como me autorizar

Você pode responder só com os IDs, por exemplo:

```text
Pode seguir SEM-PC-01, SEM-PC-02 e SEM-PC-04.
```

Sem instrução nova, eu sigo pela ordem da fila a partir de **SEM-PC-01**, sempre
com teste + doc + commit na branch `pc/app-desktop-composition`. Se uma missão
esbarrar em decisão sua, eu paro, registro o bloqueio e pulo para a próxima que
não dependa dela.
