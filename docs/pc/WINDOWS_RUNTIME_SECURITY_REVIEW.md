# Windows Runtime — Revisão de segurança (PC-003 / PC-003.1 / PC-003.2 / PC-003.3 / PC-004.1 / PC-004.1.1 / PC-004.3)

## 1. Escopo

Este documento registra a revisão técnica da PC-002 e as correções aplicadas pela
PC-003, pela PC-003.1, pela PC-003.2, pela PC-003.3, pela PC-004.1, pela
PC-004.1.1 e pela PC-004.3. As seções 1–10 preservam o histórico das correções
anteriores. A seção 11 registra o hardening da fronteira de execução da PC-004.1 e
a integridade do registro de ferramentas da PC-004.1.1. A seção 12 registra a
correção dos achados P0 da auditoria PC-004.2 (F01, F02, F03, F04, F05 e F09)
antes do composition root de produção. As frentes originais eram:

1. preservação do caminho original do workspace no fluxo real de inicialização
   (PC-003);
2. verificação de caminhos protegidos no Policy Engine por componentes, com regras
   de caixa e separador coerentes com o sistema (PC-003) e proteção independente
   de `C:\Windows` mais tratamento conservador de caminhos relativos Windows
   (PC-003.1);
3. inspeção recursiva de objetos `os.PathLike` em argumentos aninhados
   (PC-003.2);
4. conversão única de cada `PathLike` por avaliação de política (PC-003.3).

A PC-003.1 não refez a PC-003, a PC-003.2 não refez as anteriores e a PC-003.3 não
refez as anteriores: cada uma corrigiu apenas as lacunas apontadas pela revisão
independente, com testes e documentação diretamente relacionados.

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

## 4. Correção 2 — Policy Engine component-aware (PC-003 / PC-003.1 / PC-003.2)

### 4.1 Lacunas encontradas na revisão independente

A revisão independente da PC-003 confirmou dois problemas remanescentes:

1. **`C:\Windows` não era raiz protegida.** Apenas
   `C:\Windows\System32` estava em `BLOCKED_PREFIXES`. Assim, `C:\Windows` e
   filhos diretos como `C:\Windows\arquivo.txt` não eram negados.
2. **Caminho relativo Windows não era conservador.** A implementação anterior
   retornava `None` (permitido) para qualquer relativo Windows sem unidade, mesmo
   quando o caminho era `Windows\System32\...` ou dependia do diretório atual.

A PC-003.1 corrige somente esses dois pontos e os testes/documentação
diretamente relacionados.

### 4.2 Raízes protegidas

`BLOCKED_PREFIXES` agora contém `C:\Windows` como raiz independente, além de
`C:\Windows\System32`:

```python
BLOCKED_PREFIXES = (
    "/data/app",
    "/data/data",
    "/system",
    "C:\\Windows",
    "C:\\Windows\\System32",
)
```

A comparação é sempre por **componentes** (`commonpath`), nunca por prefixo
textual. `C:\WindowsApps`, `C:\WindowsBackup` e `C:\Windows.old` não pertencem a
`C:\Windows` e continuam permitidos.

### 4.3 Algoritmo

Para cada valor textual nos argumentos da chamada:

1. Ignorar string vazia ou composta apenas de espaços.
2. Rejeitar `//...` como ambíguo (UNC no Windows, barras repetidas no POSIX).
3. Remover prefixo estendido `\\?\` / `\\?\UNC\`, reavaliando o conteúdo.
4. Classificar a sintaxe:
   - Windows: letra de unidade (`C:`), `\\` inicial ou presença de `\`;
   - POSIX: caso contrário.
5. Expandir variáveis de ambiente.
6. Normalizar com `ntpath` ou `posixpath` conforme a sintaxe.
7. Aplicar `normcase` (no Windows, caixa é ignorada; no POSIX, não).
8. Aplicar a política de caminhos relativos Windows da seção 4.4.
9. Comparar com cada raiz de `BLOCKED_PREFIXES` usando `commonpath`, exigindo
   igualdade exata com a raiz.
10. Negar caminho ambíguo: variável não resolvida com sintaxe de caminho,
    caminho relativo à unidade Windows (`C:foo`), UNC ou prefixo especial não
    redutível.

### 4.4 Política de caminhos relativos Windows

Um caminho relativo não é tratado como seguro apenas por não possuir unidade.
A decisão diferencia as situações a seguir:

| Forma | Exemplo | Decisão | Justificativa |
|---|---|---|---|
| UNC | `\\server\share\...` | DENY | servidor/share externo; pode mapear para share administrativo do volume local |
| Relativo à unidade | `C:Windows\System32\...` | DENY | depende do diretório atual da unidade `C:` |
| Relativo à raiz da unidade | `\Windows\System32\...` | DENY | depende da unidade atual; primeiro componente é `Windows` |
| Relativo à raiz, fora de Windows | `\Users\...`, `\Temp\...` | ALLOW | primeiro componente não é `Windows`; comprovadamente fora de `C:\Windows` em qualquer unidade |
| Relativo comum | `Windows\System32\...`, `.\Windows\...`, `..\Windows\...` | DENY | diretório atual pode estar dentro de `C:\Windows` |
| Relativo comum sem `Windows` | `pasta\arquivo.txt` | DENY | diretório atual pode estar dentro de `C:\Windows`; não é possível provar |

Para relativos à raiz da unidade, `.` e `..` são resolvidos antes da checagem do
primeiro componente: `\Users\..\Windows\System32` normaliza para
`\Windows\System32` e é negado. Formas que normalizam para fora de `Windows`,
como `\Users\..\Temp`, continuam permitidas.

A mesma regra vale para relativos com separador `/`: `Windows/System32`,
`./Windows/...` e `../Windows/...` são negados. Um nome simples como
`arquivo.txt` (sem separador e sem sintaxe de caminho) permanece permitido e não
é afetado.

Prefixos especiais (`\\?\`, `\\.\`, `\\?\UNC\`, `\\?\Volume{...}`,
`\\?\GLOBALROOT\...`) são desembrulhados quando possível e reavaliados; quando a
interpretação continua dependendo de contexto externo, o resultado é DENY.

### 4.5 Argumentos

- O argumento `path`, quando presente, precisa ser `str`, `os.PathLike` ou `None`.
- Tipo inválido gera negação conservadora.
- `path` ausente, `None` ou vazio **não** bloqueia.
- Todos os valores textuais dos argumentos são inspecionados, inclusive listas e
  dicionários aninhados, para evitar nomes alternativos (`target`, `destino`, etc.).
- A inspeção ocorre antes da matriz de autonomia e antes da categoria personalizada.
- Portanto a proteção vale em `Autonomy.TOTAL`.

### 4.6 Comportamento por sistema

| Caminho | Windows | POSIX |
|---|---|---|
| `C:\Windows` | negado | negado (sintaxe Windows) |
| `C:\Windows\arquivo.txt` | negado | negado |
| `C:\Windows\System32\...` | negado | negado |
| `c:\windows\system32\...` | negado | negado |
| `C:/Windows/System32/...` | negado | negado |
| `C:\WindowsApps\...` | permitido | permitido |
| `C:\WindowsBackup\...` | permitido | permitido |
| `C:\Windows.old\...` | permitido | permitido |
| `\Windows\System32\...` | negado | negado |
| `Windows\System32\...` | negado | negado |
| `\Users\...`, `\Temp\...` | permitido | permitido |
| `\\server\share\...` | negado | negado |
| `/system/build.prop` | negado (sintaxe POSIX) | negado |
| `/SYSTEM/build.prop` | permitido | permitido (POSIX é case-sensitive) |
| `/system_backup/...` | permitido | permitido |
| `/data/application/...` | permitido | permitido |

A classificação é feita pela sintaxe do valor, não pelo host, para que o mesmo
código funcione em Windows, Linux, macOS e Android.

### 4.7 Inspeção recursiva de `os.PathLike` (PC-003.2)

**Lacuna encontrada.** `_iterar_strings()` percorria strings, dicts, listas,
tuplas, sets e frozensets, mas não inspecionava objetos `os.PathLike` aninhados.
O argumento principal `path` tinha tratamento especial, porém um `PathLike` em
outro campo, como `target`, podia escapar da inspeção:

```python
{"target": pathlib.PureWindowsPath(r"C:\Windows\System32\arquivo.txt")}
```

**Correção aplicada.**

- `_iterar_strings()` reconhece `os.PathLike` em qualquer profundidade suportada
  (valores de dict, chaves de dict, listas, tuplas, sets e frozensets).
- A conversão usa exclusivamente `os.fspath()`; resultado `bytes` é decodificado
  com `os.fsdecode()`. Não há uso de `str()` genérico para objetos arbitrários.
- O texto convertido passa pela mesma verificação `_motivo_protegido()` usada
  para strings.
- O argumento principal `path` continua com tratamento dedicado.
- Falha em `__fspath__` ou resultado não textual gera `DENY` com motivo
  `argumento de caminho inválido`, sem bypass silencioso.
- Estruturas cíclicas são interrompidas por um conjunto de `id()` dos contêineres
  já visitados, evitando recursão infinita.
- Objetos de outros tipos são ignorados, sem conversão genérica para string.

**Testes adicionados.** `tests/pc/test_policy_paths.py` cobre `PathLike`
protegido Windows/POSIX, `PathLike` aninhado em dict/lista/tupla/set/frozenset,
`PathLike` como chave de dicionário, caminhos seguros (`WindowsApps`,
`WindowsBackup`, `Windows.old`, POSIX fora das raízes), resultado `bytes`,
conversão inválida e estruturas cíclicas. `tests/pc/test_integration.py` comprova
que um `PathLike` protegido em argumento alternativo impede a execução real no
`AgentCore`, com contador de chamadas do runtime igual a zero.

### 4.8 Conversão única de `PathLike` por avaliação (PC-003.3)

**Causa da conversão duplicada.** O argumento principal `path` era convertido em
`_validar_argumentos()` e, em seguida, a varredura recursiva de `_iterar_strings()`
convertia o mesmo objeto novamente por meio de `os.fspath()`.

**Risco.** Um `PathLike` personalizado pode devolver caminhos diferentes em
chamadas sucessivas. Se a primeira conversão fosse segura e a segunda protegida
(ou o contrário), a política avaliaria resultados inconsistentes e poderia
permitir uma execução que deveria ser negada.

**Solução.** `_CacheConversaoPathLike` é criado no início de cada
`_validar_argumentos()` e compartilhado entre o tratamento de `path` e a inspeção
recursiva. Cada instância é convertida no máximo uma vez por avaliação:

- a chave é o `id()` do objeto;
- `_referencias` mantém referências fortes até o fim da avaliação, evitando
  reutilização de `id()`;
- o resultado bem-sucedido é reutilizado;
- a falha também é memorizada e sempre gera `DENY` com o mesmo motivo, sem uma
  segunda tentativa;
- o cache é local à avaliação. Uma nova chamada de `PolicyEngine.evaluate()`
  cria um novo cache e converte novamente a mesma instância;
- o cache não é global e não sobrevive entre avaliações.

**Testes adicionados.** `tests/pc/test_policy_paths.py` cobre contagem exata de
`__fspath__()` para `path`, instância compartilhada em `path`/`target`/chave/valor
e containers aninhados, `PathLike` não determinístico (seguro e protegido),
conversão que falha, reutilização em duas avaliações, `PathLike` que também é
container, autonomia `TOTAL` e regressão dos casos anteriores.
`tests/pc/test_integration.py` comprova que o `AgentCore` executa a ferramenta uma
vez com uma única conversão e que falha de conversão impede a execução
(`runtime.calls == 0`).

## 5. Diferenças entre Windows e Linux/Android

| Aspecto | Windows | Linux/Android |
|---|---|---|
| Caixa | equivalente (`normcase`) | sensível |
| Separador | `/` e `\` | `/` |
| Unidade | letra de unidade / UNC | raiz única `/` |
| Relativo à unidade | `C:foo` é ambíguo e negado | não existe |
| Relativo comum | negado (pode depender de `C:\Windows`) | ancorado na raiz para comparação |
| Relativo à raiz da unidade | negado se o 1º componente for `Windows` | não se aplica |
| Prefixo estendido | `\\?\` é desembrulhado antes da comparação | não se aplica |
| Barras iniciais repetidas | `//...` é ambíguo e negado | `//...` é ambíguo e negado |

## 6. Compatibilidade

- `packages/contracts` não foi alterado.
- `packages/agent_core` foi alterado na PC-004.1 para saneamento de argumentos,
  checagem de plataforma, fail-closed e auditoria de decisões (seção 11).
- `ToolRegistry.register()` exige `manifest` desde a PC-004.1.1; registro sem
  manifesto é rejeitado. O `ToolSpec` público continua mutável, mas o registry
  preserva um snapshot imutável.
- `PolicyEngine` mantém a assinatura pública de `evaluate()`; configurações
  inválidas passaram a falhar de forma controlada.
- `CapabilityReport`, `describe_capabilities` e `Risk.READ` permanecem iguais.
- `BLOCKED_PREFIXES` ganhou `C:\Windows` na PC-003.1 e `/usr`/`/etc` na PC-004.1,
  sem remover nenhuma raiz anterior.
- Na PC-004.1, `read_file` passou a exigir `WorkspacePolicy` explícita e nega
  leitura sem workspace; a mudança é intencional e mais restritiva.
- A verificação adicional de argumentos alternativos é mais restritiva, nunca mais
  permissiva.
- Caminhos relativos Windows deixaram de ser permitidos por padrão; a mudança é
  mais restritiva e só afeta valores com sintaxe de caminho.
- Na PC-003.2, a inspeção recursiva passou a incluir `os.PathLike` em qualquer
  profundidade suportada; a mudança é mais restritiva e não altera assinaturas.
- Na PC-003.3, cada `PathLike` é convertido no máximo uma vez por avaliação; o
  cache é local e não global, sem alterar contratos públicos.
- Nenhuma chamada de ferramenta do `AgentCore` ignora o `PolicyEngine`. A CLI de
  descoberta continua sendo um caminho read-only separado (seção 11.10).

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
- raiz `C:\Windows` e filho direto são negados sem executar (0 chamadas);
- caminho relativo Windows ambíguo (`Windows\System32\...`) é negado sem executar
  (0 chamadas);
- `PathLike` protegido em argumento alternativo é negado sem executar (0 chamadas);
- `PathLike` compartilhado entre `path`, `target`, chaves e containers é convertido
  uma única vez por avaliação;
- falha de conversão de `PathLike` impede a execução (0 chamadas);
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
| `tests/pc` | 237 | 237 | 0 | 0 |
| **Total** | **245** | **245** | **0** | **0** |

Comparação com a base PC-003: 8 testes core e 100 testes PC (108 no total). A
PC-003.1 adicionou 8 testes PC, a PC-003.2 adicionou 9, a PC-003.3 adicionou 10, a
PC-004.1 adicionou 75 e a PC-004.1.1 adicionou 34; nenhum teste anterior regrediu.

Testes novos/relevantes:

- `tests/pc/test_path_preservation.py` — fluxo real, junction real, `link\..`,
  caminho relativo, variável de ambiente, separadores, caixa, inexistentes e TOCTOU;
- `tests/pc/test_policy_paths.py` — raiz `C:\Windows` e filhos, caixa alternativa,
  separadores mistos, `WindowsApps`/`WindowsBackup`/`Windows.old`, relativos
  Windows (`Windows\...`, `.\...`, `..\...`, `\...`, `C:...`), UNC, prefixos
  especiais `\\?\`/`\\.\`, regressões POSIX (`/system`, `/data/app`, `/data/data`,
  caixa POSIX e falsos positivos), `.`/`..`, tipos inválidos, argumentos
  alternativos, autonomia, `PathLike` protegido/aninhado/seguro, `PathLike` como
  chave, resultado `bytes`, conversão inválida, estruturas cíclicas e contagem
  exata de conversões por avaliação (path, compartilhado, não determinístico,
  falha, duas avaliações, container e autonomia `TOTAL`);
- `tests/pc/test_integration.py` — contagem real de chamadas em ALLOW/DENY/ASK,
  raiz `C:\Windows`, caminho relativo Windows ambíguo, `PathLike` protegido em
  argumento alternativo, conversão única por `AgentCore` e falha de conversão
  sem execução.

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
   arquivos. A PC-004.1 passou a negar textualmente pontos/espaços finais, mas
   nomes 8.3 (`WINDOW~1`), junctions, symlinks e hard links continuam dependendo da
   validação canônica no ponto de execução (`validate_path`/`WorkspacePolicy`).
   Nomes 8.3 e hard links ainda não são resolvidos.
3. **Junction real**: criada nos testes com `mklink /J`. Em ambientes onde o
   recurso não estiver disponível, o teste é ignorado explicitamente.
4. **Symlink**: criação pode exigir privilégio; quando indisponível, o teste é
   ignorado e a proteção continua coberta por simulação.
5. **Cache do relatório**: em memória; não é monitoramento contínuo.
6. **Relativos Windows**: a política é conservadora porque não é possível provar,
   sem consultar o diretório/unidade atual em tempo real, que um relativo está fora
   de `C:\Windows`. Por isso relativos comuns são negados. A alternância de unidade
   ou diretório durante a execução não é monitorada; a decisão usa apenas o texto.
7. **Resolução simbólica no ponto de execução**: `validate_path` usa
   `lstat`/`realpath`, detecta symlink/junction/reparse point e nega
   `unsafe`/`undetermined`. Nomes 8.3 e hard links permanecem limitações; a
   política textual sozinha não os resolve.
8. **Profundidade de PathLike**: a inspeção recursiva usa a pilha do Python. Um
   aninhamento extremamente profundo pode atingir o limite de recursão; estruturas
   cíclicas são interrompidas, mas o limite não é contornado. Apenas `os.PathLike`
   é convertido; objetos arbitrários não são transformados em string.
9. **Cache de PathLike**: o cache é por identidade e vive apenas durante uma
   avaliação. A primeira conversão é a usada, mesmo que o objeto mude depois; não
   há detecção de mutação. Não há cache global nem reaproveitamento entre
   avaliações. A retenção de referências fortes dura somente até o fim da
   avaliação.
10. **Escopo**: a PC-003/PC-003.1/PC-003.2/PC-003.3 não implementa ferramentas de
    terminal, leitura/escrita de arquivos ou controle do computador.

## 10. Decisões de compatibilidade

- A correção do caminho original foi feita no contexto e no detector, sem alterar
  contratos compartilhados.
- A correção do Policy Engine foi interna, preservando assinaturas públicas.
- Na PC-003.1, `C:\Windows` foi adicionado como raiz protegida independente,
  sem remover `C:\Windows\System32` nem as raízes POSIX.
- A classificação Windows/POSIX é feita pela sintaxe do caminho para manter o mesmo
  comportamento em todos os hosts.
- Caminhos relativos Windows ambíguos são negados; relativos à raiz da unidade com
  primeiro componente diferente de `Windows` continuam permitidos.
- `os.PathLike` é convertido com `os.fspath()` (e `os.fsdecode()` para `bytes`),
  nunca com `str()` genérico; conversão inválida é negada com motivo claro.
- Estruturas cíclicas são tratadas por conjunto de `id()` visitados, sem recursão
  infinita.
- Na PC-003.3, cada `PathLike` é convertido no máximo uma vez por avaliação, com
  cache local e referências fortes durante a avaliação; não há cache global.
- Caminhos ambíguos são negados; caminhos vazios, ausentes e sem sintaxe de caminho
  não são bloqueados.
- Nenhum merge na `main` foi realizado.

## 11. PC-004.1 — Hardening do Policy Engine e da fronteira de execução

### 11.1 Motivação

A auditoria PC-004 reproduziu bypasses críticos que as seções anteriores não
cobriam: mappings que não eram `dict`, subclasses de `str`, `PathLike` não
determinístico, ponto/espaço final, junctions reais lidas por `read_file`,
`PERSONALIZADO` fail-open e ausência de fronteira de workspace. A PC-004.1 corrige
esses pontos sem criar ferramentas reais de operação do desktop e sem alterar
`packages/contracts`.

### 11.2 Nova fronteira de execução

```text
ToolCall.args
  -> AgentCore: sanitize_arguments()
       - aceita apenas Mapping
       - aceita str exato; rejeita subclasses de str
       - converte PathLike uma única vez, com cache por chamada
       - rejeita tipos não suportados, ciclos e falhas de iteração/conversão
  -> PolicyEngine: inspect_arguments() sobre os argumentos já canônicos
  -> AgentCore: valida risco declarado e plataforma
  -> ferramenta de arquivo: WorkspacePolicy.validate_read()/validate_write()
       - validate_path() canônico no ponto de uso
       - lstat componente a componente, detecção de reparse/symlink
       - realpath + raízes protegidas + contenção no workspace
  -> fn(**argumentos_canonicos)
```

Garantias:

1. A ferramenta recebe exatamente a cópia canônica que a política inspecionou.
2. Nenhuma ferramenta precisa (nem deve) chamar `os.fspath()` novamente.
3. Um `PathLike` que devolve caminho seguro na primeira conversão e protegido na
   segunda executa com o caminho seguro e sofre uma única conversão.
4. Tipos não inspecionáveis negam a chamada; não há autorização por ausência de
   inspeção.

### 11.3 Política central de caminhos

`packages/security/paths.py` concentra:

- `BLOCKED_PREFIXES`, agora também com `/usr` e `/etc` (alinhado ao
  `PathSafetyChecker`; ver B-01);
- `protected_reason()` — inspeção textual pura usada pelo Policy Engine;
- `validate_path()` — validação canônica usada no ponto de execução;
- `WorkspacePolicy` — fronteira explícita de leitura/escrita;
- constantes `SAFE`, `UNSAFE`, `UNDETERMINED`.

`validate_path()`:

1. aceita somente `str` exato;
2. expande variáveis e rejeita variável não resolvida;
3. rejeita UNC, caminho relativo à unidade, relativo ambíguo quando exigido;
4. rejeita componente com ponto ou espaço final no Windows;
5. remove prefixos estendidos `\\?\` / `\\.\` antes da inspeção;
6. percorre os componentes com `lstat`, sem normalizar cedo;
7. nega symlink, junction ou reparse point em qualquer componente;
8. compara o caminho textual e o `realpath` com as raízes protegidas;
9. exige identidade entre caminho normalizado e resolvido;
10. quando `require_workspace=True`, exige contenção textual e resolvida na raiz;
11. falha de `lstat`/`realpath` vira `undetermined`, nunca autorização;
12. `allow_missing="leaf"` permite apenas o componente final ausente, após validar
    todos os pais.

`PathSafetyChecker` foi refatorado para delegar a `validate_path()`, mantendo a
API pública e o comportamento observado pelo probe de escrita.

### 11.4 Fronteira de workspace

- A raiz é fornecida explicitamente (`default_registry(workspace=...)` ou
  `WorkspacePolicy([...])`). Não existe raiz fixa no código.
- A raiz precisa ser absoluta, existente, segura e sem link/reparse.
- `read_file` usa `create_read_file(WorkspacePolicy)`, revalida imediatamente antes
  do `open` e nega `..`, junction, symlink, caminho fora do workspace, arquivo
  protegido e falha de resolução.
- Sem workspace configurado, toda leitura é negada.
- `_read_file` histórico permanece no módulo apenas fail-closed; ele não lê sem uma
  política explícita.
- `validate_write()` usa `allow_missing="leaf"` para futuras ferramentas de escrita.

### 11.5 Fail-closed de política e configuração

- `PolicyEngine` valida `Autonomy` na construção; valor inválido gera
  `PolicyConfigurationError`.
- `custom` precisa ser `Mapping`; valores aceitos são `Decision` ou strings
  conhecidas (`allow`/`ask`/`deny`). `None`, `False`, `0`, números, objetos e
  strings desconhecidas falham na construção.
- Risco inválido gera `DENY`, sem `KeyError`.
- `AgentCore` executa somente quando a decisão final é exatamente
  `Decision.ALLOW`.
- ASK exige aprovação explicitamente `True`; aprovação truthy não booleana, exceção
  do aprovador ou decisão desconhecida negam.
- Exceções do Policy Engine são convertidas em negação controlada sem executar a
  ferramenta.

### 11.6 Registro confiável e plataformas

A PC-004.1.1 endureceu este ponto: o manifesto deixou de ser opcional.

- `ToolManifest` registra revisão explícita de nome, risco e plataformas.
  `ToolRegistry.register(...)` **exige** um manifesto; registro sem manifesto é
  rejeitado.
- Manifesto não revisado (`reviewed is not True`), nome/risco/plataformas
  divergentes ou metadados inválidos impedem o registro.
- No momento do registro é criado um `RegisteredTool` imutável com nome, categoria,
  descrição, risco, plataformas, função e manifesto revisado. O snapshot não
  compartilha a instância mutável de `ToolSpec` fornecida pelo chamador.
- `ToolRegistry.resolve()` devolve o snapshot somente após recalcular o fingerprint
  e conferir manifesto/metadados. A partir da PC-004.3.1, `ToolRegistry.get()` foi
  removido; `get_spec()` devolve somente cópia dos metadados e nunca o callable.
  `resolve()` é reservado à fronteira de execução confiável do `AgentCore`.
- Re-registrar um nome já existente é rejeitado, mesmo com metadados iguais.
- `AgentCore` resolve o snapshot confiável, valida novamente o registro antes da
  política e revalida imediatamente antes de executar. Risco e plataformas efetivos
  vêm sempre do snapshot revisado, nunca de `ToolSpec` mutável do chamador.
- O manifesto é um controle de revisão, **não** um sandbox e **não** prova o
  comportamento de uma função Python arbitrária. Essa limitação permanece.
- `AgentCore` valida as plataformas do snapshot antes da execução. Lista vazia,
  metadados inválidos, plataforma desconhecida e plataforma incompatível negam;
  `"*"` e `"any"` são aceitos como wildcard explícito.

### 11.7 Auditoria de decisões

Eventos emitidos:

| Evento | Conteúdo |
|---|---|
| `tool.requested` | ferramenta e `call_id` |
| `policy.decided` | ferramenta, `call_id`, decisão, motivo, risco, plataforma, aprovação |
| `permission.asked` | `call_id` e motivo (ASK) |
| `policy.resolved` | decisão final e resultado da aprovação (ASK) |
| `tool.denied` | `call_id` e motivo |
| `tool.failed` | `call_id` e erro |
| `tool.completed` | `call_id` |
| `audit.failed` | evento que falhou e tipo do erro |

ALLOW, DENY e ASK deixam trilha. Falha do sink antes da execução nega a chamada;
falha do sink em `tool.completed` sinaliza `ok=False` com a mensagem de auditoria.
Os eventos não incluem os argumentos completos nem conteúdo de arquivos.

### 11.8 Status dos achados da PC-004

| Achado | Status | Evidência |
|---|---|---|
| C-01 mapping não-dict | RESOLVIDO | `UserDict`, `MappingProxyType` e Mapping próprio negados; testes `test_pc0041_arguments` |
| C-02 subclasse de str | RESOLVIDO | `strip`/`startswith` sobrescritos negados; testes de regressão |
| C-03 PathLike divergente | RESOLVIDO | conversão única; ferramenta recebe o valor aprovado; testes de contador |
| C-04 ponto/junction/reparse | RESOLVIDO | `validate_path` + guard negam; testes reais de junction/symlink |
| C-05 custom fail-open | RESOLVIDO | valores inválidos falham na construção; testes |
| A-01 leitura arbitrária | PARCIALMENTE RESOLVIDO | `WorkspacePolicy` + `read_file_verified`; hard links com contagem > 1 são negados e a identidade é conferida por handle. Persistem: conteúdo ainda pode mudar após a abertura, nomes 8.3 não são expandidos e não há sandbox/atomicidade total. Ver seção 12.3 |
| A-02 composition root | NÃO RESOLVIDO | `apps/`/`services/` continuam vazios; pendência explícita |
| A-03 risco declarado | RESOLVIDO (integridade pós-registro) | manifesto obrigatório, snapshot imutável, fingerprint e revalidação; mutação/rebaixamento negados; sandbox continua separado |
| A-04 plataformas | RESOLVIDO | validação antes da execução; testes Windows/Android simulados por patch |
| M-01 exceções/enums | RESOLVIDO | configuração controlada e negação sem execução |
| M-02 auditoria ALLOW | RESOLVIDO | `policy.decided` com motivo/risco/plataforma |
| M-03 duas políticas | RESOLVIDO | `PathSafetyChecker` delega à política central |
| B-01 raízes POSIX | RESOLVIDO | `/usr` e `/etc` alinhados |
| B-02 teste de eventos | RESOLVIDO | expectativa atualizada para `policy.decided` |

**A PC-003 não é declarada consolidada automaticamente.** A decisão final continua
pendente de revisão do gerente técnico e do DONO, após eventual PC-004.2.

### 11.9 Testes da PC-004.1 e PC-004.1.1

| Conjunto | Executados | Aprovados | Falhas | Ignorados |
|---|---:|---:|---:|---:|
| `tests/test_core.py` | 8 | 8 | 0 | 0 |
| `tests/pc` | 237 | 237 | 0 | 0 |
| **Total** | **245** | **245** | **0** | **0** |

`compileall` passou. Os testes novos estão em:

- `tests/pc/test_pc0041_arguments.py` — C-01, C-02, C-03, C-05, M-01;
- `tests/pc/test_pc0041_paths.py` — C-04, A-01, workspace, junction/symlink reais;
- `tests/pc/test_pc0041_agent_boundary.py` — A-03, A-04, M-02, sink/auditoria;
- `tests/pc/test_pc0041_1_registry.py` — 34 testes de manifesto obrigatório,
  snapshot imutável, integridade do AgentCore e rebaixamento de risco.

Os 75 testes da PC-004.1 e os 34 da PC-004.1.1 somam 109 testes específicos; os
128 anteriores continuam passando.

### 11.10 Limitações e riscos residuais

1. **TOCTOU**: a abertura por handle e a comparação de volume/file ID reduzem a
   janela entre validação e operação (seção 12.3). A operação continua não sendo
   atômica: outro processo pode alterar o conteúdo do mesmo objeto depois da
   abertura, e não há sandbox. O runtime não promete atomicidade impossível.
2. **Nomes 8.3 e hard links**: hard links com `nNumberOfLinks != 1` passaram a ser
   negados e reparse points não são seguidos na abertura (seção 12.3). Nomes curtos
   8.3 ainda não são expandidos; formas que não podem ser provadas devem ser
   negadas.
3. **Manifesto/snapshot não são sandbox**: `ToolManifest` e o snapshot imutável
   protegem os metadados revisados contra mutação e rebaixamento após o registro,
   mas não provam que a função executa apenas o risco declarado. Ferramentas de
   produção exigem revisão explícita e, para código não confiável, isolamento de
   processo/sandbox; não há sandbox nesta entrega.
4. **Composition root ausente (A-02)**: não há `apps/desktop` montando
   `ToolRegistry` + `AgentCore` + `PolicyEngine` + runtime. A integração continua
   em nível de adaptador/testes.
5. **Workspace explícito**: `read_file` nega sem workspace; quem compõe o runtime
   precisa fornecer e validar a raiz.
6. **Plataformas**: `darwin` não está na lista padrão de `ToolSpec`; ferramentas
   padrão serão negadas no macOS até revisão dos metadados.
7. **CLI de descoberta**: é estritamente passiva e chama `discover_passive()`
   diretamente, sem `AgentCore`/`PolicyEngine`. Não executa subprocessos nem
   sondagens de versão e não concede autorização; não é o fluxo de produção.
8. **Auditoria**: o motivo pode conter o caminho envolvido; não contém conteúdo de
   arquivos nem argumentos completos. O sink externo pode falhar; nesse caso a
   execução é negada ou sinalizada como falha.

### 11.11 Compatibilidade

- `packages/contracts` não foi alterado.
- `ToolRegistry.register()` **exige** `manifest`; a compatibilidade de assinatura é
  mantida, mas registro sem manifesto passou a ser erro (mudança intencional).
- `ToolRegistry.register()` devolve o snapshot `RegisteredTool`; chamadas que ignoram
  o retorno continuam funcionando.
- `ToolRegistry.get()` foi removido na PC-004.3.1. `get_spec()` devolve apenas
  metadados (sem callable); `resolve()` continua sendo a API da fronteira de
  execução usada pelo `AgentCore`.
- `default_registry()` ganhou `workspace`/`workspace_policy` opcionais; sem
  workspace, `read_file` falha fechado (mudança intencional).
- `PathSafetyChecker` mantém a API e delega à política central.
- `BLOCKED_PREFIXES` ganhou `/usr` e `/etc`; nenhuma raiz foi removida.
- `AgentCore` passou a emitir `policy.decided` (e `policy.resolved` em ASK); testes
  que exigiam exatamente `tool.requested`/`tool.completed` foram atualizados.
- A mudança é mais restritiva, nunca mais permissiva.

### 11.12 Conclusão da PC-004.1

As correções críticas e altas têm regressão automatizada e validação no Windows
real. A fronteira de workspace está efetiva para `read_file`; a ferramenta recebe os
argumentos efetivamente autorizados; a decisão final exige `Decision.ALLOW`; riscos
e plataformas são validados a partir do snapshot revisado; a auditoria registra
decisões. A composição de produção (A-02) continua pendente. A integridade dos
metadados pós-registro (A-03) está coberta por testes de mutação e rebaixamento,
mas a impossibilidade de provar estaticamente o comportamento de uma função
arbitrária e a ausência de sandbox permanecem limitações documentadas. Nenhuma
ferramenta real de operação do desktop foi introduzida.

### 11.13 PC-004.1.1 - Integridade do registro de ferramentas

### 11.13.1 Motivação

A revisão independente da PC-004.1 apontou que o manifesto era opcional, que o
`AgentCore` podia usar metadados mutáveis e que `ToolSpec.risk`/`platforms` podiam
ser alterados após o registro — inclusive rebaixando WRITE/EXECUTE para READ. A
PC-004.1.1 corrige apenas essa fronteira, sem criar ferramentas operacionais.

### 11.13.2 Quem pode registrar e criar manifestos

- O registro é código de composição confiável: somente o composition root (ainda
  pendente em A-02) ou código de teste explicitamente controlado deve chamar
  `ToolRegistry.register()`.
- O manifesto é criado na mesma fronteira de confiança, idealmente por
  `ToolManifest.from_spec(spec, source=...)` após revisão humana/técnica.
- `reviewed=True` é uma declaração explícita de que nome, categoria, descrição,
  risco e plataformas foram revisados. Não é uma prova de comportamento e não
  concede confiança a código de terceiros.
- Um chamador que já executa código arbitrário no processo não é uma fronteira de
  segurança: ele pode adulterar qualquer objeto Python. O limite protegido é o uso
  normal do registry/AgentCore, não um adversário com execução arbitrária in-process.

### 11.13.3 Metadados protegidos contra mutação

No registro, o registry copia nome, categoria, descrição, risco e plataformas para
um `RegisteredTool` imutável e calcula um fingerprint que inclui os metadados, o
manifesto e `id(fn)`. Assim:

- alterar o `ToolSpec` original depois do registro não altera o snapshot;
- alterar o objeto devolvido por `get()` não altera o snapshot (é uma cópia);
- alterar o snapshot interno, o manifesto, a função ou o fingerprint é detectado
  por `resolve()`/`verify_registered_tool()`;
- re-registrar o mesmo nome é rejeitado, impedindo substituição/rebaixamento;
- `AgentCore` rejeita registry sem `resolve`, retorno que não seja
  `RegisteredTool`, manifesto ausente/não revisado/incompatível e fingerprint
  divergente.

O risco e as plataformas usados pela política e pela auditoria vêm do snapshot.
Uma tentativa de rebaixar WRITE/EXECUTE para READ depois do registro continua sendo
avaliada como WRITE/EXECUTE e é negada quando a autonomia não autoriza.

### 11.13.4 O que o manifesto/snapshot não provam

Nada disso prova que a função Python execute somente leitura. Uma função registrada
como READ pode escrever arquivos ou iniciar processos se seu código fizer isso. A
revisão reduz o risco de metadados adulterados, mas código não confiável ainda
exige sandbox/isolamento de processo, que permanece uma proteção futura e separada.

### 11.13.5 Validação real

No Windows 11 `10.0.26200`, Python 3.14.7, AMD64, foram verificados: registro
válido e execução com metadados íntegros; rejeição de registro sem manifesto, não
revisado, com risco divergente e com plataforma divergente; mutação de
`spec.risk`/`spec.platforms` ignorada; rebaixamento WRITE→READ negado sem chamar a
ferramenta; execução WRITE aprovada com auditoria de risco `WRITE`; re-registro
como READ rejeitado; e snapshot interno corrompido detectado pelo `resolve()` e
negado pelo `AgentCore`.

## 12. PC-004.3 — Hardening P0 antes do composition root

A auditoria PC-004.2 apontou seis achados P0. Esta seção registra causa, correção,
testes, garantia real, limitação residual e risco remanescente de cada um. A missão
não criou composition root, sandbox, ferramenta de mouse/teclado/tela, escrita
operacional nem execução de comandos. `packages/contracts` não foi alterado.

### 12.1 F01 — Efeitos colaterais da ferramenta READ

**Causa.** A descoberta chamava um probe que criava e removia um arquivo
temporário no workspace, e o adaptador aceitava `**runtime_kwargs`, podendo ligar
sondagens de versão (subprocessos) em uma ferramenta registrada como `Risk.READ`.
A descrição dizia “somente leitura” sem refletir esse comportamento.

**Correção.**

- `runtimes/desktop/probes.py` passou a usar descoberta passiva:
  `detect_workspace_writable` consulta `ctx.writable` (`os.access(..., W_OK)` no
  contexto padrão) e nunca chama `write_probe`, `remove_file` ou `run_command`.
  A evidência registra `write_test: "not_performed"`.
- `runtimes/desktop/discovery.py` ganhou `discover_passive()`, que força
  `probe_versions=False` e executa a descoberta sem escrita e sem subprocessos.
- `runtimes/desktop/integration.py` usa `discover_passive` e não aceita mais
  `**runtime_kwargs`; um chamador precisa fornecer um runtime ou relatório
  explicitamente. `register_describe_capabilities(..., probe_versions=True)` e
  equivalentes falham com `TypeError` em vez de alterar silenciosamente o READ.
- A descrição real passou a declarar: descoberta passiva, sem criar/escrever/remover
  arquivos, sem subprocessos e sem alterar o sistema.
- O teste de escrita foi isolado em `runtimes/desktop/active_probes.py` como
  `workspace_write_probe`, `Risk.WRITE`, não registrado automaticamente. Ele exige
  aprovação quando a autonomia exige e usa `FILE_FLAG_DELETE_ON_CLOSE`; não é
  ferramenta operacional de escrita.

**Testes.** `tests/pc/test_pc0043_f01_passive.py`, `tests/pc/test_hardening.py`,
`tests/pc/test_discovery.py`, `tests/pc/test_integration.py` e
`tests/pc/test_path_preservation.py`: `describe_capabilities` sob OBSERVADOR não
cria arquivo e não executa subprocesso; descoberta passiva não chama `write_probe`,
`remove_file` nem `run_command`; CLI passiva não escreve nem executa; kwargs de
risco são rejeitados; o probe WRITE separado exige aprovação e não deixa resíduo.

**Garantia real.** A ferramenta READ executa apenas descoberta passiva e não tem
caminho de código que crie, escreva ou remova arquivos ou inicie subprocessos. A
capacidade `workspace.writable` é uma avaliação de permissão, não um teste de
escrita.

**Limitação residual.** `os.access` reflete as permissões do processo no momento da
consulta e pode divergir de uma escrita real (ACLs, quotas, disco cheio,
virtualização). O probe WRITE separado é o único que comprova escrita e não é
usado pela descoberta READ.

**Risco remanescente.** Baixo para o READ; a permissão declarada não deve ser
tratada como autorização nem como garantia de que uma escrita futura terá sucesso.

### 12.2 F02 — Mutações do approver nos argumentos

**Causa.** Política e approver recebiam a mesma estrutura mutável que seria usada
na execução. Um approver podia trocar `path`, alterar valores aninhados, inserir
campos, substituir tipos ou limpar a chamada.

**Correção.** `packages/agent_core/__init__.py` agora cria cópias independentes com
`sanitize_arguments` em três momentos: política, aprovação e revalidação final
imediatamente antes da execução. As cópias da política e do approver são
descartadas. A ferramenta recebe a reconstrução canônica final; falha de cópia,
serialização ou validação nega a chamada sem executar a ferramenta. O retorno do
approver só aprova quando é exatamente `True`.

**Testes.** `tests/pc/test_pc0043_f02_approver.py`: alteração de `path`, valores
aninhados, argumentos novos, substituição de tipos, remoção de campos e mutação da
chamada original não chegam à ferramenta; caminho protegido não é injetado; falha
do approver e política mutante não executam a ferramenta.

**Garantia real.** O approver recebe uma representação independente e qualquer
mutação é descartada. A ferramenta executa exatamente os argumentos canônicos
avaliados pela política, com revalidação final.

**Limitação residual.** A cópia profunda depende de `sanitize_arguments` aceitar o
tipo; tipos não suportados são negados, não copiados. O approver é código confiável
da composição e pode negar a chamada, mas não pode alterá-la.

**Risco remanescente.** Baixo, desde que o approver seja código de confiança; código
arbitrário in-process continua fora do modelo de ameaça.

### 12.3 F03/F04 — Hard links e TOCTOU

**Causa.** A validação era textual e acontecia antes de um `open()` por nome. O
arquivo podia ser trocado entre validação e abertura, e hard links permitiam que um
caminho “dentro” do workspace apontasse para o mesmo objeto de um arquivo externo.

**Correção.** `packages/security/file_access.py` encapsula a API nativa e é usado
por `packages/tools/__init__.py` em `read_file_verified`:

- no Windows, abre com `CreateFileW` + `FILE_FLAG_OPEN_REPARSE_POINT`, consulta
  `GetFileInformationByHandle` e `GetFinalPathNameByHandleW`, compara volume/file
  ID e exige `nNumberOfLinks == 1`;
- reparse points/symlinks/junctions e diretórios são negados na própria abertura;
- o caminho final do handle precisa passar pela `WorkspacePolicy` e coincidir com o
  caminho validado;
- a leitura usa o handle já aberto, reduzindo a janela entre validação e operação;
- em POSIX usa `O_NOFOLLOW` + `/proc/self/fd`; sem esse mecanismo, falha fechada com
  `NativeFileAccessUnavailable`;
- o probe de escrita diagnóstico usa a mesma abertura verificada, `CREATE_NEW` e
  `FILE_FLAG_DELETE_ON_CLOSE`.

**Testes.** `tests/pc/test_pc0043_file_identity.py`: arquivo normal; hard link para
arquivo externo e com conteúdo sensível; hard link dentro do mesmo workspace
(também negado); symlink e junction reais; troca para hard link externo ou symlink
entre validação e abertura; arquivo removido durante a operação; volume/file ID
divergente; plataforma sem suporte nativo; probe de escrita sem resíduo.

**Garantia real.** A identidade do objeto aberto é conferida por handle; hard links
com mais de um link e reparse points são negados; a operação não depende de abrir
novamente por nome depois da validação. Isso **não é sandbox** e **não é
atomicidade total**.

**Limitação residual.** Outro processo ainda pode alterar o conteúdo do mesmo objeto
depois da abertura (identidade do objeto preservada, conteúdo não congelado). Nomes
8.3 não são expandidos. A proteção POSIX depende de `O_NOFOLLOW` e `/proc`; sem eles
a operação falha fechada. Não há isolamento de processo.

**Risco remanescente.** Médio enquanto não houver sandbox; o vetor de hard link e a
troca de caminho antes da abertura estão tratados, mas não há promessa de conteúdo
imutável nem de confinamento absoluto.

### 12.4 F05 — Workspace amplo ou raiz de unidade

**Causa.** `WorkspacePolicy` aceitava raízes como `C:\`, UNC e diretórios amplos,
transformando uma configuração inválida em autorização.

**Correção.** `packages/security/paths.py` valida especificidade na construção e
falha fechado com `PolicyConfigurationError`:

- rejeita raiz de unidade (`C:\`, `D:\`) e UNC;
- rejeita raízes protegidas (`C:\Windows`, `C:\Program Files`, `C:\ProgramData`,
  `C:\Users`, diretórios de sistema POSIX);
- rejeita home e raízes amplas do perfil (`Documents`, `Desktop`, `Downloads`,
  `AppData`, `OneDrive`);
- exige um diretório dedicado (não a raiz da unidade) e rejeita caminho
  inexistente,
  junction/symlink como raiz e componentes ambíguos (`.`/`..`, ponto/espaço final);
- `allow_broad=True` é uma exceção explícita e justificada que ainda rejeita raiz
  de unidade, UNC e raízes protegidas.

**Testes.** `tests/pc/test_pc0043_workspace.py`: `C:\`, `D:\`, UNC, `C:\Windows`,
`C:\Program Files`, home, documentos, caminho inexistente, junction, symlink,
componentes ambíguos e raiz válida com espaços; workspace de desenvolvimento do
projeto continua aceito; `allow_broad` não libera raiz de unidade.

**Garantia real.** Configuração inválida não é convertida em workspace válido; a
política falha na construção.

**Limitação residual.** A lista de raízes sensíveis é objetiva e documentada, mas
não conhece todo diretório de sistema de terceiros; a exceção `allow_broad` é uma
decisão explícita do operador e deve ser justificada.

**Risco remanescente.** Baixo para a configuração padrão; uma exceção ampla
consciente continua sendo responsabilidade da composição.

### 12.5 F09 — Auditoria persistente e obrigatória

**Causa.** A auditoria era uma lista pública mutável em memória, sem persistência,
ordem verificável, integridade, retenção ou fail-closed obrigatório.

**Correção.** `packages/security/audit.py` define `AuditSink` e
`PersistentAuditSink`:

- arquivo JSON Lines com `seq`, `ts`, `event_id`, `type`, `payload`, `prev_hash` e
  `hash` (SHA-256 encadeado);
- ordem preservada e sequência contínua; `verify()` recalcula a cadeia, detecta
  registro alterado/truncado, sequência quebrada e hash divergente, e informa
  `anchored=False` quando a retenção removeu o início;
- limites `max_bytes`, `max_files`, `retention_days` e `max_records`, com rotação e
  retenção por mtime;
- redaction recursiva de chaves sensíveis (`password`, `token`, `content`, `args`,
  `stdout`, etc.) e de padrões `password=`, `Bearer`; strings longas são truncadas;
- `fsync` configurável; falha de escrita marca o sink indisponível e levanta
  `AuditUnavailableError`;
- `AgentCore` aceita objeto com `append` ou callable, expõe `events` como tupla
  somente leitura (diagnóstico) e ganhou `require_audit=True`, que falha na
  construção sem sink persistente.

**Testes.** `tests/pc/test_pc0043_audit.py`: persistência após reiniciar o
`AgentCore`; ordem; hash chain; registro alterado e truncado; falha de escrita;
disco cheio simulado; escrita parcial; redaction; rotação; limite por registros;
sink indisponível antes (nega sem executar) e depois (executa, mas retorna `ok=False`
com o output e a mensagem de auditoria); auditoria obrigatória sem sink; lista
pública não é a auditoria oficial.

**Garantia real.** Quando um `PersistentAuditSink` é fornecido, os eventos são
persistidos em ordem com hash chain verificável. Falha anterior à execução nega a
chamada; falha posterior é identificada sem fingir que a operação não ocorreu. O
sink é a auditoria oficial; a lista em memória é apenas diagnóstico.

**Limitação residual.** `require_audit` é opt-in nesta missão para preservar
adaptadores e testes existentes; a composição de produção **deve** passar um sink
persistente e `require_audit=True`. O hash chain detecta adulteração/truncamento,
mas não impede um adversário com controle total do arquivo de reescrever a cadeia
inteira nem protege contra remoção de todos os arquivos; não é WORM nem assinatura
externa. A retenção pode remover o início da cadeia (`anchored=False`).

**Risco remanescente.** Médio até a composição de produção habilitar
obrigatoriamente o sink; a integridade é local e detectável, não resistente a
adulteração total do armazenamento.

### 12.6 Testes e validação real

Executados no Windows 11 `10.0.26200`, Python 3.14.7, AMD64, com cache de bytecode
fora do repositório:

| Conjunto | Executados | Aprovados | Falhas | Observação |
|---|---:|---:|---:|---|
| `python tests/test_core.py` | 8 | 8 | 0 | regressão central |
| `python -m unittest discover -s tests/pc` | 297 | 297 | 0 | PC-004.3 + regressões |
| `python -m compileall -q packages runtimes tests` | — | passou | 0 | sem erro de compilação |

Os testes novos específicos são:

- `tests/pc/test_pc0043_f01_passive.py` — F01;
- `tests/pc/test_pc0043_f02_approver.py` — F02;
- `tests/pc/test_pc0043_file_identity.py` — F03/F04;
- `tests/pc/test_pc0043_workspace.py` — F05;
- `tests/pc/test_pc0043_audit.py` — F09;
- `tests/pc/test_pc0043_integration.py` — regressão integrada dos cinco eixos.

Testes que exigem symlink/junction/handle real são marcados com
`skipUnless(Windows)`; a execução acima ocorreu no Windows real. Testes de
plataforma sem suporte simulam a ausência do mecanismo nativo e exigem falha
fechada. Nenhum teste foi mascarado ou removido; os 128 testes anteriores e os 109
da PC-004.1/PC-004.1.1 continuam passando.

### 12.7 Conclusão da PC-004.3

Os seis achados P0 têm correção e regressão automatizada. Permanecem fora desta
missão, por decisão explícita: composition root (A-02), sandbox/isolamento de
processo, ferramentas reais de operação do desktop e PC-005. A proteção por handle
não é sandbox; a auditoria persistente é obrigatória apenas quando a composição
passar `require_audit=True` e um sink; o workspace exige configuração dedicada. A
revisão independente do GERENTE continua necessária antes de qualquer PC-005.

## 13. PC-004.3.1 — fechamento das pendências de segurança

A revisão independente da PC-004.3 confirmou as melhorias e apontou quatro
pendências. Esta seção registra a correção de cada uma, sem composition root,
sandbox, ferramentas reais de desktop ou PC-005. `packages/contracts` não foi
alterado.

### 13.1 F01 residual — fallback ativo no provider READ

**Causa.** `CapabilityReportProvider.get_report()` usava `discover_passive()`
quando disponível, mas recorria a `discover()` quando o runtime não oferecia o
método passivo. Isso permitia que uma ferramenta `Risk.READ` executasse o caminho
ativo.

**Correção.** O provider agora aceita somente um relatório pré-existente ou um
runtime com `discover_passive()` callable. Runtime sem esse contrato falha com
`TypeError`; `discover()` nunca é chamado como fallback. O comportamento é
fail-closed e o erro chega ao `AgentCore` como `ToolResult(ok=False)`.

**Testes.** `tests/pc/test_pc0043_1_f01_passive_contract.py`: runtime sem
`discover_passive()`; runtime com `discover_passive()`; runtime cujo `discover()`
tem efeito colateral; relatório pré-existente; execução via `AgentCore`.

**Garantia real.** A ferramenta READ não possui caminho de código que chame o
método ativo de descoberta.

**Limitação residual.** O runtime precisa implementar corretamente o contrato
`discover_passive()`; o adaptador não prova o comportamento interno de um objeto
arbitrário.

### 13.2 F06 — acesso direto ao callable do registry

**Causa.** `ToolRegistry.get()` devolvia `(ToolSpec, registro.fn)`, expondo o
callable operacional fora da fronteira do `AgentCore`.

**Correção.** `get()` foi removido. A consulta pública usa `get_spec()`, que
devolve somente uma cópia dos metadados, ou `list()`/`manifest()`, que também não
expõem callable. `resolve()` permanece reservado ao `AgentCore` e à fronteira de
execução confiável; seu docstring explicita que não é uma API comum de consulta.

**Testes.** `tests/pc/test_pc0043_1_f06_registry.py`: ausência de `get()`;
`get_spec()` sem `fn`; `list()`/`manifest()` sem callable; cópia independente; e
execução legítima via `AgentCore`.

**Garantia real.** A API pública de consulta não entrega o callable registrado.

**Limitação residual.** `resolve()` continua devolvendo o snapshot com a função
para a fronteira de execução; código Python arbitrário no mesmo processo não é
isolado. Isso não é sandbox.

### 13.3 F08 — CLI com caminho ativo

**Causa.** A CLI aceitava `--probe-versions` e chamava `discover_capabilities()`
diretamente, permitindo sondagens de versão fora do `AgentCore`, da aprovação e da
auditoria.

**Correção.** A CLI usa exclusivamente `WindowsRuntimeDiscovery(...).discover_passive()`.
A opção `--probe-versions` foi removida; `--no-version-probes` continua aceita por
compatibilidade e é inócua. Ajuda e documentação declaram que a CLI é estritamente
passiva, não executa subprocessos e não aplica política. As APIs internas
`discover()`/`discover_capabilities(probe_versions=True)` continuam existindo para
diagnóstico controlado, mas não são acessíveis pela CLI.

**Testes.** `tests/pc/test_pc0043_1_f08_cli.py`: flag ativa rejeitada; opção de
compatibilidade aceita; `subprocess.run` proibido durante a execução; PATH
adulterado com `git.cmd` falso não executado e sem marcador de execução.

**Garantia real.** A CLI não possui flag ou rota que ative subprocessos/sondagens.

**Limitação residual.** APIs Python internas ainda permitem sondagem ativa quando
chamadas explicitamente por código confiável; isso não passa pelo `AgentCore`.

### 13.4 F09 residual — validação apenas do último registro

**Causa.** `PersistentAuditSink._load_tail()` verificava somente o último registro
de cada arquivo, aceitando cadeia histórica adulterada ou descontínua.

**Correção.** A inicialização usa `_check_chain()`, que valida todos os registros
dos arquivos rotacionados e atual: JSON, campos obrigatórios, tipos, `seq`,
`prev_hash`, hash e continuidade entre arquivos. Corrupção, truncamento, sequência
quebrada ou hash inválido levantam `AuditIntegrityError` antes de qualquer nova
gravação. A retenção remove apenas o prefixo mais antigo, preservando uma cadeia
contígua e permitindo `anchored=False` quando o início legítimo foi removido. A
verificação e a inicialização compartilham a mesma rotina sob o lock do sink.

**Testes.** `tests/pc/test_pc0043_1_f09_audit_chain.py`: reinício válido;
registro antigo adulterado; registro final adulterado; truncamento; sequência
quebrada entre arquivos; rotação válida; retenção com cadeia não ancorada; arquivo
vazio.

**Garantia real.** Um sink não inicia nova sessão sobre cadeia histórica
corrompida.

**Limitação residual.** A hash chain detecta adulteração/truncamento local, mas
não impede um adversário com controle total do armazenamento de reescrever toda a
cadeia. A retenção pode remover o início (`anchored=False`). A auditoria não é
inviolável.

### 13.5 Validação da PC-004.3.1

Windows 11 `10.0.26200`, Python 3.14.7, AMD64:

| Conjunto | Executados | Aprovados | Falhas |
|---|---:|---:|---:|
| `python tests/test_core.py` | 8 | 8 | 0 |
| `python -m unittest discover -s tests/pc` | 321 | 321 | 0 |
| `python -m compileall -q packages runtimes tests` | — | passou | 0 |

Testes reais no Windows incluem PATH adulterado, rotação de auditoria, arquivos
rotacionados, hard links, symlinks/junctions e handles. Testes simulados cobrem
runtime sem contrato passivo e falha fechada de plataforma. Não houve execução em
host Linux/macOS real. Nenhum teste anterior foi removido ou mascarado.

### 13.6 Conclusão da PC-004.3.1

As quatro pendências têm correção e regressão. Permanecem não implementados:
composition root (A-02), sandbox/isolamento de processo, ferramentas reais de
desktop e PC-005. O runtime não é declarado pronto para produção; a auditoria não é
declarada inviolável; callable Python não está protegido contra código arbitrário no
mesmo processo. A revisão independente do GERENTE continua necessária.
