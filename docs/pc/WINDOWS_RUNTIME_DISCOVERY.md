# Windows Runtime — Descoberta de capacidades (PC-001 + PC-002 + PC-003)

## 1. Objetivo

O Windows Runtime informa ao mauxSI-agente **o que o computador realmente oferece**
antes de qualquer ferramenta ser oferecida ou executada. Ele identifica ambiente,
ferramentas, diretórios e acesso ao workspace autorizado, produzindo um relatório
estruturado, serializável e legível.

**Importante:** descobrir que um recurso existe não significa que o Agent Core está
autorizado a usá-lo. A autorização continua sendo do Policy Engine.

A PC-002 adicionou hardening de caminhos e a ferramenta `describe_capabilities`.
A PC-003 corrigiu a preservação do caminho original no fluxo real de inicialização
e tornou a proteção de caminhos do Policy Engine component-aware.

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
9. Testes: `tests/pc/test_discovery.py`, `test_hardening.py`, `test_integration.py`,
   `test_path_preservation.py` e `test_policy_paths.py`.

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
relatorio = runtime.discover_passive()
```

`discover_passive()` é o contrato usado pela ferramenta READ e pela CLI. O método
`discover()` é uma API interna de diagnóstico que pode executar sondagens ativas
quando configurado explicitamente; ele não é usado pela CLI nem pelo adaptador READ.

Se `workspace` não for informado, o runtime usa a variável de ambiente
`MAUXSI_WORKSPACE`.

### CLI

```bash
python -m runtimes.desktop.cli
python -m runtimes.desktop.cli --format json --workspace C:\proj\workspace
python -m runtimes.desktop.cli --no-version-probes
```

A CLI é **estritamente passiva**: usa `discover_passive()`, não executa
subprocessos, não faz sondagens de versão, não cria arquivos e não aplica o Policy
Engine. `--no-version-probes` continua aceito por compatibilidade e é inócuo. A
opção `--probe-versions` foi removida; sondagens ativas continuam disponíveis
somente como API interna explícita, fora da CLI.

## 6. Capacidades implementadas

| id | Descrição |
|---|---|
| `os.windows` | Confirma Windows e registra release/versão/arquitetura |
| `os.version` | Versão informada pelo sistema |
| `os.architecture` | Arquitetura da máquina |
| `environment` | Plataforma, implementação Python e diretório atual |
| `python` | Interpretador em uso, versão e executável |
| `powershell` | Executável no PATH; versão só na API interna com `probe_versions=True` |
| `git` | Executável no PATH; versão só na API interna com `probe_versions=True` |
| `cmd` | Interpretador de comandos do Windows |
| `directories.user_home` | Diretório home do usuário |
| `workspace.configured` | Existência de workspace configurado |
| `workspace.exists` | Existência e tipo do workspace |
| `workspace.readable` | Possibilidade de leitura no workspace |
| `workspace.writable` | Permissão de escrita avaliada sem criar arquivo; teste real de escrita é operação WRITE separada |

## 7. Hardening de caminhos (PC-002 + PC-003 + PC-004.3)

A partir da PC-004.3, `workspace.writable` é **descoberta passiva**: usa o mesmo
`PathSafetyChecker` para validar o caminho, mas consulta a permissão
(`os.access(..., W_OK)` no contexto padrão) e **não cria, escreve ou remove
arquivos**. As etapas 8–10 abaixo descrevem o comportamento histórico da PC-003 e
hoje pertencem apenas ao teste diagnóstico separado `workspace_write_probe`
(`Risk.WRITE`, em `runtimes.desktop.active_probes`), que não é registrado pela
descoberta READ. A evidência passiva registra `write_test: "not_performed"`.

`workspace.writable` não usa comparação textual de prefixos. O `PathSafetyChecker`
faz:

1. Expansão de `~` e variáveis de ambiente.
2. Detecção de variáveis não resolvidas (retorna `unknown`).
3. Resolução de caminhos relativos contra o `cwd` do contexto, sem colapsar `..`.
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

Limitação honesta: a descoberta passiva avalia permissão e não comprova escrita. O
teste WRITE separado usa identidade por handle, mas não é sandbox nem promete
atomicidade de conteúdo; quando não consegue comprovar a condição, falha fechado.

### 7.1 Preservação do caminho original (PC-003)

A PC-002 ainda normalizava o workspace cedo demais: `_resolve_workspace()` chamava
`os.path.abspath()`, que colapsa `link\..` para o diretório pai. Com isso, o
`PathSafetyChecker` recebia um caminho já limpo e nunca inspecionava o componente
`link`. O teste antigo de `link\..` só funcionava porque injetava o contexto
manualmente.

A partir da PC-003, `ProbeContext` carrega três valores distintos:

| Campo | Conteúdo |
|---|---|
| `workspace_original` | valor exato recebido pelo Runtime (ou `MAUXSI_WORKSPACE`) |
| `workspace_expanded` | resultado de `~` e variáveis de ambiente |
| `workspace_candidate` | caminho absoluto obtido com `join(cwd, ...)`, **sem** `normpath` |

Regras aplicadas:

1. Nenhum `abspath`, `normpath` ou equivalente é aplicado antes da inspeção.
2. Caminhos relativos são resolvidos contra o `cwd` registrado no contexto.
3. O `PathSafetyChecker` recebe `workspace_original` (via `workspace_input`).
4. As operações reais de `exists`, `is_dir`, `is_symlink`, leitura e permissão usam
   `workspace_candidate` (via `workspace_path`), que ainda contém `..`.
5. Variável de ambiente não resolvida retorna `unknown` antes de qualquer escrita.
6. O relatório expõe os três valores em `system.environment` e em
   `workspace.writable.evidence`.
7. A PC-004.3 não realiza escrita na descoberta passiva; não há arquivo criado para
   revalidar. O teste de escrita, quando solicitado separadamente, usa identidade
   por handle (`create_verified_temp_file`).

Assim, `C:\tmp\link\..` mantém o componente `link` na inspeção. Se `link` for
junction, symlink ou reparse point, o resultado é `unknown` e nenhum arquivo é
criado, mesmo que o caminho normalizado final seja um diretório seguro.

## 8. Sondagens externas

O padrão é **não executar nenhum executável externo**. `git` e `powershell` são
detectados apenas por `shutil.which`, sem execução. A CLI não possui caminho para
sondagens ativas.

Quando `probe_versions=True` é habilitado explicitamente em **API interna**
(`discover()` ou `discover_capabilities(..., probe_versions=True)`), fora da CLI e
do adaptador READ:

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
  -> ToolRegistry.resolve (fronteira confiável do AgentCore)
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

Os testes simulados usam `ProbeContext` injetado e funções `lstat`/`realpath`
simuladas, portanto funcionam em Windows, Linux ou macOS. Os testes da PC-003 usam
o fluxo real (`default_context()` → `discover_capabilities()` →
`WindowsRuntimeDiscovery`) com diretórios temporários, junctions reais no Windows e
skip condicional quando o recurso não está disponível.

Cobertura PC-002:

- symlink para diretório protegido;
- junction/reparse point;
- componente intermediário que é link;
- link seguido de `..` não consegue burlar a inspeção;
- symlink real criado em diretório temporário (quando o Windows permite);
- caminho relativo e caminho normalizado;
- caminho protegido com variação de maiúsculas;
- caminho semelhante a diretório protegido, mas não descendente;
- descoberta passiva sem escrita e sem subprocessos;
- falha de limpeza não existe na descoberta passiva;
- subprocesso não executado por padrão;
- subprocesso executado apenas na API interna com `probe_versions=True`;
- timeout, executável ausente e falha de versão sem perder a existência;
- registro, metadados, retorno JSON, consulta por id e erro de id inválido;
- Policy Engine permitindo, negando e exigindo aprovação;
- ferramenta não executada quando a política nega;
- fluxo ponta a ponta;
- capacidade disponível não autoriza `EXECUTE` nem `WRITE`.

Cobertura PC-003 (`tests/pc/test_path_preservation.py`):

- `default_context()` preserva original, expandido e candidato sem normalizar;
- caminho relativo resolvido pelo `cwd` sem colapsar `..`;
- link seguido de `..` usando junction real, com prova de que o componente do link
  foi inspecionado antes de qualquer normalização;
- junction em componente intermediário;
- junction apontando para diretório protegido;
- variável de ambiente resolvida e não resolvida no fluxo real;
- separadores alternativos no Windows;
- caminho protegido com variação de maiúsculas no fluxo real;
- componentes inexistentes;
- workspace alterado entre verificação e escrita (TOCTOU) no fluxo real;
- nenhum arquivo `.mauxsi-probe-*` permanece após os testes.

Cobertura PC-003 do Policy Engine (`tests/pc/test_policy_paths.py`):

- caminhos protegidos Windows sem depender de maiúsculas ou separador;
- caminhos semelhantes que não são descendentes (`WindowsApps`, `system_backup`,
  `data/application`);
- proteção POSIX e sensibilidade a maiúsculas;
- componentes `.` e `..`;
- caminho relativo POSIX conservador e caminho relativo à unidade Windows ambíguo;
- prefixo estendido `\\?\` e barras POSIX repetidas;
- caminho vazio, argumento ausente, `None` e tipo inválido;
- argumentos alternativos (`target`, `destino`, `opcoes`, listas);
- autonomia `TOTAL`, `PERSONALIZADO` e risco `READ`/`WRITE`/`EXECUTE`/`DESTRUCTIVE`.

## 12. Limites e próximas etapas

A PC-003 não adicionou novas capacidades: ela corrige a validação de caminhos e a
integração existente.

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

Nenhuma alteração em `packages/contracts`, `packages/agent_core`, equipe Cell,
`README.md` global ou `ROADMAP_CELL.md` foi necessária. O Policy Engine compartilhado
foi corrigido internamente, preservando API e comportamento de autorização; os
detalhes estão em `docs/pc/WINDOWS_RUNTIME_SECURITY_REVIEW.md`.

## 13. PC-004.3.1 — fechamento de pendências

- A ferramenta `describe_capabilities` só aceita relatório pré-existente ou runtime
  com `discover_passive()`; não há fallback para `discover()`.
- A CLI é estritamente passiva: usa `discover_passive()`, não aceita
  `--probe-versions` e não executa subprocessos. `--no-version-probes` é compatível
  e inócuo.
- `ToolRegistry.get()` foi removido; `get_spec()`, `list()` e `manifest()` expõem
  somente metadados. `resolve()` continua reservado à fronteira do `AgentCore`.
- `PersistentAuditSink` valida toda a cadeia histórica na inicialização, inclusive
  arquivos rotacionados, antes de aceitar nova gravação. Retenção legítima produz
  `anchored=False`, mas não cria buracos internos.

Detalhes, testes e limitações estão na seção 13 de
`docs/pc/WINDOWS_RUNTIME_SECURITY_REVIEW.md`.
