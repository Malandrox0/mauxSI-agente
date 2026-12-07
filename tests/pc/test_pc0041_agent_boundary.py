"""PC-004.1: regressao de A-03, A-04 e M-02 (plataforma/manifesto/auditoria)."""
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from agent_core import AgentCore
from contracts import Autonomy, Decision, Risk, ToolCall, ToolSpec
from security import PolicyEngine, current_platform
from tools import ToolManifest, ToolRegistry

PLATAFORMA = current_platform()


def _registro(spec, fn, *, manifest=None):
    registro = ToolRegistry()
    if manifest is None:
        manifest = ToolManifest.from_spec(spec)
    registro.register(spec, fn, manifest=manifest)
    return registro


def _manifest(spec, *, reviewed=True, risk=None, platforms=None, name=None):
    return ToolManifest(
        name=name if name is not None else spec.name,
        risk=risk if risk is not None else spec.risk,
        platforms=platforms if platforms is not None else spec.platforms,
        reviewed=reviewed,
        source="teste",
    )


def _core(spec, fn, *, level=Autonomy.OBSERVADOR, manifest=None, approver=None, sink=None):
    return AgentCore(
        _registro(spec, fn, manifest=manifest),
        PolicyEngine(level),
        approver=approver,
        sink=sink,
    )


class TestA03Manifesto(unittest.TestCase):
    def test_manifesto_revisado_compativel_e_aceito(self):
        spec = ToolSpec("t", "c", "", Risk.READ, platforms=("windows",))
        registro = _registro(spec, lambda: "ok", manifest=_manifest(spec))
        self.assertEqual(registro.manifest("t").name, "t")
        self.assertTrue(registro.manifest("t").reviewed)

    def test_manifesto_nao_revisado_e_rejeitado(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registro(
                spec, lambda: "ok", manifest=_manifest(spec, reviewed=False)
            )

    def test_manifesto_com_risco_incompativel_e_rejeitado(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registro(
                spec,
                lambda: "ok",
                manifest=_manifest(spec, risk=Risk.WRITE),
            )

    def test_manifesto_com_nome_incompativel_e_rejeitado(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registro(
                spec, lambda: "ok", manifest=_manifest(spec, name="outro")
            )

    def test_manifesto_com_plataforma_incompativel_e_rejeitado(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registro(
                spec,
                lambda: "ok",
                manifest=_manifest(spec, platforms=("android",)),
            )

    def test_risco_declarado_nao_e_introspectado_limitacao_documentada(self):
        """O manifesto registra revisao; nao prova o comportamento da funcao."""
        with tempfile.TemporaryDirectory() as raiz:
            alvo = os.path.join(raiz, "escrita.txt")

            def escreve(**kwargs):
                with open(alvo, "w", encoding="utf-8") as arquivo:
                    arquivo.write("escreveu apesar de Risk.READ")
                return "ok"

            spec = ToolSpec("read_que_escreve", "c", "", Risk.READ)
            core = _core(spec, escreve, manifest=_manifest(spec))
            resultado = core.run_tool(ToolCall("read_que_escreve"))
            # Limitacao conhecida: a revisao e o controle; nao ha sandbox.
            self.assertTrue(resultado.ok)
            self.assertTrue(os.path.exists(alvo))


class TestA04Plataforma(unittest.TestCase):
    def _spec(self, platforms):
        return ToolSpec("t", "c", "", Risk.READ, platforms=platforms)

    def test_plataforma_incompativel_nao_executa(self):
        incompativel = "android" if PLATAFORMA != "android" else "windows"
        spec = self._spec((incompativel,))
        chamadas = []
        core = _core(spec, lambda **kw: chamadas.append(kw) or "ok")
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertIn("incompatível", resultado.error)
        self.assertEqual(chamadas, [])
        self.assertIn(
            Decision.DENY.value,
            [e.payload.get("decision") for e in core.events if e.type == "policy.decided"],
        )

    def test_plataforma_compativel_executa(self):
        if PLATAFORMA == "unknown":
            self.skipTest("plataforma desconhecida")
        spec = self._spec((PLATAFORMA,))
        chamadas = []
        core = _core(spec, lambda **kw: chamadas.append(kw) or "ok")
        resultado = core.run_tool(ToolCall("t"))
        self.assertTrue(resultado.ok, resultado.error)
        self.assertEqual(len(chamadas), 1)

    def test_plataforma_vazia_e_rejeitada_no_registro(self):
        chamadas = []
        with self.assertRaises(ValueError):
            _core(self._spec(()), lambda **kw: chamadas.append(kw) or "ok")
        self.assertEqual(chamadas, [])

    def test_metadados_invalidos_sao_rejeitados_no_registro(self):
        for plataformas in (None, "windows", (123,), ("  ",), (None,)):
            with self.subTest(plataformas=plataformas):
                chamadas = []
                with self.assertRaises(ValueError):
                    _core(
                        self._spec(plataformas),
                        lambda **kw: chamadas.append(kw) or "ok",
                    )
                self.assertEqual(chamadas, [])

    def test_plataforma_desconhecida_e_negada(self):
        core = _core(self._spec(("windows",)), lambda: "ok")
        with patch("security.platforms.current_platform", return_value="unknown"):
            resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertIn("desconhecida", resultado.error)

    def test_wildcard_e_aceito(self):
        core = _core(self._spec(("*",)), lambda: "ok")
        resultado = core.run_tool(ToolCall("t"))
        self.assertTrue(resultado.ok, resultado.error)


class TestM02Auditoria(unittest.TestCase):
    def test_allow_registra_decisao_com_motivo(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        core = _core(spec, lambda **kw: "ok")
        resultado = core.run_tool(ToolCall("t"))
        self.assertTrue(resultado.ok)
        decididos = [e for e in core.events if e.type == "policy.decided"]
        self.assertEqual(len(decididos), 1)
        payload = decididos[0].payload
        for campo in (
            "tool", "call_id", "decision", "reason", "risk", "platform",
            "approval",
        ):
            self.assertIn(campo, payload)
        self.assertEqual(payload["decision"], Decision.ALLOW.value)
        self.assertEqual(payload["risk"], "READ")
        self.assertIsNone(payload["approval"])
        self.assertTrue(payload["reason"])

    def test_deny_registra_decisao_e_nao_executa(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        core = _core(spec, lambda **kw: chamadas.append(kw) or "ok")
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        tipos = [e.type for e in core.events]
        self.assertIn("policy.decided", tipos)
        self.assertIn("tool.denied", tipos)
        decidido = [e for e in core.events if e.type == "policy.decided"][0]
        self.assertEqual(decidido.payload["decision"], Decision.DENY.value)

    def test_ask_sem_aprovacao_registra_e_nao_executa(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            level=Autonomy.ASSISTIDO,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        tipos = [e.type for e in core.events]
        self.assertIn("policy.decided", tipos)
        self.assertIn("permission.asked", tipos)
        self.assertIn("policy.resolved", tipos)
        self.assertIn("tool.denied", tipos)
        resolvido = [e for e in core.events if e.type == "policy.resolved"][0]
        self.assertFalse(resolvido.payload["approval"])
        self.assertEqual(resolvido.payload["decision"], Decision.DENY.value)

    def test_ask_com_aprovacao_registra_e_executa(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            level=Autonomy.ASSISTIDO,
            approver=lambda spec, call: True,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertTrue(resultado.ok)
        self.assertEqual(len(chamadas), 1)
        resolvido = [e for e in core.events if e.type == "policy.resolved"][0]
        self.assertTrue(resolvido.payload["approval"])
        self.assertEqual(resolvido.payload["decision"], Decision.ALLOW.value)

    def test_aprovador_que_retorna_truthy_nao_bool_nega(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            level=Autonomy.ASSISTIDO,
            approver=lambda spec, call: "sim",
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_aprovador_que_falha_nega(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []

        def falha(spec, call):
            raise RuntimeError("aprovador indisponivel")

        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            level=Autonomy.ASSISTIDO,
            approver=falha,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_sink_que_falha_no_request_impede_execucao(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []

        def sink(evento):
            raise RuntimeError("sink indisponivel")

        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            sink=sink,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertTrue(any(e.type == "audit.failed" for e in core.events))

    def test_sink_que_falha_na_decisao_impede_execucao(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []

        def sink(evento):
            if evento.type == "policy.decided":
                raise RuntimeError("sink indisponivel")

        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            sink=sink,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertTrue(any(e.type == "audit.failed" for e in core.events))

    def test_sink_que_falha_no_completed_sinaliza_falha(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []

        def sink(evento):
            if evento.type == "tool.completed":
                raise RuntimeError("sink indisponivel")

        core = _core(
            spec,
            lambda **kw: chamadas.append(kw) or "ok",
            sink=sink,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(len(chamadas), 1)
        self.assertIn("auditoria falhou", resultado.error)
        self.assertTrue(any(e.type == "audit.failed" for e in core.events))

    def test_eventos_nao_expoem_argumentos_completos(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        core = _core(spec, lambda **kw: "ok")
        core.run_tool(ToolCall("t", {"segredo": "nao-deve-aparecer"}))
        serializado = repr([e.to_dict() for e in core.events])
        self.assertNotIn("nao-deve-aparecer", serializado)

    def test_ferramenta_desconhecida_registra_falha(self):
        core = _core(ToolSpec("t", "c", "", Risk.READ), lambda: "ok")
        resultado = core.run_tool(ToolCall("nao-existe"))
        self.assertFalse(resultado.ok)
        self.assertIn("tool.failed", [e.type for e in core.events])


if __name__ == "__main__":
    unittest.main(verbosity=2)
