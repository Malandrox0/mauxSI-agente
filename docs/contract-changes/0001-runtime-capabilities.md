# Pedido de Mudança de Contrato 0001 — `RuntimeCapabilities`

**Status:** 🟡 PROPOSTO — aguardando acordo da equipe PC
**Autor:** equipe Cell
**Data:** 07/12/2026
**Contrato afetado:** `packages/contracts/__init__.py`
**Versão:** `SCHEMA_VERSION` 0.1 → **0.2**

---

## 1. Motivo

A Fase C1 tem um objetivo específico: **o runtime saber o que PODE e o que NÃO PODE fazer**, e dizer isso com clareza ("recurso X indisponível; requisito Y"). Hoje não existe contrato para isso — cada lado inventaria o seu e o app não teria como mostrar o estado real.

O problema é dos dois lados: no Android há restrições que só existem lá (Termux, Shizuku, acessibilidade, root); no Windows há outras (PowerShell, automação de UI, processos). **O formato do relatório precisa ser o mesmo**, senão a interface e o Model Router divergem.

## 2. Mudança proposta (aditiva)

Acrescentar ao módulo de contratos, sem alterar nenhum tipo existente:

```python
class CapabilityState(str, Enum):
    AVAILABLE = "available"                    # funciona agora, sem pedir nada
    UNAVAILABLE = "unavailable"                # não existe neste dispositivo
    REQUIRES_PERMISSION = "requires_permission"  # existe, mas precisa de consentimento

@dataclass
class Capability:
    name: str                     # ex.: "fs.read", "shell.exec", "shizuku"
    state: CapabilityState
    reason: str = ""              # obrigatório quando não é AVAILABLE
    details: dict = field(default_factory=dict)  # dados específicos da plataforma

@dataclass
class RuntimeCapabilities:
    platform: str                 # "android" | "windows" | "linux"
    runtime_version: str
    capabilities: dict            # name -> Capability
    generated_at: float = field(default_factory=time.time)
    device: dict = field(default_factory=dict)   # modelo, Android/Windows, arquitetura
    schema: str = SCHEMA_VERSION

    def get(self, name: str) -> Capability: ...
    def to_dict(self) -> dict: ...   # JSON estável, para o app e para o router
```

### Lista inicial de nomes (namespaced, sem ambiguidade)

| Domínio | Nomes |
|---|---|
| Arquivos | `fs.read`, `fs.write`, `fs.delete`, `fs.search` |
| Execução | `shell.exec` |
| Rede | `net.http` |
| Android | `termux.api`, `storage.shared`, `accessibility`, `screen.capture`, `shizuku`, `root` |
| Voz | `voice.stt`, `voice.tts` |
| Modelos | `model.local`, `model.cloud` |

Regra: nome novo entra por mudança de contrato (esta lista é a semente, não um teto).

### Regras de uso

1. **Nunca presumir.** Ausência de uma capacidade na lista = `unknown` para quem consome; não é `AVAILABLE`.
2. **Motivo obrigatório** quando o estado não é `AVAILABLE` (ex.: `"requisito: permissão de acessibilidade"`).
3. **`details` é específico da plataforma** e não pode quebrar o consumidor: só leitura, nunca obrigatório.
4. **A capacidade descreve o ambiente, não o nível de autonomia.** O Policy Engine continua decidindo `allow/ask/deny` por ação; a capacidade só responde "existe?" e "precisa de quê?".

## 3. Exemplo de saída (Android, aparelho de teste)

```json
{
  "platform": "android",
  "runtime_version": "0.0.1",
  "schema": "0.2",
  "device": { "model": "22111317G", "os": "Android 14", "abi": "arm64-v8a" },
  "capabilities": {
    "fs.read":  { "name": "fs.read",  "state": "available", "reason": "" },
    "fs.write": { "name": "fs.write", "state": "available", "reason": "" },
    "shell.exec": { "name": "shell.exec", "state": "requires_permission",
                    "reason": "requisito: Termux instalado e comando autorizado" },
    "shizuku": { "name": "shizuku", "state": "unavailable",
                 "reason": "requisito: app Shizuku instalado e rodando" },
    "root": { "name": "root", "state": "unavailable",
              "reason": "requisito: acesso root autorizado" }
  }
}
```

## 4. Impacto nos dois lados

| Lado | Trabalho |
|---|---|
| **Cell** | Detector Android (C1.2): Termux, `termux-setup-storage`, Termux:API, root, Shizuku, acessibilidade; mensagens claras (C1.3). |
| **PC** | Implementar o mesmo `RuntimeCapabilities` para Windows (PowerShell, processos, automação de UI). Mesmo formato → mesma tela. |
| **Compartilhado** | `SCHEMA_VERSION` sobe para `0.2`; `Event.schema` passa a sair como `0.2`. |

## 5. Compatibilidade

- **Aditivo:** nenhum tipo existente muda de forma ou de semântica.
- Consumidores de `0.1` continuam funcionando; o campo novo só é lido por quem o conhece.
- O bump de `SCHEMA_VERSION` é o sinal para os dois lados atualizarem juntos.

## 6. Critérios de aceitação (C1)

- Relatório JSON válido gerado **no aparelho real**, sem presumir acesso a `/data/app` ou dados de outros apps.
- Teste unitário no repositório cobrindo: `AVAILABLE`, `UNAVAILABLE`, `REQUIRES_PERMISSION` e `to_dict()` estável.
- Capacidade inexistente **não aparece** como `available` em nenhum caminho de código.

## 7. Como aprovar

- [ ] Equipe PC revisa e concorda com os nomes e com o bump para `0.2`.
- [ ] Aplicar o código em `packages/contracts/__init__.py` + teste.
- [ ] Atualizar `docs/cell` e `docs/pc` no mesmo PR.

> Sem o "ok" da equipe PC, o Cell **não** implementa o detector de capacidades no formato definitivo — no máximo um protótipo local descartável.
