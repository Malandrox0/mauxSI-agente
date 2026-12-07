"""Contratos compartilhados (Cell e PC). Somente stdlib. Versão 0.1."""
from dataclasses import dataclass, field, asdict
from enum import Enum
import time, uuid

SCHEMA_VERSION = "0.1"

def _id() -> str:
    return uuid.uuid4().hex[:12]

class Autonomy(int, Enum):
    OBSERVADOR = 1
    ASSISTIDO = 2
    OPERACIONAL = 3
    AVANCADO = 4
    TOTAL = 5
    PERSONALIZADO = 6

class Risk(int, Enum):
    READ = 1
    WRITE = 2
    EXECUTE = 3
    DESTRUCTIVE = 4

class Decision(str, Enum):
    ALLOW = "allow"
    ASK = "ask"
    DENY = "deny"

class ContextMode(str, Enum):
    SHARED = "shared"      # Chat e Operar compartilham contexto
    SEPARATE = "separate"  # sessões independentes

@dataclass
class ToolSpec:
    name: str
    category: str
    description: str
    risk: Risk
    platforms: tuple = ("android", "windows", "linux")

@dataclass
class ToolCall:
    tool: str
    args: dict = field(default_factory=dict)
    task_id: str = ""
    call_id: str = field(default_factory=_id)

@dataclass
class ToolResult:
    call_id: str
    ok: bool
    output: object = None
    error: str = ""

@dataclass
class PolicyDecision:
    decision: Decision
    reason: str = ""

@dataclass
class Event:
    type: str
    payload: dict = field(default_factory=dict)
    ts: float = field(default_factory=time.time)
    id: str = field(default_factory=_id)
    schema: str = SCHEMA_VERSION
    def to_dict(self):
        return asdict(self)

@dataclass
class Session:
    kind: str  # "chat" | "operar"
    context_mode: ContextMode = ContextMode.SEPARATE
    linked_session_id: str = ""
    id: str = field(default_factory=_id)
