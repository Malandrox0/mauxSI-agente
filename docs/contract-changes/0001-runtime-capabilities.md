# Pedido de Mudança de Contrato 0001 — RuntimeCapabilities

**Status:** Proposta — precisa de acordo das duas equipes (Cell + PC)
**Autor:** Coiso (IA auxiliar)
**Data:** 09/12/2026
**Base:** `cell/import-apk-v0` (commit `e3a95e3`)
**Contrato atual:** `packages/contracts/__init__.py`, `SCHEMA_VERSION = "0.1"`
**Origem:** próximo passo do `docs/cell/RELATORIO_C0.md` — Fase C1.1 do Roadmap Cell.

## 1. Motivação

Hoje o núcleo não sabe o que cada aparelho pode ou não pode fazer. O
`PolicyEngine` decide por nível de autonomia e risco, mas não por
capacidade real do dispositivo. Na prática, isso já apareceu:

- No app v1.7 (09/12/2026), o núcleo local aparece offline:
  `Failed to connect to /127.0.0.1:8765` — o app não sabe dizer se é
  "núcleo parado", "Termux sem o servidor" ou "porta errada".
- O `DEVICE_PROFILE.md` (medido em 07/12/2026) mostra: Redmi Note 12 5G,
  Android 14, 8 núcleos, RAM total 3,39 GiB, `MemAvailable` 803 MiB na
  medição, sem root, Shizuku não verificado, Termux em uso pelo usuário.
- Em 09/12/2026, no próprio app, a RAM livre era só 1,0–1,2 GB e o
  armazenamento livre 13,2 GB. O app já avisa que o Qwen2.5-1.5B
  Instruct Q4_K_M pede ~2,0 GB, mas esse aviso é texto fixo, não um
  dado do runtime.

A proposta é transformar "o que o aparelho pode fazer" em dado
estruturado, compartilhado por Cell e PC, em vez de texto solto em
cada tela.

## 2. Proposta (adição, sem quebrar o v0.1)

Adicionar em `packages/contracts/__init__.py`, só com stdlib, no
mesmo estilo do arquivo atual:

```python
class CapabilityState(str, Enum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    REQUIRES_PERMISSION = "requires_permission"
    UNKNOWN = "unknown"

@dataclass
class Capability:
    name: str
    category: str
    state: CapabilityState
    reason: str = ""
    platforms: tuple = ("android", "windows", "linux")

@dataclass
class RuntimeCapabilities:
    platform: str  # "android" | "windows" | "linux"
    capabilities: tuple = ()
    schema: str = SCHEMA_VERSION

    def get(self, name: str):
        for cap in self.capabilities:
            if cap.name == name:
                return cap
        return None

    def is_available(self, name: str) -> bool:
        cap = self.get(name)
        return cap is not None and cap.state == CapabilityState.AVAILABLE
```

Regra de uso, para não deixar ambíguo:

- `UNAVAILABLE` nunca vira `ALLOW` no PolicyEngine, mesmo no nível
  Total. A mensagem ao usuário usa o `reason` da capacidade.
- `REQUIRES_PERMISSION` vira `ASK`, com o `reason` dizendo qual
  permissão falta.
- `UNKNOWN` vira `ASK` e pede verificação, nunca presume acesso.

## 3. Capacidades — Android (Cell, lista inicial)

Nomes em inglês, estáveis, sem espaço. Estado inicial é o que o
detector Android (Fase C1.2) deve preencher no aparelho real:

| name | category | Observação |
|---|---|---|
| `termux_home` | `arquivos` | pasta do Termux, workspace do agente |
| `shared_storage` | `arquivos` | `/storage/emulated/0`, via `termux-setup-storage` |
| `termux_api` | `sistema` | Termux:API instalado |
| `local_model` | `modelos` | carregar GGUF local cabe na RAM livre |
| `root` | `sistema` | por ora `unavailable` no aparelho de teste |
| `shizuku` | `sistema` | `unknown` até verificar o pacote |
| `accessibility` | `sistema` | por ora `unavailable` |
| `screen_capture` | `sistema` | por ora `unavailable` |
| `voice_stt` | `voz` | via Android, fase C8 |
| `voice_tts` | `voz` | via Android, fase C8 |

## 4. Capacidades — Windows (PC, a preencher pela equipe PC)

A equipe PC completa a tabela abaixo antes de aprovar, com os
mesmos nomes estáveis. Sugestão inicial, não decisão:

| name | category | Observação |
|---|---|---|
| `powershell` | `sistema` | PowerShell / CMD |
| `file_system` | `arquivos` | arquivos do usuário |
| `process` | `sistema` | gerenciar processos |
| `screen_capture` | `sistema` | captura e leitura de tela |
| `app_automation` | `sistema` | automação de aplicações |

Perguntas abertas para o PC:

1. Os nomes acima cobrem o runtime Windows ou falta algum?
2. `platform` deve ser só `"windows"` ou `"windows"` + versão?
3. A identidade do dispositivo para sincronização (Fase C9) entra
   neste contrato ou em outro?

## 5. Exemplo (JSON, como o app e o servidor vão trocar)

```json
{
  "schema": "0.2",
  "platform": "android",
  "capabilities": [
    {"name": "termux_home", "category": "arquivos", "state": "available", "reason": ""},
    {"name": "local_model", "category": "modelos", "state": "requires_permission", "reason": "RAM livre 1,0 GB, modelo pede ~2,0 GB; feche outros apps"},
    {"name": "root", "category": "sistema", "state": "unavailable", "reason": "nenhum su em /system/bin, /system/xbin ou /sbin"},
    {"name": "shizuku", "category": "sistema", "state": "unknown", "reason": "pacote nao verificado"}
  ]
}
```

## 6. Versão e compatibilidade

- `SCHEMA_VERSION`: `0.1` → `0.2`.
- Mudança aditiva: nenhum campo existente muda de nome ou de tipo.
  `ToolSpec`, `ToolCall`, `ToolResult`, `Event` e `Session`
  continuam iguais. Leitores antigos ignoram os novos tipos.
- `Event.schema` passa a carregar `"0.2"` quando o evento trouxer
  capacidades.

## 7. Aceitação

1. `packages/contracts/__init__.py` tem `CapabilityState`,
   `Capability` e `RuntimeCapabilities` como na seção 2.
2. Teste novo em `tests/test_capabilities.py` (ou no arquivo de
   testes que a equipe Cell indicar): detector simulado retorna o
   JSON da seção 5; `UNAVAILABLE` nunca é `ALLOW`; `REQUIRES_PERMISSION`
   vira `ASK` com o motivo.
3. `python3 tests/test_core.py -v` continua passando (9/9 na C0).
4. As duas equipes concordam com os nomes da seção 3 e com a
   tabela da seção 4 preenchida pelo PC.

## 8. O que esta proposta NÃO faz

- Não implementa o detector Android (isso é a C1.2).
- Não implementa o detector Windows.
- Não muda o PolicyEngine além da regra da seção 2.
- Não muda `packages/contracts` em nenhum outro ponto.

## 9. Decisão pedida

- [ ] Cell aprova os nomes e a regra da seção 2.
- [ ] PC preenche a seção 4 e aprova.
- [ ] Aprovado: implementar na C1.1, com a versão 0.2.
- [ ] Ajustar: listar o que mudar.
- [ ] Rejeitar: listar o motivo.
