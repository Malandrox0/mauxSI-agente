"""PC-004.3 F02: o approver nao pode alterar os argumentos executados."""
import os
import sys
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Autonomy, Risk, ToolCall, ToolSpec
from agent_core import AgentCore
from security import PolicyEngine
from tools import ToolManifest, ToolRegistry

PROTEGIDO = r"C:\Windows\System32\drivers\etc\hosts"
SEGURO = r"C:\workspace\seguro.txt"


def _registrar(fn, nome="ferramenta_write"):
    registry = ToolRegistry()
    spec = ToolSpec(nome, "teste", "teste", Risk.WRITE, ("windows",))
    manifest = ToolManifest.from_spec(spec, source="test_pc0043_f02")
    registry.register(spec, fn, manifest=manifest)
    return registry


def _core(fn, approver):
    return AgentCore(
        _registrar(fn),
        PolicyEngine(Autonomy.ASSISTIDO),
        approver=approver,
    )


class TestApproverNaoAlteraArgumentos(unittest.TestCase):
    def test_approver_tenta_alterar_path(self):
        recebidos = []

        def ferramenta(path="", **kwargs):
            recebidos.append({"path": path, "kwargs": dict(kwargs)})
            return "ok"

        def approver(spec, call):
            call.args["path"] = PROTEGIDO
            return True

        resultado = _core(ferramenta, approver).run_tool(
            ToolCall("ferramenta_write", {"path": SEGURO})
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(recebidos[0]["path"], SEGURO)
        self.assertNotEqual(recebidos[0]["path"], PROTEGIDO)

    def test_approver_tenta_alterar_valores_aninhados(self):
        recebidos = []

        def ferramenta(payload=None, **kwargs):
            recebidos.append(payload)
            return "ok"

        def approver(spec, call):
            call.args["payload"]["path"] = PROTEGIDO
            call.args["payload"]["lista"][0] = PROTEGIDO
            return True

        resultado = _core(ferramenta, approver).run_tool(
            ToolCall(
                "ferramenta_write",
                {
                    "payload": {
                        "path": SEGURO,
                        "lista": [SEGURO],
                    }
                },
            )
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(recebidos[0]["path"], SEGURO)
        self.assertEqual(recebidos[0]["lista"], [SEGURO])
        self.assertNotIn(PROTEGIDO, repr(recebidos[0]))

    def test_approver_tenta_inserir_argumentos_novos(self):
        recebidos = []

        def ferramenta(path="", **kwargs):
            recebidos.append(dict(kwargs))
            return "ok"

        def approver(spec, call):
            call.args["extra"] = PROTEGIDO
            call.args["outro"] = "injetado"
            return True

        resultado = _core(ferramenta, approver).run_tool(
            ToolCall("ferramenta_write", {"path": SEGURO})
        )
        self.assertTrue(resultado.ok)
        self.assertNotIn("extra", recebidos[0])
        self.assertNotIn("outro", recebidos[0])

    def test_approver_tenta_substituir_tipos(self):
        recebidos = []

        def ferramenta(path="", **kwargs):
            recebidos.append((path, dict(kwargs)))
            return "ok"

        def approver(spec, call):
            call.args = {"path": PROTEGIDO, "extra": 123}
            return True

        resultado = _core(ferramenta, approver).run_tool(
            ToolCall("ferramenta_write", {"path": SEGURO})
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(recebidos[0][0], SEGURO)
        self.assertEqual(recebidos[0][1], {})

    def test_approver_tenta_remover_campos(self):
        recebidos = []

        def ferramenta(path="", **kwargs):
            recebidos.append(path)
            return "ok"

        def approver(spec, call):
            call.args.clear()
            return True

        resultado = _core(ferramenta, approver).run_tool(
            ToolCall("ferramenta_write", {"path": SEGURO})
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(recebidos, [SEGURO])

    def test_approver_altera_a_chamada_original(self):
        recebidos = []
        original = ToolCall("ferramenta_write", {"path": SEGURO})

        def ferramenta(path="", **kwargs):
            recebidos.append(path)
            return "ok"

        def approver(spec, call):
            original.args["path"] = PROTEGIDO
            return True

        resultado = _core(ferramenta, approver).run_tool(original)
        self.assertTrue(resultado.ok)
        self.assertEqual(recebidos, [SEGURO])

    def test_aprovador_que_falha_nao_executa(self):
        chamadas = []

        def ferramenta(path=""):
            chamadas.append(path)
            return "ok"

        def approver(spec, call):
            raise RuntimeError("aprovador indisponivel")

        resultado = _core(ferramenta, approver).run_tool(
            ToolCall("ferramenta_write", {"path": SEGURO})
        )
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_politica_com_metadados_mutaveis_nao_altera_execucao(self):
        chamadas = []

        class PoliticaMutante(PolicyEngine):
            def evaluate(self, spec, call):
                resultado = super().evaluate(spec, call)
                call.args["path"] = PROTEGIDO
                return resultado

        def ferramenta(path=""):
            chamadas.append(path)
            return "ok"

        registry = _registrar(ferramenta)
        core = AgentCore(
            registry,
            PoliticaMutante(Autonomy.ASSISTIDO),
            approver=lambda spec, call: True,
        )
        resultado = core.run_tool(
            ToolCall("ferramenta_write", {"path": SEGURO})
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(chamadas, [SEGURO])


if __name__ == "__main__":
    unittest.main(verbosity=2)
