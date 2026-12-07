from __future__ import annotations

from dataclasses import replace
from typing import Any, Optional

from contracts import (
    Decision,
    Event,
    PolicyDecision,
    Risk,
    ToolCall,
    ToolResult,
    ToolSpec,
)
from security import current_platform, platform_reason, sanitize_arguments


def _coerce_decision(valor: Any) -> Optional[Decision]:
    if isinstance(valor, Decision):
        return valor
    if type(valor) is str:
        try:
            return Decision(valor.strip().lower())
        except ValueError:
            return None
    return None


class AgentCore:
    """Valida cada chamada de ferramenta antes de executar.

    A fronteira de execucao e fail-closed: somente ``Decision.ALLOW`` executa;
    argumentos sao saneados antes da politica; a ferramenta recebe exatamente
    a copia canonica aprovada; plataforma, risco e auditoria sao verificados.
    """

    def __init__(self, registry, policy, approver=None, sink=None):
        self.registry, self.policy = registry, policy
        # Padrao: nega. Somente o valor booleano True aprova.
        self.approver = approver or (lambda spec, call: False)
        self.events = []
        self._sink = sink
        self.audit_failed = False

    def _emit(self, tipo: str, **payload) -> bool:
        evento = Event(tipo, payload)
        self.events.append(evento)
        if not self._sink:
            return True
        try:
            self._sink(evento)
            return True
        except Exception as exc:
            self.audit_failed = True
            # Registro em memoria independe do sink externo.
            self.events.append(
                Event(
                    "audit.failed",
                    {"event": tipo, "error": type(exc).__name__},
                )
            )
            return False

    def _decision_payload(self, spec: ToolSpec, call: ToolCall, decision: str,
                          reason: str, approval: Any = None) -> dict:
        return {
            "tool": call.tool,
            "call_id": call.call_id,
            "decision": decision,
            "reason": reason or "",
            "risk": spec.risk.name if isinstance(spec.risk, Risk) else "unknown",
            "platform": current_platform(),
            "approval": approval,
        }

    def _deny(self, call_id: str, reason: str) -> ToolResult:
        motivo = reason or "política negou a execução"
        self._emit("tool.denied", call_id=call_id, reason=motivo)
        return ToolResult(call_id, False, error=f"negado: {motivo}")

    def run_tool(self, call: ToolCall) -> ToolResult:
        if not isinstance(call, ToolCall):
            return ToolResult("", False, error="negado: chamada inválida")

        if not self._emit("tool.requested", tool=call.tool, call_id=call.call_id):
            return ToolResult(
                call.call_id, False, error="negado: falha no sink de auditoria"
            )

        try:
            encontrado = self.registry.get(call.tool)
        except Exception as exc:
            self._emit(
                "tool.failed", call_id=call.call_id,
                error=f"falha no registry: {type(exc).__name__}",
            )
            return ToolResult(
                call.call_id, False,
                error=f"falha no registry: {type(exc).__name__}",
            )
        if not encontrado:
            self._emit("tool.failed", call_id=call.call_id, error="desconhecida")
            return ToolResult(
                call.call_id, False, error=f"ferramenta desconhecida: {call.tool}"
            )

        try:
            spec, fn = encontrado
        except Exception:
            return self._deny(call.call_id, "entrada de registry inválida")

        if not isinstance(spec, ToolSpec):
            return self._deny(call.call_id, "spec de ferramenta inválida")
        if not callable(fn):
            return self._deny(call.call_id, "implementação da ferramenta inválida")
        if not isinstance(spec.risk, Risk):
            motivo = f"risco inválido: {type(spec.risk).__name__}"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        motivo_plataforma = platform_reason(spec)
        if motivo_plataforma:
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo_plataforma
                ),
            )
            return self._deny(call.call_id, motivo_plataforma)

        argumentos, motivo = sanitize_arguments(call.args)
        if motivo:
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        chamada_canonica = replace(call, args=argumentos)

        try:
            politica = self.policy.evaluate(spec, chamada_canonica)
        except Exception as exc:
            motivo = f"falha no policy engine: {type(exc).__name__}"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        if not isinstance(politica, PolicyDecision):
            motivo = "decisão de política inválida"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        decisao = _coerce_decision(politica.decision)
        if decisao is None:
            motivo = "decisão de política desconhecida"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        motivo_politica = str(getattr(politica, "reason", "") or "")
        if not self._emit(
            "policy.decided",
            **self._decision_payload(
                spec, call, decisao.value, motivo_politica
            ),
        ):
            return ToolResult(
                call.call_id, False, error="negado: falha no sink de auditoria"
            )

        if decisao == Decision.ASK:
            if not self._emit(
                "permission.asked",
                call_id=call.call_id,
                reason=motivo_politica,
            ):
                return ToolResult(
                    call.call_id, False,
                    error="negado: falha no sink de auditoria",
                )
            try:
                aprovado = self.approver(spec, chamada_canonica)
            except Exception:
                aprovado = False
            aprovado = aprovado is True
            decisao = Decision.ALLOW if aprovado else Decision.DENY
            motivo_final = (
                motivo_politica + " (aprovado)"
                if aprovado
                else motivo_politica + " (aprovação negada ou indisponível)"
            )
            if not self._emit(
                "policy.resolved",
                call_id=call.call_id,
                decision=decisao.value,
                reason=motivo_final,
                approval=aprovado,
            ):
                return ToolResult(
                    call.call_id, False,
                    error="negado: falha no sink de auditoria",
                )
            motivo_politica = motivo_final

        if decisao != Decision.ALLOW:
            return self._deny(call.call_id, motivo_politica)

        try:
            saida = fn(**argumentos)
        except Exception as exc:
            self._emit("tool.failed", call_id=call.call_id, error=str(exc))
            return ToolResult(call.call_id, False, error=str(exc))

        if not self._emit("tool.completed", call_id=call.call_id):
            return ToolResult(
                call.call_id,
                False,
                output=saida,
                error="execução realizada, mas a auditoria falhou",
            )
        return ToolResult(call.call_id, True, output=saida)
