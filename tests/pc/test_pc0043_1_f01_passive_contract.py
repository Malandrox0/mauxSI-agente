"""PC-004.3.1 F01: ferramenta READ exige contrato passivo explicito.

Nao ha fallback para ``discover()``. Um runtime sem ``discover_passive()`` deve
falhar fechado, e o metodo ativo nunca pode ser chamado pelo adaptador READ.
"""
import os
import sys
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Autonomy, ToolCall
from agent_core import AgentCore
from security import PolicyEngine
from tools import ToolRegistry
from runtimes.desktop import register_describe_capabilities
from runtimes.desktop.integration import CapabilityReportProvider

SENTINELA = object()


class RuntimeSemContratoPassivo:
    def __init__(self):
        self.discover_calls = 0

    def discover(self):
        self.discover_calls += 1
        raise AssertionError("discover() ativo nao pode ser chamado por READ")


class RuntimeComContratoPassivo:
    def __init__(self):
        self.passive_calls = 0
        self.discover_calls = 0

    def discover(self):
        self.discover_calls += 1
        raise AssertionError("discover() ativo nao pode ser chamado por READ")

    def discover_passive(self):
        self.passive_calls += 1
        return SENTINELA


class TestContratoPassivo(unittest.TestCase):
    def test_runtime_sem_discover_passive_falha_fechado(self):
        runtime = RuntimeSemContratoPassivo()
        provider = CapabilityReportProvider(runtime=runtime)
        with self.assertRaises(TypeError):
            provider.get_report()
        self.assertEqual(runtime.discover_calls, 0)

    def test_runtime_com_discover_passive_e_usado(self):
        runtime = RuntimeComContratoPassivo()
        provider = CapabilityReportProvider(runtime=runtime)
        self.assertIs(provider.get_report(), SENTINELA)
        self.assertIs(provider.get_report(), SENTINELA)
        self.assertEqual(runtime.passive_calls, 1)
        self.assertEqual(runtime.discover_calls, 0)

    def test_relatorio_preexistente_dispensa_runtime(self):
        runtime = RuntimeSemContratoPassivo()
        provider = CapabilityReportProvider(report=SENTINELA, runtime=runtime)
        self.assertIs(provider.get_report(), SENTINELA)
        self.assertEqual(runtime.discover_calls, 0)

    def test_ferramenta_read_nao_executa_metodo_ativo(self):
        runtime = RuntimeSemContratoPassivo()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        resultado = AgentCore(
            registry, PolicyEngine(Autonomy.OBSERVADOR)
        ).run_tool(ToolCall("describe_capabilities"))
        self.assertFalse(resultado.ok)
        self.assertIn("discover_passive", resultado.error)
        self.assertEqual(runtime.discover_calls, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
