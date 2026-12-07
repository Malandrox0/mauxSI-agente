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
from security import (
    AuditUnavailableError,
    current_platform,
    platform_reason,
    sanitize_arguments,
)
from tools import (
    RegisteredTool,
    RegistryIntegrityError,
    verify_registered_tool,
)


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

    def __init__(
        self,
        registry,
        policy,
        approver=None,
        sink=None,
        *,
        require_audit: bool = False,
    ):
        self.registry, self.policy = registry, policy
        # Padrao: nega. Somente o valor booleano True aprova.
        self.approver = approver or (lambda spec, call: False)
        self._events = []
        self._sink = sink
        self.audit_failed = False
        self.require_audit = bool(require_audit)
        if self.require_audit and self._sink is None:
            raise AuditUnavailableError(
                "auditoria persistente obrigatoria, mas nenhum sink foi fornecido"
            )

    @property
    def events(self):
        """Diagnostico em memoria; a auditoria oficial e o sink persistente."""
        return tuple(self._events)

    def _emit(self, tipo: str, **payload) -> bool:
        evento = Event(tipo, payload)
        self._events.append(evento)
        if not self._sink:
            return True
        try:
            append = getattr(self._sink, "append", None)
            if callable(append):
                append(evento)
            else:
                self._sink(evento)
            return True
        except Exception as exc:
            self.audit_failed = True
            # Registro em memoria independe do sink externo.
            self._events.append(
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

    def _resolve(self, name: str):
        """Obtem o snapshot confiavel ou falha fechado.

        O registry precisa expor ``resolve``; um registry antigo, ausente ou
        adulterado nao pode ser usado como fonte de metadados.
        """
        resolver = getattr(self.registry, "resolve", None)
        if not callable(resolver):
            raise RegistryIntegrityError(
                "registry não oferece resolve confiável"
            )
        registro = resolver(name)
        if registro is None:
            return None
        if not isinstance(registro, RegisteredTool):
            raise RegistryIntegrityError("snapshot de registro inválido")
        # Nao confia nem no registry: valida manifesto, metadados e fingerprint.
        verify_registered_tool(registro)
        return registro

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
            registro = self._resolve(call.tool)
        except Exception as exc:
            motivo = f"registro inválido: {type(exc).__name__}"
            self._emit("tool.failed", call_id=call.call_id, error=motivo)
            return self._deny(call.call_id, motivo)
        if registro is None:
            self._emit("tool.failed", call_id=call.call_id, error="desconhecida")
            return ToolResult(
                call.call_id, False, error=f"ferramenta desconhecida: {call.tool}"
            )

        # Copia independente para politica/auditoria. O risco e as plataformas
        # efetivos vem do snapshot revisado, nunca de metadados do chamador.
        spec = registro.to_spec()
        if not isinstance(spec, ToolSpec):
            return self._deny(call.call_id, "spec de ferramenta inválida")
        if not callable(registro.fn):
            return self._deny(call.call_id, "implementação da ferramenta inválida")
        if not isinstance(registro.risk, Risk):
            motivo = f"risco inválido: {type(registro.risk).__name__}"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        motivo_plataforma = platform_reason(registro)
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

        # A politica recebe uma copia independente. Assim, nem a politica nem
        # o aprovador podem alterar os argumentos que serao executados.
        try:
            argumentos_politica, motivo_copia = sanitize_arguments(argumentos)
        except Exception as exc:
            argumentos_politica = None
            motivo_copia = f"falha ao copiar argumentos para a política: {type(exc).__name__}"
        if motivo_copia or argumentos_politica is None:
            motivo = motivo_copia or "argumentos canônicos inválidos"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)
        try:
            chamada_politica = replace(call, args=argumentos_politica)
        except Exception as exc:
            motivo = f"falha ao preparar chamada da política: {type(exc).__name__}"
            self._emit(
                "policy.decided",
                **self._decision_payload(
                    spec, call, Decision.DENY.value, motivo
                ),
            )
            return self._deny(call.call_id, motivo)

        try:
            politica = self.policy.evaluate(spec, chamada_politica)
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
                argumentos_aprovador, motivo_aprovador = sanitize_arguments(
                    argumentos
                )
            except Exception as exc:
                argumentos_aprovador = None
                motivo_aprovador = (
                    "falha ao preparar argumentos para aprovação: "
                    f"{type(exc).__name__}"
                )
            if motivo_aprovador or argumentos_aprovador is None:
                motivo = motivo_aprovador or "argumentos de aprovação inválidos"
                self._emit("tool.failed", call_id=call.call_id, error=motivo)
                return self._deny(call.call_id, motivo)
            try:
                chamada_aprovador = replace(call, args=argumentos_aprovador)
            except Exception as exc:
                motivo = (
                    "falha ao preparar chamada de aprovação: "
                    f"{type(exc).__name__}"
                )
                self._emit("tool.failed", call_id=call.call_id, error=motivo)
                return self._deny(call.call_id, motivo)
            try:
                aprovado = self.approver(spec, chamada_aprovador)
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

        # Revalida o registro imediatamente antes da execucao. Se o manifesto,
        # o snapshot ou a funcao mudarem apos a autorizacao, nega sem chamar.
        try:
            atual = self._resolve(call.tool)
        except Exception as exc:
            motivo = f"registro alterado após autorização: {type(exc).__name__}"
            self._emit("tool.failed", call_id=call.call_id, error=motivo)
            return self._deny(call.call_id, motivo)
        if (
            atual is None
            or atual.fingerprint != registro.fingerprint
            or atual.fn is not registro.fn
            or atual.risk != registro.risk
            or tuple(atual.platforms) != tuple(registro.platforms)
        ):
            motivo = "registro alterado após autorização"
            self._emit("tool.failed", call_id=call.call_id, error=motivo)
            return self._deny(call.call_id, motivo)

        # Ultima barreira: reconstroi os argumentos canonicos imediatamente
        # antes da execucao. Se algo externo alterou a estrutura, nega.
        try:
            argumentos_finais, motivo_final = sanitize_arguments(argumentos)
        except Exception as exc:
            argumentos_finais = None
            motivo_final = (
                "falha ao revalidar argumentos antes da execução: "
                f"{type(exc).__name__}"
            )
        if motivo_final or argumentos_finais is None:
            motivo = motivo_final or "argumentos finais inválidos"
            self._emit("tool.failed", call_id=call.call_id, error=motivo)
            return self._deny(call.call_id, motivo)
        argumentos = argumentos_finais

        try:
            saida = registro.fn(**argumentos)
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
