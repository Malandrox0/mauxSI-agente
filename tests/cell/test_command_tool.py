#!/usr/bin/env python3
"""Testes da ferramenta run_command (Fase C2.2).

Rode no PC:
    python tests/cell/test_command_tool.py
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages"))
sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

from agent_core import AgentCore  # noqa: E402
from contracts import Autonomy, Risk, ToolCall  # noqa: E402
from security import PolicyEngine  # noqa: E402
from runtime_tools import build_registry  # noqa: E402


class RunCommandTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.box = self._tmp.name
        self.registry = build_registry()

    def tearDown(self):
        self._tmp.cleanup()

    # --- helpers ---------------------------------------------------------
    def core(self, level=Autonomy.TOTAL, approver=None):
        return AgentCore(self.registry, PolicyEngine(level), approver=approver)

    def call(self, command, level=Autonomy.TOTAL, approver=None, **args):
        return self.core(level, approver).run_tool(
            ToolCall("run_command", {"command": command, **args})
        )

    def py(self, code):
        exe = sys.executable
        if os.name == "nt":
            return '"%s" -c "%s"' % (exe, code.replace('"', '\\"'))
        return "'%s' -c \"%s\"" % (exe, code.replace('"', '\\"'))

    def cwd_command(self):
        return "cd" if os.name == "nt" else "pwd"

    # --- execução básica -------------------------------------------------
    def test_echo(self):
        r = self.call("echo ola")
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.output["exit_code"], 0)
        self.assertIn("ola", r.output["stdout"])

    def test_codigo_de_saida_nao_zero(self):
        command = "exit /b 3" if os.name == "nt" else "exit 3"
        r = self.call(command)
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.output["exit_code"], 3)

    def test_stderr_separado(self):
        command = "echo erro 1>&2" if os.name == "nt" else "echo erro >&2"
        r = self.call(command)
        self.assertTrue(r.ok, r.error)
        self.assertIn("erro", r.output["stderr"])
        self.assertNotIn("erro", r.output["stdout"])

    def test_cwd_explicito(self):
        r = self.call(self.cwd_command(), cwd=self.box)
        self.assertTrue(r.ok, r.error)
        expected = os.path.normcase(os.path.abspath(self.box))
        self.assertIn(expected, os.path.normcase(r.output["stdout"]))

    def test_cwd_padrao_e_a_home(self):
        r = self.call(self.cwd_command())
        self.assertTrue(r.ok, r.error)
        home = os.environ.get("HOME") or os.path.expanduser("~") or os.getcwd()
        self.assertIn(
            os.path.normcase(os.path.abspath(home)),
            os.path.normcase(r.output["stdout"]),
        )

    def test_timeout_interrompe(self):
        r = self.call(self.py("import time; time.sleep(5)"), timeout=1)
        self.assertFalse(r.ok)
        self.assertIn("excedeu", r.error)
        self.assertIn("1 s", r.error)

    def test_limite_de_saida(self):
        r = self.call(self.py("print('x' * 100000)"), max_output_bytes=200)
        self.assertTrue(r.ok, r.error)
        self.assertTrue(r.output["truncated"])
        self.assertLessEqual(len(r.output["stdout"]), 200)

    def test_ambiente_nao_herda_token(self):
        saved = os.environ.get("GITHUB_TOKEN")
        os.environ["GITHUB_TOKEN"] = "segredo-de-teste"
        try:
            r = self.call(self.py("import os; print(os.environ.get('GITHUB_TOKEN'))"))
        finally:
            if saved is None:
                os.environ.pop("GITHUB_TOKEN", None)
            else:
                os.environ["GITHUB_TOKEN"] = saved
        self.assertTrue(r.ok, r.error)
        self.assertEqual(r.output["stdout"].strip(), "None")
        self.assertNotIn("segredo-de-teste", r.output["stdout"])

    # --- restrições ------------------------------------------------------
    def test_cwd_protegido_recusado(self):
        r = self.call("echo oi", cwd="/data/app/x")
        self.assertFalse(r.ok)
        self.assertIn("protegido", r.error)

    def test_cwd_fora_das_raizes_recusado(self):
        r = self.call("echo oi", cwd="/")
        self.assertFalse(r.ok)
        self.assertIn("fora das pastas permitidas", r.error)

    def test_comando_vazio_recusado(self):
        r = self.call("   ")
        self.assertFalse(r.ok)
        self.assertIn("não vazio", r.error)

    def test_comando_longo_recusado(self):
        r = self.call("echo " + "x" * 10000)
        self.assertFalse(r.ok)
        self.assertIn("longo demais", r.error)

    def test_timeout_acima_do_maximo_recusado(self):
        r = self.call("echo oi", timeout=301)
        self.assertFalse(r.ok)
        self.assertIn("timeout máximo", r.error)

    # --- Policy Engine ---------------------------------------------------
    def test_negado_no_observador(self):
        r = self.call("echo oi", level=Autonomy.OBSERVADOR)
        self.assertFalse(r.ok)
        self.assertIn("negado", r.error)

    def test_assistido_pede_aprovacao(self):
        core = self.core(Autonomy.ASSISTIDO, approver=lambda spec, call: True)
        r = core.run_tool(ToolCall("run_command", {"command": "echo oi"}))
        self.assertTrue(r.ok, r.error)
        self.assertIn("permission.asked", [e.type for e in core.events])

    def test_assistido_sem_aprovador_nega(self):
        r = self.call("echo oi", level=Autonomy.ASSISTIDO)
        self.assertFalse(r.ok)
        self.assertIn("negado", r.error)

    def test_risco_execute_e_registry_completo(self):
        specs = {s.name: s for s in self.registry.list()}
        self.assertEqual(specs["run_command"].risk, Risk.EXECUTE)
        self.assertIn("read_file", specs)
        self.assertIn("delete", specs)


if __name__ == "__main__":
    unittest.main()
