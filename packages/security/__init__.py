"""Policy Engine: independente do modelo, valida a operação real."""
import os
from contracts import Autonomy, Risk, Decision, PolicyDecision, ToolSpec, ToolCall

# Segurança obrigatória: vale mesmo na autonomia Total.
BLOCKED_PREFIXES = ("/data/app", "/data/data", "/data/user", "/system", "C:\\Windows\\System32")


def _norm(path: str) -> str:
    """Absoluto, sem symlinks e com separador '/', para comparar prefixos com segurança."""
    p = os.path.expanduser(str(path or ""))
    try:
        p = os.path.realpath(p)
    except OSError:
        p = os.path.abspath(p)
    return os.path.normcase(p).replace("\\", "/")


def _own_roots() -> tuple:
    """Pastas do próprio agente que podem ficar dentro de áreas bloqueadas.

    No Android/Termux o HOME e o TMPDIR vivem em /data/data/com.termux/...,
    o mesmo prefixo usado para bloqueá-los. Sem esta exceção o agente não
    consegue ler nem o próprio workspace no celular.
    """
    roots = []
    for var in ("HOME", "TMPDIR", "PREFIX"):
        value = os.environ.get(var)
        if value:
            roots.append(_norm(value).rstrip("/"))
    return tuple(r for r in roots if r)


def is_protected(path: str) -> bool:
    """True se o caminho é protegido (dados de outros apps, sistema...)."""
    if not path:
        return False
    p = _norm(path)
    for root in _own_roots():
        if p == root or p.startswith(root + "/"):
            return False
    for blocked in BLOCKED_PREFIXES:
        b = _norm(blocked).rstrip("/")
        if p == b or p.startswith(b + "/"):
            return True
    return False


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
        if is_protected(path):
            return PolicyDecision(Decision.DENY, f"caminho protegido: {path}")
        if self.level == Autonomy.PERSONALIZADO:
            d = self.custom.get(spec.category, Decision.DENY)
            return PolicyDecision(d, f"personalizado/{spec.category}")
        d = _MATRIX[self.level][spec.risk]
        return PolicyDecision(d, f"{self.level.name}/{spec.risk.name}")
