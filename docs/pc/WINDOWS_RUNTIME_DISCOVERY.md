# Windows Runtime — Descoberta de capacidades (PC-001)

## 1. Objetivo

O Windows Runtime informa ao mauxSI-agente **o que o computador realmente oferece**
antes de qualquer ferramenta ser oferecida ou executada. Esta primeira entrega é
somente de descoberta: ela identifica ambiente, ferramentas, diretórios e acesso ao
workspace autorizado, produzindo um relatório estruturado, serializável e legível.

**Importante:** descobrir que um recurso existe não significa que o Agent Core está
autorizado a usá-lo. A autorização continua sendo do Policy Engine.

## 2. Arquitetura do módulo

```text
runtimes/desktop/
├── __init__.py            API pública
├── capability_model.py    Capability, CapabilityReport, SystemInfo, DetectionError
├── probe_context.py       ProbeContext e implementação real das sondagens
├── probes.py              detectores independentes e registro PROBES
├── discovery.py           WindowsRuntimeDiscovery e discover_capabilities()
└── cli.py                 CLI opcional
```

Fluxo:

```text
WindowsRuntimeDiscovery.discover()
  -> ProbeContext (real ou injetado nos testes)
  -> PROBES (um detector por capacidade)
  -> Capability (status + motivo + evidência + metadados)
  -> CapabilityReport (sistema + capacidades + erros)
  -> to_dict() / to_json() / to_text()
```

Responsabilidades separadas:

1. Identificação do ambiente: `probe_context.default_context()`.
2. Descoberta: funções `detect_*` em `probes.py`.
3. Classificação: `CapabilityStatus` e `_safe_probe()` em `discovery.py`.
4. Geração do relatório: `capability_model.py`.
5. Interface Python: `runtimes.desktop`.
6. Interface CLI: `python -m runtimes.desktop.cli`.
7. Testes: `tests/pc/test_discovery.py`.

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
python -m runtimes.desktop.cli --no-version-probes
```

`--no-version-probes` desativa a consulta controlada de versões de PowerShell e Git.

## 6. Capacidades implementadas

| id | Descrição |
|---|---|
| `os.windows` | Confirma Windows e registra release/versão/arquitetura |
| `os.version` | Versão informada pelo sistema |
| `os.architecture` | Arquitetura da máquina |
| `environment` | Plataforma, implementação Python e diretório atual |
| `python` | Interpretador em uso, versão e executável |
| `powershell` | Executável no PATH e versão quando disponível |
| `git` | Executável no PATH e versão quando disponível |
| `cmd` | Interpretador de comandos do Windows |
| `directories.user_home` | Diretório home do usuário |
| `workspace.configured` | Existência de workspace configurado |
| `workspace.exists` | Existência e tipo do workspace |
| `workspace.readable` | Possibilidade de leitura no workspace |
| `workspace.writable` | Escrita segura com arquivo temporário próprio |

## 7. Segurança

Proteções implementadas:

- Nenhum comando do usuário é executado.
- Nenhum script encontrado em arquivo é executado.
- `shell=False` sempre; versões de Git/PowerShell usam `argv` fixo e `timeout`.
- Nenhuma conexão remota é aberta.
- Nenhum registro do Windows, configuração do sistema ou repositório é alterado.
- Não há varredura de disco nem leitura de documentos privados.
- Home do usuário é apenas identificada; seu conteúdo não é listado.
- Escrita é testada **somente** no workspace autorizado, com `NamedTemporaryFile`
  prefixado por `.mauxsi-probe-`, e apenas esse arquivo é removido.
- Diretórios protegidos (`C:\Windows...`, `/system`, etc.) e symlinks não recebem
  teste de escrita; o resultado é `unknown` com justificativa.
- Falhas em uma sondagem são convertidas em `Capability` com status adequado e em
  `DetectionError`; elas não interrompem o restante da descoberta.

Limites atuais:

- A versão de PowerShell e Git depende de executáveis encontrados no PATH. Isso
  executa um comando fixo (`--version` ou consulta `$PSVersionTable`) com timeout;
  use `--no-version-probes` para desativar.
- `os.access()` no Windows é uma verificação aproximada; a prova de escrita é o
  arquivo temporário real.
- O runtime não verifica assinatura, integridade ou procedência dos executáveis.
- A descoberta não concede permissão: ela apenas informa o estado do recurso.

## 8. Testes

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
```

Os testes usam `ProbeContext` injetado, portanto funcionam em Windows, Linux ou
macOS sem exigir ferramentas reais. Há um teste de integração condicional
(`skipUnless(platform.system() == "Windows")`) que executa a descoberta real com
`probe_versions=False` em um diretório temporário.

Cobertura: Windows/não Windows, Python, PowerShell, Git, ferramentas ausentes,
diretórios inexistentes, falta de permissão, workspace acessível/sem escrita,
erros inesperados, serialização JSON, estrutura do relatório, os quatro estados,
falha de limpeza, diretório protegido, symlink, variável de ambiente e CLI.

## 9. Limites e próximas etapas

Não implementado nesta missão:

- detecção de Node.js, Rust, Tauri/WebView2 e IDEs;
- inventário de processos, aplicações instaladas, browsers e hardware;
- captura de tela, mouse/teclado e acessibilidade;
- integração direta com Agent Core/Tool Registry;
- cache de relatórios e mudanças incrementais;
- assinatura/verificação de executáveis.

Próxima etapa recomendada: registrar este relatório como uma capacidade consultável
pelo Agent Core e criar uma ferramenta `describe_capabilities`, sempre passando pelo
Policy Engine, para que o modelo possa perguntar ao runtime o que existe antes de
solicitar operações de arquivos ou terminal.

Nenhuma alteração em `packages/contracts`, `packages/agent_core`, Policy Engine,
equipe Cell, `README.md` global ou `ROADMAP_CELL.md` foi necessária.
