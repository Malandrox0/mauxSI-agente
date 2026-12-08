# RELATÓRIO DE MISSÃO — C0 (Preparação do celular)

**Data:** 07/12/2026
**Responsáveis:** usuário (aprovação e teste) + OpenCode no PC (execução) + IA auxiliar (planejamento)

---

## Objetivo

Celular pronto para trabalhar, com o OpenCode operando: ferramentas instaladas, repositório clonado, testes passando e perfil do aparelho registrado.

## Arquivos criados/alterados

| Arquivo | O que mudou |
|---|---|
| `docs/cell/DEVICE_PROFILE.md` | **novo** — perfil do aparelho medido (C0.4) |
| `docs/cell/ROADMAP.md` | seção 8 atualizada com o estado real |
| `apps/android/mauxsi/AGENTS.md` | estado real (ponte testada, projeto no monorepo) |
| `packages/security/__init__.py` | **correção de bug** descoberta na C0.3 |
| `tests/test_core.py` | teste de regressão para o caminho do Termux |

## Comandos rodados e saída resumida

```text
# Termux (aparelho)
pkg upgrade -y                 # git 2.56.0 -> 2.56.1, python 3.14, nodejs-lts 24
git clone https://github.com/Malandrox0/mauxSI-agente.git
git checkout cell/import-apk-v0
python3 tests/test_core.py -v
```

```text
# CodeAssist (aparelho, via MCP)
run_task assemble:app:debug    -> BUILD SUCCESSFUL, project_diagnostics: nenhum
run_program (sonda temporária) -> dados do DEVICE_PROFILE (sonda apagada depois)
```

## Testes

| Ambiente | Antes | Depois |
|---|---|---|
| PC (Windows) | 8/8 | **9/9** |
| Aparelho (Termux, Android 14) | 5/8 ❌ | **9/9 ✅** |

`Ran 9 tests in 0.014s — OK`

## Problemas e decisões

1. **Bug real só visível no Android.** O Policy Engine bloqueava `/data/data` para proteger dados de outros apps; no Termux o `HOME` e o `TMPDIR` ficam em `/data/data/com.termux/...`, então o agente negava leitura do próprio workspace (3 testes falhavam no celular e passavam no PC).
   **Decisão:** `is_protected()` normaliza o caminho (`realpath` + `normcase`) e libera **primeiro** o próprio ambiente (`HOME`, `TMPDIR`, `PREFIX`); dados de outros apps continuam negados. Adicionado `/data/user` (alias de `/data/data` no Android). Teste de regressão cobre os dois lados.
   ⚠️ `packages/*` é pasta compartilhada: a mudança é um bugfix sem alteração de contrato, mas **precisa do aval da equipe PC**.

2. **`git clone` falhava com "Could not resolve host"** enquanto `ping github.com` resolvia. Causa: toolchain desatualizado no Termux (`git` + `ca-certificates`/`resolv-conf`). Resolvido com `pkg upgrade -y` (git 2.56.1-1). Nenhum ajuste de DNS foi necessário.

3. **Sonda de diagnóstico no CodeAssist.** `run_program` compila o módulo inteiro e o `R` só existe no build completo, então não roda dentro do módulo `app`. Solução reprodutível: módulo `android-lib` temporário (`probe`) → `run_program` → `remove_module` + `delete_path`. Documentado no DEVICE_PROFILE.

## Critérios de aceitação da C0

| Critério | Estado |
|---|---|
| Ferramentas instaladas no Termux (C0.1) | ✅ |
| OpenCode no Termux com provedor (C0.2) | ✅ (em uso) |
| Repositório clonado e testes passando no aparelho (C0.3) | ✅ 9/9 |
| `DEVICE_PROFILE.md` preenchido (C0.4) | ✅ medido |

## Pendente

- [ ] Primeiro **commit feito pelo próprio OpenCode no celular** (critério formal da C0.2). O ambiente está pronto (git + identidade configurados); falta só executar a prova.
- [ ] Shizuku e bateria/térmica no `DEVICE_PROFILE.md` (dependem de `Context`, ficam para C1/C3.5).

## Próximo passo

**C1.1 — proposta do contrato `RuntimeCapabilities`** em `docs/contract-changes/0001-runtime-capabilities.md`, sujeita a acordo da equipe PC.
