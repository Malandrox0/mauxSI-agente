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
        "Descreve as capacidades detectadas pelo Windows Runtime usando "
        "descoberta passiva. Nao cria, escreve ou remove arquivos, nao executa "
        "subprocessos e nao altera o sistema."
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

- Não executa comandos externos nem subprocessos.
- Não cria, escreve ou remove arquivos.
- Não altera o sistema.
- Não concede autorização.
- Não usa caminho alternativo para chamar a função diretamente.
- A descoberta é passiva (`discover_passive`); `workspace.writable` reflete
  permissão (`os.access`), não um teste de escrita.
- Sondagens de versão (PowerShell/Git) são desligadas na ferramenta READ; quando
  necessárias, são uma operação explícita fora dela.
- O teste real de escrita é `workspace_write_probe`, `Risk.WRITE`, registrado
  separadamente e sujeito a aprovação; não é ferramenta operacional.
- `register_describe_capabilities`/`create_describe_capabilities_tool` não aceitam
  `**runtime_kwargs`; runtime ou relatório devem ser explícitos.
- Runtime fornecido precisa implementar `discover_passive()`; não há fallback para
  `discover()`. Runtime sem o contrato falha fechado.
- A consulta pública do registry usa `get_spec()`/`list()`/`manifest()` e não
  devolve o callable; `resolve()` é reservado à fronteira do `AgentCore`.
- A CLI é estritamente passiva e não oferece `--probe-versions`.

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
  execução (`validate_path`/`WorkspacePolicy`). Nomes 8.3 continuam sem expansão.
- A leitura de arquivos usa identidade por handle (`read_file_verified`): hard
  links com mais de um link e reparse points são negados e a janela TOCTOU é
  reduzida. Isso não é atomicidade total nem sandbox: o conteúdo do objeto pode
  mudar após a abertura e não há isolação de processo.
- A composição de produção (`apps/desktop`) continua pendente (A-02). O adaptador e
  os testes não constituem composition root.
- O manifesto e o snapshot imutável protegem nome/risco/plataformas contra mutação
  pós-registro (A-03 resolvido quanto à integridade). Eles não provam o
  comportamento da função e não substituem sandbox.
- A auditoria persistente (`PersistentAuditSink`) tem hash chain, rotação,
  retenção e redaction, mas `require_audit` é opt-in nesta missão. A composição de
  produção deve fornecer o sink e `require_audit=True`. A integridade é local e
  detectável, não resistente a um adversário com controle total do arquivo.
- `PersistentAuditSink` valida a cadeia histórica completa na inicialização e
  rejeita corrupção/truncamento/sequência quebrada antes de gravar. A retenção pode
  remover o início legítimo (`anchored=False`), mas não remove buracos internos.
- `ToolRegistry.get()` foi removido; `get_spec()` expõe somente metadados. Código
  Python confiável no mesmo processo ainda pode usar `resolve()` na fronteira do
  `AgentCore`; isso não é sandbox.
- A CLI é estritamente passiva, não aplica `PolicyEngine` e não deve ser tratada
  como autorização. Sondagens ativas continuam sendo APIs internas explícitas, fora
  do caminho da CLI.
- O workspace precisa ser dedicado e específico (`WorkspacePolicy`); raiz de
  unidade, UNC, diretórios de sistema, home/Documents e caminhos ambíguos são
  rejeitados. `allow_broad=True` é uma exceção explícita e justificada.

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

Status: C-01..C-05, A-04, M-01..M-03 e B-01/B-02 corrigidos com regressão; A-03
resolvido quanto à integridade dos metadados pós-registro; A-01 parcialmente
resolvido (hard links negados e identidade por handle; sem sandbox/atomicidade
total); A-02 (composition root) continua pendente. A PC-003 não é declarada
consolidada automaticamente. Consulte a seção 11 de
`WINDOWS_RUNTIME_SECURITY_REVIEW.md` para detalhes e limitações.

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

## 11. PC-004.3 — correções P0 da auditoria PC-004.2

A PC-004.3 corrigiu F01, F02, F03/F04, F05 e F09 antes do composition root, sem
criar ferramentas reais de operação do desktop:

- **F01 — READ sem efeitos colaterais:** `describe_capabilities` usa
  `discover_passive()`, que não cria/escreve/remove arquivos e não executa
  subprocessos. `workspace.writable` consulta permissão, não escreve. Sondagens de
  versão e o teste de escrita são operações separadas; o teste de escrita é
  `workspace_write_probe` (`Risk.WRITE`) e exige aprovação. O adaptador não aceita
  mais `**runtime_kwargs`.
- **F02 — argumentos imutáveis na aprovação:** política, approver e execução
  recebem cópias independentes; mutações do approver são descartadas e uma
  revalidação final reconstrói os argumentos canônicos. Falha de cópia/validação
  nega sem executar.
- **F03/F04 — hard links e TOCTOU:** `read_file` usa `read_file_verified`, que abre
  por handle (`CreateFileW` + `FILE_FLAG_OPEN_REPARSE_POINT`), compara volume/file
  ID, exige um único hard link e valida o caminho final do handle contra a
  `WorkspacePolicy`. Symlink/junction/reparse são negados; POSIX usa `O_NOFOLLOW` +
  `/proc/self/fd` e falha fechado sem suporte. Persiste a possibilidade de outro
  processo alterar o conteúdo após a abertura; não há sandbox nem atomicidade total.
- **F05 — workspace específico:** `WorkspacePolicy` rejeita raiz de unidade, UNC,
  diretórios de sistema, home/Documents/Desktop e caminhos inexistentes, junction,
  symlink ou ambíguos. `allow_broad=True` é exceção explícita que ainda rejeita
  raiz de unidade e raízes protegidas.
- **F09 — auditoria persistente:** `PersistentAuditSink` grava JSON Lines com hash
  chain, sequência, rotação, retenção, redaction e verificação de integridade.
  `AgentCore` aceita sink com `append`, expõe `events` como tupla e oferece
  `require_audit=True` (falha na construção sem sink). Sink indisponível antes nega
  a execução; falha depois retorna `ok=False` sem fingir que nada ocorreu.

Comandos de validação da PC-004.3:

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q packages runtimes tests
```

Resultado no Windows real: 8/8 em `test_core.py`, 297/297 em `tests/pc` e
`compileall` sem erro. Testes novos: `tests/pc/test_pc0043_f01_passive.py`,
`test_pc0043_f02_approver.py`, `test_pc0043_file_identity.py`,
`test_pc0043_workspace.py`, `test_pc0043_audit.py` e
`test_pc0043_integration.py`.

A composição de produção (A-02), a sandbox/isolamento de processo, ferramentas
reais de desktop e PC-005 continuam fora desta missão. A auditoria persistente só
se torna obrigatória quando a composição passar `require_audit=True` e um sink.

## 12. PC-004.3.1 — fechamento das pendências

A PC-004.3.1 corrigiu as quatro pendências da revisão independente:

- **F01 residual:** runtime fornecido à ferramenta READ precisa implementar
  `discover_passive()`; não existe fallback para `discover()`. Runtime sem o
  contrato falha fechado.
- **F06:** `ToolRegistry.get()` foi removido. `get_spec()`, `list()` e `manifest()`
  expõem somente metadados; `resolve()` permanece na fronteira de execução do
  `AgentCore`.
- **F08:** a CLI é estritamente passiva, usa `discover_passive()` e não aceita
  `--probe-versions`. `--no-version-probes` continua aceita por compatibilidade e
  não ativa nada. PATH adulterado/executável falso não é executado.
- **F09 residual:** `PersistentAuditSink` valida toda a cadeia histórica na
  inicialização, incluindo arquivos rotacionados, campos obrigatórios, sequência,
  `prev_hash`, hash e continuidade. Cadeia corrompida não aceita nova gravação. A
  retenção remove apenas o prefixo mais antigo e produz `anchored=False` de forma
  legítima.

Comandos de validação:

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q packages runtimes tests
```

Resultado no Windows real: 8/8 em `test_core.py`, 321/321 em `tests/pc` e
`compileall` sem erro. Testes novos:
`tests/pc/test_pc0043_1_f01_passive_contract.py`,
`test_pc0043_1_f06_registry.py`, `test_pc0043_1_f08_cli.py` e
`test_pc0043_1_f09_audit_chain.py`.

A composição de produção (A-02), a sandbox, ferramentas reais de desktop e PC-005
continuam não implementadas. O runtime não é declarado pronto para produção e a
auditoria não é declarada inviolável.
