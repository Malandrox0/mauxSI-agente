from contracts import ToolCall, ToolResult, Event, Decision

class AgentCore:
    """Valida cada chamada de ferramenta pelo Policy Engine antes de executar."""
    def __init__(self, registry, policy, approver=None, sink=None):
        self.registry, self.policy = registry, policy
        self.approver = approver or (lambda spec, call: False)  # padrão: nega
        self.events = []
        self._sink = sink
    def _emit(self, type, **payload):
        e = Event(type, payload)
        self.events.append(e)
        if self._sink: self._sink(e)
    def run_tool(self, call: ToolCall) -> ToolResult:
        self._emit("tool.requested", tool=call.tool, call_id=call.call_id)
        found = self.registry.get(call.tool)
        if not found:
            self._emit("tool.failed", call_id=call.call_id, error="desconhecida")
            return ToolResult(call.call_id, False, error=f"ferramenta desconhecida: {call.tool}")
        spec, fn = found
        pd = self.policy.evaluate(spec, call)
        if pd.decision == Decision.ASK:
            self._emit("permission.asked", call_id=call.call_id, reason=pd.reason)
            allowed = self.approver(spec, call)
            pd.decision = Decision.ALLOW if allowed else Decision.DENY
            pd.reason += " (usuário " + ("aprovou)" if allowed else "negou)")
        if pd.decision == Decision.DENY:
            self._emit("tool.denied", call_id=call.call_id, reason=pd.reason)
            return ToolResult(call.call_id, False, error=f"negado: {pd.reason}")
        try:
            out = fn(**call.args)
        except Exception as ex:
            self._emit("tool.failed", call_id=call.call_id, error=str(ex))
            return ToolResult(call.call_id, False, error=str(ex))
        self._emit("tool.completed", call_id=call.call_id)
        return ToolResult(call.call_id, True, output=out)
