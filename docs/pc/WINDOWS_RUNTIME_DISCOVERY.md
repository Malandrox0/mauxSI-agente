# Windows Runtime — Descoberta de capacidades (PC-001 + PC-002)

## 1. Objetivo

O Windows Runtime informa ao mauxSI-agente **o que o computador realmente oferece**
antes de qualquer ferramenta ser oferecida ou executada. Ele identifica ambiente,
ferramentas, diretórios e acesso ao workspace autorizado, produzindo um relatório
estruturado, serializável e legível.

**Importante:** descobrir que um recurso existe não significa que o Agent Core está
autorizado a usá-lo. A autorização continua sendo do Policy Engine.

A PC-002 adicionou hardening de caminhos e a ferramenta `describe_capabilities`.

## 2. Arquitetura do módulo

```text
runtimes/desktop/
├── __init__.py            API pública
├── capability_model.py    Capability, CapabilityReport, SystemInfo, DetectionError
├── probe_context.py       ProbeContext e implementação real das sondagens
├── path_safety.py         validação de symlinks, junctions, reparse points e TOCTOU
├── probes.py              detectores independentes e registro PROBES
├── discovery.py           WindowsRuntimeDiscovery e discover_capabilities()
├── integration.py         adaptador para Tool Registry + describe_capabilities
└── cli.py                 CLI opcional
```

Fluxo de descoberta:

```text
WindowsRuntimeDiscovery.discover()
  -> ProbeContext (real ou injetado nos testes)
  -> PROBES (um detector por capacidade)
  -> PathSafetyChecker para workspace.writable
  -> Capability (status + motivo + evidência + metadados)
  -> CapabilityReport (sistema + capacidades + erros)
  -> to_dict() / to_json() / to_text()
```

Responsabilidades separadas:

1. Identificação do ambiente: `probe_context.default_context()`.
2. Descoberta: funções `detect_*` em `probes.py`.
3. Classificação: `CapabilityStatus` e `_safe_probe()` em `discovery.py`.
4. Geração do relatório: `capability_model.py`.
5. Segurança de caminhos: `path_safety.py`.
6. Interface Python: `runtimes.desktop`.
7. Integração com Agent Core: `integration.py`.
8. Interface CLI: `python -m runtimes.desktop.cli`.
9. Testes: `tests/pc/test_discovery.py`, `test_hardening.py`, `test_integration.py`.

## 3. Modelo de capacidade

`Capability` possui:

| Campo | Finalidade |
|---|---|
| `id` | identificador estável, ex.: `workspace.writable` |
| `name` | nome legível |
| `status` | um dos quatro estados abaixo |
| `description` | o que a capacidade representa |
| `reason` | por que o estado foi atribuído |
| `evidence` | dados coletados, sem inventar recursos |
| `detected_at` | timestamp ISO 8601 em UTC |
| `metadata` | detalhes complementares, ex.: resultado da sonda de versão |

Estados obrigatórios:

| Estado | Significado |
|---|---|
| `available` | recurso identificado com evidência |
| `unavailable` | recurso ausente, inexistente ou não aplicável |
| `requires_permission` | acesso negado ou dependente de autorização externa |
| `unknown` | não foi possível determinar com segurança |

Novas capacidades são adicionadas criando uma `CapabilityDefinition` e incluindo-a
em `DEFINICOES`/`PROBES`. Não é necessário reescrever o motor.

## 4. Relatório

`CapabilityReport` contém:

- `schema_version`: `pc-windows-discovery/0.1`.
- `detected_at`: data/hora da detecção.
- `system`: OS, release, versão, arquitetura, plataforma, Python, workspace e ambiente.
- `summary`: contagem por estado.
- `capabilities`: lista de `Capability`.
- `errors`: falhas de detecção preservadas como evidência.

Métodos:

- `to_dict()` — dicionário serializável.
- `to_json(indent=2)` — JSON com `ensure_ascii=False`.
- `to_text()` — relatório legível para pessoas.
- `get(id)`, `is_available(id)`, `by_status(status)` — consultas para outros componentes.

## 5. Como executar

### Python

```python
from runtimes.desktop import discover_capabilities

relatorio = discover_capabilities(workspace=r"C:\proj\workspace")

if relatorio.is_available("workspace.writable"):
    print("workspace gravável")

print(relatorio.get("git").status.value)
print(relatorio.to_json())
print(relatorio.to_text())
```

Também é possível manter o objeto:

```python
from runtimes.desktop import WindowsRuntimeDiscovery

runtime = WindowsRuntimeDiscovery(workspace=r"C:\proj\workspace")
relatorio = runtime.discover()
```

Se `workspace` não for informado, o runtime usa a variável de ambiente
`MAUXSI_WORKSPACE`.

### CLI

```bash
python -m runtimes.desktop.cli
python -m runtimes.desktop.cli --format json --workspace C:\proj\workspace
python -m runtimes.desktop.cli --probe-versions
```

A sondagem de versão é **desativada por padrão**. Use `--probe-versions` para
habilitar explicitamente. `--no-version-probes` continua aceito por compatibilidade
e garante que nenhuma sondagem externa seja executada.

## 6. Capacidades implementadas

| id | Descrição |
|---|---|
| `os.windows` | Confirma Windows e registra release/versão/arquitetura |
| `os.version` | Versão informada pelo sistema |
| `os.architecture` | Arquitetura da máquina |
| `environment` | Plataforma, implementação Python e diretório atual |
| `python` | Interpretador em uso, versão e executável |
| `powershell` | Executável no PATH; versão só com `probe_versions=True` |
| `git` | Executável no PATH; versão só com `probe_versions=True` |
| `cmd` | Interpretador de comandos do Windows |
| `directories.user_home` | Diretório home do usuário |
| `workspace.configured` | Existência de workspace configurado |
| `workspace.exists` | Existência e tipo do workspace |
| `workspace.readable` | Possibilidade de leitura no workspace |
| `workspace.writable` | Escrita segura com arquivo temporário próprio |

## 7. Hardening de caminhos (PC-002)

`workspace.writable` não usa mais comparação textual de prefixos. O novo
`PathSafetyChecker` faz:

1. Expansão de `~` e variáveis de ambiente.
2. Detecção de variáveis não resolvidas (retorna `unknown`).
3. Normalização de caminhos relativos contra o `cwd` do contexto.
4. Normalização absoluta e comparação de componentes com `ntpath`/`posixpath`.
5. Verificação de diretórios protegidos com `commonpath`, não `startswith`.
   - `C:\Windows` bloqueia `C:\Windows\System32`.
   - `C:\WindowsApps` **não** é tratado como descendente de `C:\Windows`.
6. Caminhamento **componente a componente** antes de normalizar `..`, com
   `lstat` em cada etapa:
   - symlinks;
   - junctions;
   - reparse points (`FILE_ATTRIBUTE_REPARSE_POINT`).
   Isso impede que um caminho como `link\..` esconda o componente `link` da
   inspeção. Qualquer link encontrado cancela a escrita com `unknown`.
7. Resolução do caminho real com `os.path.realpath` e nova checagem de diretório
   protegido. Se o caminho resolvido não for comprovadamente o mesmo, retorna
   `unknown`.
8. Revalidação imediatamente antes da escrita (redução de TOCTOU). Se o workspace
   mudar entre as duas verificações, a escrita é cancelada.
9. Verificação do arquivo criado:
   - nome com prefixo `.mauxsi-probe-` e sufixo `.tmp`;
   - caminho real dentro do workspace;
   - diretório pai igual ao workspace autorizado;
   - arquivo regular, não link.
10. Limpeza apenas do arquivo criado pela própria sondagem. Se o arquivo não puder
    ser identificado com segurança como próprio, ele **não** é removido.

Limitação honesta: a revalidação reduz a janela TOCTOU, mas não elimina a
possibilidade de corrida em sistemas de arquivos externos. O runtime não promete
atomicidade impossível; quando não consegue comprovar a condição, retorna `unknown`.

## 8. Sondagens externas

O padrão é **não executar nenhum executável externo**. `git` e `powershell` são
detectados apenas por `shutil.which`, sem execução.

Quando `probe_versions=True` é habilitado explicitamente:

- PowerShell usa `argv` fixo `-NoProfile -NonInteractive -Command ...`.
- Git usa `argv` fixo `--version`.
- `shell=False` e timeout são obrigatórios.
- Nenhum argumento do usuário entra no `argv`.
- Timeout, executável ausente e falha de retorno geram `DetectionError`, mas não
  removem a capacidade de existência já detectada.
- Uma falha de versão nunca interrompe o restante do runtime.

## 9. Ferramenta `describe_capabilities`

O adaptador `runtimes/desktop/integration.py` cria e registra:

```python
from tools import ToolRegistry
from runtimes.desktop import register_describe_capabilities

registry = ToolRegistry()
spec = register_describe_capabilities(registry)
```

Metadados:

| Campo | Valor |
|---|---|
| `name` | `describe_capabilities` |
| `category` | `diagnostico` |
| `risk` | `Risk.READ` |
| `platforms` | `("windows",)` |
| efeitos | nenhum comando, nenhuma escrita, nenhuma permissão |

Chamada sem argumentos retorna:

```json
{
  "permission_notice": "Capacidade detectada nao concede autorizacao. O Policy Engine decide cada chamada de ferramenta.",
  "report": { "...": "CapabilityReport serializável" }
}
```

Chamada com `capability_id` retorna apenas uma capacidade:

```python
ToolCall("describe_capabilities", {"capability_id": "workspace.writable"})
```

Se o id não existir ou o argumento for inválido, a função levanta erro e o
`AgentCore` devolve `ToolResult(ok=False, error=...)`.

O relatório é cacheado no `CapabilityReportProvider` para evitar redetecção a cada
consulta. O cache pode ser substituído injetando um `CapabilityReport` já pronto.

## 10. Integração com Agent Core e Policy Engine

Fluxo obrigatório:

```text
usuário/agente
  -> AgentCore.run_tool(ToolCall("describe_capabilities", ...))
  -> ToolRegistry.get("describe_capabilities")
  -> PolicyEngine.evaluate(spec, call)
  -> ALLOW / ASK / DENY
  -> se autorizado: executar describe_capabilities
  -> Windows Runtime / CapabilityReport
  -> ToolResult
```

Não existe função de bypass no adaptador. A ferramenta não é chamada diretamente
pelo modelo; ela é registrada no `ToolRegistry` e sempre passa pelo `AgentCore`, que
consulta o `PolicyEngine` antes de executar. `describe_capabilities` é `Risk.READ`,
portanto pode ser permitida em `OBSERVADOR`, mas continua sujeita a `ASK`/`DENY` no
modo personalizado e a caminhos bloqueados.

Uma capacidade `available` **não** libera outra ferramenta. Exemplo comprovado nos
testes: `powershell` estar disponível não autoriza `run_powershell`; e
`workspace.writable` estar disponível não autoriza `write_file`.

## 11. Testes

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
```

Os testes usam `ProbeContext` injetado e funções `lstat`/`realpath` simuladas,
portanto funcionam em Windows, Linux ou macOS. Há um teste de integração condicional
(`skipUnless(platform.system() == "Windows")`) que executa a descoberta real com
`probe_versions=False` em um diretório temporário.

Cobertura PC-002:

- symlink para diretório protegido;
- junction/reparse point;
- componente intermediário que é link;
- link seguido de `..` não consegue burlar a inspeção;
- symlink real criado em diretório temporário (quando o Windows permite);
- caminho relativo e caminho normalizado;
- caminho protegido com variação de maiúsculas;
- caminho semelhante a diretório protegido, mas não descendente;
- workspace alterado entre verificação e escrita (TOCTOU);
- falha ao criar e ao remover arquivo temporário;
- arquivo criado fora do workspace não é removido;
- subprocesso não executado por padrão;
- subprocesso executado apenas com `probe_versions=True`;
- timeout, executável ausente e falha de versão sem perder a existência;
- registro, metadados, retorno JSON, consulta por id e erro de id inválido;
- Policy Engine permitindo, negando e exigindo aprovação;
- ferramenta não executada quando a política nega;
- fluxo ponta a ponta;
- capacidade disponível não autoriza `EXECUTE` nem `WRITE`.

## 12. Limites e próximas etapas

Não implementado nesta missão:

- detecção de Node.js, Rust, Tauri/WebView2 e IDEs;
- inventário de processos, aplicações instaladas, browsers e hardware;
- captura de tela, mouse/teclado e acessibilidade;
- cache persistente de relatórios e mudanças incrementais;
- assinatura/verificação de executáveis.

Próximas etapas recomendadas:

1. Expor `describe_capabilities` no runtime de produção e em um registry inicial
   montado pelo aplicativo desktop.
2. Criar um comando de diagnóstico no app para exibir o relatório ao usuário.
3. Avaliar cache com invalidação e coleta incremental.
4. Evoluir os contratos compartilhados somente por proposta em
   `docs/contract-changes/`, se necessário.

Nenhuma alteração em `packages/contracts`, `packages/agent_core`, Policy Engine,
equipe Cell, `README.md` global ou `ROADMAP_CELL.md` foi necessária.
