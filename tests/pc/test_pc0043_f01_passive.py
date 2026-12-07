"""PC-004.3 F01: ferramenta READ sem escrita e sem subprocessos."""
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

from contracts import Autonomy, Risk, ToolCall
from agent_core import AgentCore
from security import PolicyEngine
from tools import ToolRegistry
from runtimes.desktop import (
    WindowsRuntimeDiscovery,
    register_describe_capabilities,
)


class TestFerramentaReadPassiva(unittest.TestCase):
    def test_describe_capabilities_nao_cria_arquivo_nem_executa_subprocesso(self):
        with tempfile.TemporaryDirectory() as workspace:
            runtime = WindowsRuntimeDiscovery(
                workspace=workspace,
                probe_versions=True,
            )
            registry = ToolRegistry()
            spec = register_describe_capabilities(registry, runtime=runtime)
            self.assertEqual(spec.risk, Risk.READ)

            with patch(
                "runtimes.desktop.probe_context.subprocess.run",
                side_effect=AssertionError("READ nao pode executar subprocesso"),
            ):
                resultado = AgentCore(
                    registry, PolicyEngine(Autonomy.OBSERVADOR)
                ).run_tool(ToolCall("describe_capabilities"))

            self.assertTrue(resultado.ok)
            self.assertEqual(os.listdir(workspace), [])
            capacidades = {
                c["id"]: c["status"]
                for c in resultado.output["report"]["capabilities"]
            }
            self.assertEqual(capacidades["workspace.writable"], "available")
            self.assertFalse(
                resultado.output["report"]["system"]["environment"][
                    "version_probes_enabled"
                ]
            )

    def test_runtime_kwargs_nao_alteram_comportamento_da_ferramenta_read(self):
        registry = ToolRegistry()
        with self.assertRaises(TypeError):
            register_describe_capabilities(
                registry, probe_versions=True
            )

    def test_describe_capabilities_continua_read(self):
        registry = ToolRegistry()
        spec = register_describe_capabilities(registry)
        self.assertEqual(spec.risk, Risk.READ)
        self.assertIn("descoberta passiva", spec.description)


if __name__ == "__main__":
    unittest.main(verbosity=2)
