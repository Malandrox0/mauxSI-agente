"""SEM-PC-07: harness de evals sem modelo."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from apps.desktop.evals import Scenario, builtin_scenarios, run_scenarios, _fixtures


class TestDesktopEvals(unittest.TestCase):
    def test_builtin_todos_passam(self):
        with tempfile.TemporaryDirectory() as base:
            workspace = os.path.join(base, "workspace")
            os.makedirs(workspace)
            _fixtures(workspace)
            relatorio = run_scenarios(
                builtin_scenarios(workspace),
                workspace=workspace,
                audit_path=os.path.join(base, "audit", "audit.jsonl"),
            )
            self.assertTrue(relatorio["ok"], relatorio)
            self.assertEqual(relatorio["failed"], 0)
            self.assertTrue(relatorio["audit"]["ok"])

    def test_cenario_com_expectativa_errada_falha(self):
        with tempfile.TemporaryDirectory() as base:
            workspace = os.path.join(base, "workspace")
            os.makedirs(workspace)
            cenario = Scenario(
                "desconhecida deveria passar",
                "nao_existe",
                {},
                True,
            )
            relatorio = run_scenarios(
                [cenario],
                workspace=workspace,
                audit_path=os.path.join(base, "audit", "audit.jsonl"),
            )
            self.assertFalse(relatorio["ok"])
            self.assertEqual(relatorio["failed"], 1)
            self.assertIn("ok esperado=True", relatorio["scenarios"][0]["failures"][0])

    def test_cli_json(self):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [sys.executable, "-m", "apps.desktop.evals", "--json"],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        dados = json.loads(proc.stdout)
        self.assertTrue(dados["ok"])
        self.assertGreaterEqual(dados["passed"], 7)


if __name__ == "__main__":
    unittest.main(verbosity=2)
