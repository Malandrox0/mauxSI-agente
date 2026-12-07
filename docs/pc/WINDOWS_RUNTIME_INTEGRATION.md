# Windows Runtime - Integração com Agent Core (PC-002 + PC-003 + PC-004.1 + PC-004.1.1)

## 1. Objetivo

Este documento descreve como o Windows Runtime é consumido pelo Agent Core por meio
da ferramenta `describe_capabilities`, respeitando o Tool Registry, o Policy Engine
e a separação entre **capacidade detectada** e **permissão concedida**.

## 2. Arquitetura

```text
apps/desktop (futuro)
        |
        v
AgentCore.run_tool(ToolCall("describe_capabilities", ...))
        |
        v
sanitize_arguments (PC-004.1)
        |
        v
ToolRegistry.resolve("describe_capabilities")  -> snapshot revisado
        |
        v
PolicyEngine.evaluate(spec, call)  +  validação de risco/plataforma do snapshot
        |
        +---- DENY  -> policy.decided + tool.denied
        |
        +---- ASK   -> permission.asked -> policy.resolved -> ALLOW/DENY
        |
        +---- ALLOW -> describe_capabilities(...)
                          |
                          v
                 CapabilityReportProvider
                          |
                          v
                 WindowsRuntimeDiscovery
                          |
                          v
                   CapabilityReport
                          |
                          v
                     ToolResult
```

Componentes:

| Componente | Responsabilidade |
|---|---|
| `runtimes/desktop/integration.py` | Cria o `ToolSpec` e a função da ferramenta |
| `ToolRegistry` compartilhado | Localiza a ferramenta pelo nome |
| `AgentCore` compartilhado | Coordena a chamada e captura erros |
| `PolicyEngine` compartilhado | Decide ALLOW/ASK/DENY antes da execução |
| `WindowsRuntimeDiscovery` | Produz o `CapabilityReport` |
| `CapabilityReportProvider` | Injeta ou cacheia o relatório |

## 3. Contratos utilizados

Nenhum contrato compartilhado foi alterado.

| Contrato | Uso |
|---|---|
| `ToolSpec` | Metadados: nome, categoria, descrição, risco e plataformas |
| `ToolCall` | Solicitação feita pelo Agent Core |
| `ToolResult` | Resultado ou erro devolvido ao Agent Core |
| `Risk.READ` | Classificação da ferramenta de diagnóstico |
| `Autonomy`, `Decision` | Política de autorização existente |

O adaptador usa `packages/tools.ToolRegistry` e `packages/security.PolicyEngine`
sem reimplementá-los. O caminho de importação de `packages` é ajustado localmente
pelo adaptador porque o repositório não possui um pacote `packages/__init__.py`.

A PC-003 alterou a implementação interna da verificação de caminhos do
`PolicyEngine`. A PC-004.1 adicionou saneamento de argumentos, validação de
plataforma/risco e eventos de auditoria no `AgentCore`, sem alterar
`packages/contracts`. A API pública (`PolicyEngine(level, custom)` e
`evaluate(spec, call)`) e o contrato `PolicyDecision` permanecem iguais.

## 4. Ferramenta `describe_capabilities`

### Metadados

```python
CAPABILITY_TOOL_SPEC = ToolSpec(
    name="describe_capabilities",
    category="diagnostico",
    description=(
        "Descreve as capacidades detectadas pelo Windows Runtime. "
        "Somente leitura; nao executa comandos nem altera o sistema."
    ),
    risk=Risk.READ,
    platforms=("windows",),
)
```

### Registro

```python
from tools import ToolRegistry
from runtimes.desktop import register_describe_capabilities

registry = ToolRegistry()
spec = register_describe_capabilities(registry)
```

### Uso com Agent Core

```python
from contracts import ToolCall
from agent_core import AgentCore
from security import PolicyEngine

core = AgentCore(registry, PolicyEngine())
resultado = core.run_tool(ToolCall("describe_capabilities"))
```

### Retorno

Sem argumentos:

```json
{
  "permission_notice": "Capacidade detectada nao concede autorizacao. O Policy Engine decide cada chamada de ferramenta.",
  "report": {
    "schema_version": "pc-windows-discovery/0.1",
    "detected_at": "...",
    "system": { "...": "..." },
    "summary": { "available": 13, "...": 0 },
    "capabilities": [ { "id": "os.windows", "status": "available" } ],
    "errors": []
  }
}
```

Com filtro:

```python
ToolCall("describe_capabilities", {"capability_id": "workspace.writable"})
```

retorna:

```json
{
  "permission_notice": "...",
  "capability": { "id": "workspace.writable", "status": "available" }
}
```

`capability_id` inexistente ou de tipo inválido gera erro capturado pelo
`AgentCore` como `ToolResult(ok=False, error=...)`.

### Garantias

- Não executa comandos externos.
- Não escreve arquivos.
- Não altera o sistema.
- Não concede autorização.
- Não usa caminho alternativo para chamar a função diretamente.
- O relatório é produzido com `probe_versions=False` por padrão.

## 5. Fluxo de autorização comprovado nos testes

### ALLOW

`PolicyEngine(Autonomy.OBSERVADOR)` permite `Risk.READ`. A ferramenta é executada,
o runtime é consultado e `ToolResult(ok=True)` é devolvido.

### DENY

`PolicyEngine(Autonomy.PERSONALIZADO, custom={"diagnostico": Decision.DENY})`
retorna `DENY`. O teste garante que o runtime **não** é chamado e que
`ToolResult(ok=False, error="negado: ...")` é devolvido.

### ASK

`custom={"diagnostico": Decision.ASK}` aciona o `approver`:

- aprovado: ferramenta executada;
- negado: ferramenta não executada.

### Caminho bloqueado

Mesmo com `Risk.READ`, um `ToolCall` com `args={"path": "C:\\Windows\\System32\\..."}`
é negado antes da execução pelo `PolicyEngine`. O runtime não é chamado.

A partir da PC-003, a verificação:

- compara caminhos por componentes (`commonpath`), não por `startswith`;
- no Windows, ignora maiúsculas/minúsculas e aceita `/` e `\`;
- bloqueia exatamente as raízes `BLOCKED_PREFIXES` preservadas pelo projeto;
- não bloqueia `C:\WindowsApps`, `C:\WindowsBackup`, `/system_backup` ou
  `/data/application`;
- normaliza `.` e `..` de forma controlada;
- trata `\\?\`, `//` repetido, variável não resolvida e caminho relativo à unidade
  Windows como ambíguos e nega;
- inspeciona também argumentos alternativos (`target`, `destino`, listas e dicionários);
- não bloqueia caminho vazio, argumento ausente, `None` ou ferramenta sem caminho;
- nega argumento `path` de tipo inválido;
- continua valendo em `Autonomy.TOTAL` e antes da categoria em `PERSONALIZADO`.

A PC-004.1 acrescentou a fronteira de execução:

- mappings (`collections.abc.Mapping`) são inspecionados recursivamente;
- subclasses de `str` são rejeitadas antes de qualquer método virtualizável;
- `PathLike` é convertido uma única vez e a ferramenta recebe o valor canônico;
- a ferramenta de arquivo valida o caminho com `validate_path()` imediatamente antes
  da operação, incluindo `lstat`, `realpath`, reparse points e workspace;
- `read_file` exige `WorkspacePolicy` explícita e nega fora do workspace;
- ALLOW/DENY/ASK geram `policy.decided`; ASK gera também `permission.asked` e
  `policy.resolved`.

### Capacidade não é permissão

Testes ponta a ponta registram:

- `run_powershell` (`Risk.EXECUTE`) e `write_file` (`Risk.WRITE`);
- `describe_capabilities` (`Risk.READ`) retorna `powershell` e
  `workspace.writable` como `available`;
- em `OBSERVADOR`, `describe_capabilities` é permitida;
- `run_powershell` e `write_file` continuam negadas e suas funções não executam.

## 6. Testes ponta a ponta

Arquivo: `tests/pc/test_integration.py`.

Fluxo testado:

1. `AgentCore` recebe `ToolCall("describe_capabilities")`.
2. `ToolRegistry` localiza a ferramenta.
3. `PolicyEngine` é consultado.
4. `ALLOW`, `ASK` ou `DENY` é aplicado.
5. A função só executa quando autorizada.
6. O relatório é devolvido em `ToolResult.output`.
7. Nenhuma capacidade `available` libera outra ferramenta.

Testes adicionais cobrem cache do relatório, falha do runtime, argumento inválido,
id inexistente e serialização JSON.

A PC-003 acrescentou verificação da **quantidade real de chamadas**:

- ALLOW: runtime chamado exatamente 1 vez;
- DENY: runtime chamado 0 vezes;
- ASK aprovado: `approver` chamado 1 vez e runtime 1 vez;
- ASK negado: `approver` chamado 1 vez e runtime 0 vezes;
- caminho protegido: runtime 0 vezes;
- argumento de caminho inválido: runtime 0 vezes;
- argumento alternativo protegido: runtime 0 vezes.

Arquivos: `tests/pc/test_integration.py`, `tests/pc/test_policy_paths.py` e
`tests/pc/test_path_preservation.py`.

## 7. Limitações

- O cache do relatório é em memória e vive enquanto o provider existir.
- A ferramenta é registrada manualmente no registry; a montagem do registry de
  produção do app desktop ainda será definida.
- O adaptador ajusta `sys.path` para importar os pacotes compartilhados; uma
  evolução futura pode tornar `packages` um pacote instalável.
- O relatório reflete o momento da descoberta/cache; não é monitoramento contínuo.
- A verificação do Policy Engine é textual. Ela normaliza `.`/`..`, prefixos
  estendidos, separadores e pontos/espaços finais, mas não consulta o sistema de
  arquivos. A validação canônica de links/reparse/workspace ocorre no ponto de
  execução (`validate_path`/`WorkspacePolicy`). Nomes 8.3 e hard links permanecem
  limitações.
- Assim como na PC-002, a revalidação de caminho reduz mas não elimina a janela
  TOCTOU; a operação não é atômica.
- A composição de produção (`apps/desktop`) continua pendente (A-02). O adaptador e
  os testes não constituem composition root.
- O manifesto e o snapshot imutável protegem nome/risco/plataformas contra mutação
  pós-registro (A-03 resolvido quanto à integridade). Eles não provam o
  comportamento da função e não substituem sandbox.

## 8. Comandos de validação

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m unittest discover -s tests/pc -p "test_path_preservation.py" -v
python -m unittest discover -s tests/pc -p "test_policy_paths.py" -v
python -m unittest discover -s tests/pc -p "test_pc0041_arguments.py" -v
python -m unittest discover -s tests/pc -p "test_pc0041_paths.py" -v
python -m unittest discover -s tests/pc -p "test_pc0041_agent_boundary.py" -v
python -m unittest discover -s tests/pc -p "test_pc0041_1_registry.py" -v
python -m compileall -q packages runtimes tests
python -m runtimes.desktop.cli --format json --no-version-probes
```

## 9. PC-004.1 — fronteira de execução

A PC-004.1 corrigiu os achados da auditoria PC-004 sem criar ferramentas reais de
operação do desktop:

- `AgentCore` sanea argumentos antes da política e entrega à ferramenta exatamente
  a cópia canônica aprovada;
- `PolicyEngine` falha fechado para configuração inválida e risco inválido;
- `AgentCore` só executa com `Decision.ALLOW`, valida plataforma e registra
  `policy.decided`;
- `packages/security/paths.py` centraliza raízes protegidas, inspeção textual,
  `validate_path()` e `WorkspacePolicy`;
- `PathSafetyChecker` delega à política central;
- `read_file` exige workspace explícito e revalida antes do `open`;
- `ToolManifest` registra revisão explícita de nome, risco e plataformas.

Status: C-01..C-05, A-01, A-04, M-01..M-03 e B-01/B-02 corrigidos com regressão;
A-03 resolvido quanto à integridade dos metadados pós-registro; A-02 (composition
root) continua pendente. A PC-003 não é declarada consolidada automaticamente.
Consulte a seção 11 de `WINDOWS_RUNTIME_SECURITY_REVIEW.md` para detalhes e
limitações.

## 10. PC-004.1.1 — integridade do registro

A PC-004.1.1 corrigiu a fronteira de registro levantada pela revisão independente:

- `ToolManifest` passou a ser obrigatório em `ToolRegistry.register()`;
- registro sem manifesto, não revisado, com nome/risco/plataformas divergentes ou
  metadados inválidos é rejeitado;
- o registry guarda um snapshot `RegisteredTool` imutável (nome, categoria,
  descrição, risco, plataformas, função e manifesto) com fingerprint;
- `resolve()` revalida manifesto, metadados e fingerprint; `get()` devolve cópia
  independente de `ToolSpec` para compatibilidade;
- re-registrar o mesmo nome é rejeitado, impedindo substituição/rebaixamento;
- `AgentCore` usa `resolve()`, valida o snapshot, usa risco/plataformas revisados e
  revalida imediatamente antes de chamar a função;
- mutações em `spec.risk`, `spec.platforms`, `spec.name`, no retorno de `get()` ou no
  snapshot interno são negadas; WRITE/EXECUTE não podem ser rebaixados para READ
  depois do registro.

O manifesto continua sendo revisão, não sandbox: não prova que uma função READ não
escreve arquivos. Código não confiável ainda exige isolamento de processo. A
composição de produção (A-02) e a sandbox continuam pendentes.
