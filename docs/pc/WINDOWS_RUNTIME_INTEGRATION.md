# Windows Runtime — Integração com Agent Core (PC-002)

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
ToolRegistry.get("describe_capabilities")
        |
        v
PolicyEngine.evaluate(spec, call)
        |
        +---- DENY  -> ToolResult(ok=False, error="negado: ...")
        |
        +---- ASK   -> aprovação -> ALLOW ou DENY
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

## 7. Limitações

- O cache do relatório é em memória e vive enquanto o provider existir.
- A ferramenta é registrada manualmente no registry; a montagem do registry de
  produção do app desktop ainda será definida.
- O adaptador ajusta `sys.path` para importar os pacotes compartilhados; uma
  evolução futura pode tornar `packages` um pacote instalável.
- O relatório reflete o momento da descoberta/cache; não é monitoramento contínuo.

## 8. Comandos de validação

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q runtimes tests/pc
python -m runtimes.desktop.cli --format json --no-version-probes
```
