# Windows Runtime — Revisão de segurança (PC-003)

## 1. Escopo

Este documento registra a revisão técnica da PC-002 e as correções aplicadas pela
PC-003 em duas frentes:

1. preservação do caminho original do workspace no fluxo real de inicialização;
2. verificação de caminhos protegidos no Policy Engine por componentes, com regras
   de caixa e separador coerentes com o sistema.

O objetivo é reduzir falsos negativos e falsos positivos sem alterar os contratos
compartilhados nem conceder qualquer autorização nova.

**Nenhuma proteção foi enfraquecida. O sistema não possui segurança absoluta; as
limitações reais estão listadas na seção 9.**

## 2. Problemas encontrados na revisão da PC-002

### 2.1 Caminho normalizado antes da inspeção

`runtimes/desktop/probe_context.py::_resolve_workspace()` executava:

```python
os.path.abspath(os.path.expandvars(os.path.expanduser(str(bruto))))
```

`abspath()` aplica `normpath()`. Um workspace como:

```text
C:\tmp\link\..
```

chegava ao Runtime como:

```text
C:\tmp
```

O componente `link` desaparecia antes do `PathSafetyChecker`. Se `link` fosse uma
junction, symlink ou reparse point, a inspeção componente a componente nunca o via.
O teste existente da PC-002 passava porque montava o `ProbeContext` manualmente e
não exercitava `default_context()`.

**Impacto:** a proteção dependia do chamador; o fluxo real perdia a informação
necessária antes da validação.

### 2.2 Policy Engine com `startswith`

`packages/security/__init__.py` fazia:

```python
path = str(call.args.get("path", ""))
if path.startswith(BLOCKED_PREFIXES):
    return PolicyDecision(Decision.DENY, ...)
```

Problemas comprovados:

| Caso | Comportamento antigo | Esperado |
|---|---|---|
| `c:\windows\system32\x` | permitido | negado |
| `C:/Windows/System32/x` | permitido | negado |
| `/system_backup/x` | negado | permitido |
| `/data/application/x` | negado | permitido |
| `{"path": 123}` | avaliado como `"123"` | negação conservadora |
| `{"target": "C:\\Windows\\System32\\x"}` | ignorado | negado |

A comparação textual não respeitava limites de componente, caixa do Windows,
separadores alternativos nem argumentos com outros nomes.

## 3. Correção 1 — preservação do caminho original

### 3.1 Modelo

`ProbeContext` agora carrega três valores independentes:

| Campo | Significado |
|---|---|
| `workspace_original` | valor exato recebido pelo Runtime (ou `MAUXSI_WORKSPACE`) |
| `workspace_expanded` | resultado de `~` e variáveis de ambiente |
| `workspace_candidate` | absoluto obtido com `join(cwd, ...)`, sem `normpath` |

`workspace` continua existindo por compatibilidade e recebe o candidato absoluto.
Propriedades explícitas separam os usos:

```python
ctx.workspace_input   # original (ou workspace, em contextos legados)
ctx.workspace_path    # candidato absoluto não normalizado
```

### 3.2 Fluxo

```text
workspace recebido
  -> workspace_original
  -> expandvars + expanduser
  -> workspace_expanded
  -> join(cwd, expandido) se relativo
  -> workspace_candidate (mantém "." e "..")
  -> PathSafetyChecker.check(workspace_original)
  -> operações reais em workspace_candidate
```

Garantias:

1. Nenhum `abspath`/`normpath` é aplicado antes da inspeção.
2. Caminho relativo usa o `cwd` registrado no contexto.
3. O `PathSafetyChecker` recebe o caminho original e refaz a expansão.
4. `exists`, `is_dir`, `is_symlink`, leitura e escrita usam o candidato.
5. Variável não resolvida retorna `unknown` antes de qualquer escrita.
6. A revalidação antes da escrita usa o mesmo caminho original.
7. O relatório expõe os três valores em `system.environment` e em
   `workspace.writable.evidence`.

### 3.3 Prova do caso `link\..`

Teste real com junction criada por `mklink /J`:

```text
C:\tmp\raiz\link\..        (link é junction real para C:\tmp\raiz\alvo)
```

O caminho normalizado seria `C:\tmp\raiz`, um diretório seguro. O teste comprova:

- `workspace_candidate` ainda contém `..`;
- `lstat` é chamado em `C:\tmp\raiz\link`;
- o resultado é `unknown` com `link_component` igual ao link;
- nenhum arquivo `.mauxsi-probe-*` é criado em `raiz` ou `alvo`.

Se o caminho tivesse sido normalizado cedo, o link não apareceria na inspeção e a
sondagem poderia ser autorizada indevidamente.

## 4. Correção 2 — Policy Engine component-aware

### 4.1 Algoritmo

Para cada valor textual nos argumentos da chamada:

1. Ignorar string vazia ou composta apenas de espaços.
2. Remover prefixo estendido `\\?\` / `\\?\UNC\`.
3. Classificar a sintaxe:
   - Windows: letra de unidade (`C:`), `\\` inicial ou presença de `\`;
   - POSIX: caso contrário.
4. Expandir variáveis de ambiente.
5. Normalizar com `ntpath` ou `posixpath` conforme a sintaxe.
6. Aplicar `normcase` (no Windows, caixa é ignorada; no POSIX, não).
7. Colapsar `//` inicial repetido no POSIX.
8. Ancorar caminho relativo POSIX na raiz para comparação conservadora.
9. Comparar com cada raiz de `BLOCKED_PREFIXES` usando `commonpath`, exigindo
   igualdade exata com a raiz.
10. Negar caminho ambíguo: variável não resolvida com sintaxe de caminho ou
    caminho relativo à unidade Windows (`C:foo`).

`BLOCKED_PREFIXES` foi preservado exatamente:

```python
("/data/app", "/data/data", "/system", "C:\\Windows\\System32")
```

### 4.2 Argumentos

- O argumento `path`, quando presente, precisa ser `str`, `os.PathLike` ou `None`.
- Tipo inválido gera negação conservadora.
- `path` ausente, `None` ou vazio **não** bloqueia.
- Todos os valores textuais dos argumentos são inspecionados, inclusive listas e
  dicionários aninhados, para evitar nomes alternativos (`target`, `destino`, etc.).
- A inspeção ocorre antes da matriz de autonomia e antes da categoria personalizada.
- Portanto a proteção vale em `Autonomy.TOTAL`.

### 4.3 Comportamento por sistema

| Caminho | Windows | POSIX |
|---|---|---|
| `C:\Windows\System32\...` | negado | negado (sintaxe Windows) |
| `c:\windows\system32\...` | negado | negado |
| `C:/Windows/System32/...` | negado | negado |
| `C:\WindowsApps\...` | permitido | permitido |
| `/system/build.prop` | negado (sintaxe POSIX) | negado |
| `/SYSTEM/build.prop` | permitido | permitido (POSIX é case-sensitive) |
| `/system_backup/...` | permitido | permitido |
| `/data/application/...` | permitido | permitido |

A classificação é feita pela sintaxe do valor, não pelo host, para que o mesmo
código funcione em Windows, Linux, macOS e Android.

## 5. Diferenças entre Windows e Linux/Android

| Aspecto | Windows | Linux/Android |
|---|---|---|
| Caixa | equivalente (`normcase`) | sensível |
| Separador | `/` e `\` | `/` |
| Unidade | letra de unidade / UNC | raiz única `/` |
| Relativo à unidade | `C:foo` é ambíguo e negado | não existe |
| Prefixo estendido | `\\?\` é removido antes da comparação | não se aplica |
| Barras iniciais repetidas | tratado como UNC/estrutura própria | colapsado para raiz única |

## 6. Compatibilidade

- `packages/contracts` não foi alterado.
- `packages/agent_core` não foi alterado.
- `ToolRegistry` e `PolicyEngine` mantêm as mesmas assinaturas.
- `CapabilityReport`, `describe_capabilities` e `Risk.READ` permanecem iguais.
- `BLOCKED_PREFIXES` permanece com os mesmos valores e ordem.
- O comportamento de `read_file` e das ferramentas existentes não foi alterado.
- A verificação adicional de argumentos alternativos é mais restritiva, nunca mais
  permissiva.
- Nenhum caminho de execução ignora o `AgentCore`/`PolicyEngine`.

## 7. Integração revalidada

Fluxo comprovado:

```text
AgentCore
  -> ToolRegistry
  -> PolicyEngine
  -> describe_capabilities
  -> WindowsRuntimeDiscovery
  -> CapabilityReport
  -> ToolResult
```

Evidências:

- ALLOW executa o runtime exatamente 1 vez;
- DENY e caminho protegido não executam o runtime (0 chamadas);
- ASK aprovado executa; ASK negado não executa;
- `approver` é chamado uma vez em ASK;
- argumento inválido e argumento alternativo protegido não executam;
- capacidade `available` não autoriza `WRITE` nem `EXECUTE`;
- `describe_capabilities` continua `Risk.READ`, categoria `diagnostico`,
  plataformas `("windows",)`;
- a descoberta continua com `probe_versions=False` por padrão.

## 8. Testes executados

Comandos:

```bash
python tests/test_core.py -v
python -m unittest discover -s tests/pc -v
python -m compileall -q packages runtimes tests
python -m runtimes.desktop.cli --format json --no-version-probes
```

Resultado desta execução no Windows 11 (Python 3.14.7):

| Conjunto | Executados | Aprovados | Reprovados | Ignorados |
|---|---:|---:|---:|---:|
| `tests/test_core.py` | 8 | 8 | 0 | 0 |
| `tests/pc` | 100 | 100 | 0 | 0 |
| **Total** | **108** | **108** | **0** | **0** |

Testes novos relevantes:

- `tests/pc/test_path_preservation.py` — fluxo real, junction real, `link\..`,
  caminho relativo, variável de ambiente, separadores, caixa, inexistentes e TOCTOU;
- `tests/pc/test_policy_paths.py` — caminhos protegidos Windows/POSIX, falsos
  positivos, `.`/`..`, `\\?\`, `//`, tipos inválidos, argumentos alternativos e
  autonomia;
- `tests/pc/test_integration.py` — contagem real de chamadas em ALLOW/DENY/ASK e
  cenários de caminho inválido/protegido.

Validação real adicional:

- workspace com `..` no fluxo real: `available`, `cleanup_ok=True`,
  `created_verified=True`, `toctou_revalidated=True`;
- descoberta real: 13 `available`, 0 `unavailable`, 0 `requires_permission`,
  0 `unknown`;
- nenhum arquivo `.mauxsi-probe-*` permaneceu;
- junction real seguida de `..` resultou em `unknown` sem escrita.

O teste antigo de caminho relativo da PC-002 montava o contexto manualmente. Ele foi
substituído por um teste que usa `os.chdir()` + `discover_capabilities()`, exercitando
`default_context()` e o `cwd` real. A nova versão é mais rigorosa: se a resolução
relativa regredir, o teste falha.

## 9. Limitações reais

1. **TOCTOU**: a revalidação reduz a janela, mas não é atômica. Um atacante com
   controle concorrente do sistema de arquivos pode alterar o caminho entre a
   validação e a criação. O runtime retorna `unknown` quando não consegue provar a
   identidade, mas não promete atomicidade impossível.
2. **Policy Engine textual**: a camada de política não consulta o sistema de
   arquivos. Formas como nomes 8.3 (`WINDOW~1`), pontos/espaços finais por
   componente, junctions reais e hard links não são resolvidas nessa comparação.
   A proteção da escrita física continua no `PathSafetyChecker`, que usa
   `lstat`/`realpath`.
3. **Junction real**: criada nos testes com `mklink /J`. Em ambientes onde o
   recurso não estiver disponível, o teste é ignorado explicitamente.
4. **Symlink**: criação pode exigir privilégio; quando indisponível, o teste é
   ignorado e a proteção continua coberta por simulação.
5. **Cache do relatório**: em memória; não é monitoramento contínuo.
6. **Escopo**: a PC-003 não implementa ferramentas de terminal, leitura/escrita de
   arquivos ou controle do computador.

## 10. Decisões de compatibilidade

- A correção do caminho original foi feita no contexto e no detector, sem alterar
  contratos compartilhados.
- A correção do Policy Engine foi interna, preservando assinaturas públicas.
- `BLOCKED_PREFIXES` foi mantido; nenhuma raiz foi adicionada ou removida.
- A classificação Windows/POSIX é feita pela sintaxe do caminho para manter o mesmo
  comportamento em todos os hosts.
- Caminhos ambíguos são negados; caminhos vazios, ausentes e sem sintaxe de caminho
  não são bloqueados.
- Nenhum merge na `main` foi realizado.
