"""Policy Engine: independente do modelo, valida a operação real."""
from contracts import Autonomy, Risk, Decision, PolicyDecision, ToolSpec, ToolCall

# Segurança obrigatória: vale mesmo na autonomia Total.
BLOCKED_PREFIXES = ("/data/app", "/data/data", "/system", "C:\\Windows\\System32")

# Nível -> {risco: decisão}
_MATRIX = {
    Autonomy.OBSERVADOR: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.DENY, Risk.EXECUTE: Decision.DENY, Risk.DESTRUCTIVE: Decision.DENY},
    Autonomy.ASSISTIDO: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ASK, Risk.EXECUTE: Decision.ASK, Risk.DESTRUCTIVE: Decision.ASK},
    Autonomy.OPERACIONAL: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ALLOW, Risk.EXECUTE: Decision.ASK, Risk.DESTRUCTIVE: Decision.ASK},
    Autonomy.AVANCADO: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ALLOW, Risk.EXECUTE: Decision.ALLOW, Risk.DESTRUCTIVE: Decision.ASK},
    Autonomy.TOTAL: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ALLOW, Risk.EXECUTE: Decision.ALLOW, Risk.DESTRUCTIVE: Decision.ALLOW},
}

class PolicyEngine:
    def __init__(self, level=Autonomy.ASSISTIDO, custom=None):
        self.level = level
        self.custom = custom or {}  # categoria -> Decision (modo Personalizado)

    def evaluate(self, spec: ToolSpec, call: ToolCall) -> PolicyDecision:
        path = str(call.args.get("path", ""))
        if path.startswith(BLOCKED_PREFIXES):
            return PolicyDecision(Decision.DENY, f"caminho protegido: {path}")
        if self.level == Autonomy.PERSONALIZADO:
            d = self.custom.get(spec.category, Decision.DENY)
            return PolicyDecision(d, f"personalizado/{spec.category}")
        d = _MATRIX[self.level][spec.risk]
        return PolicyDecision(d, f"{self.level.name}/{spec.risk.name}")
