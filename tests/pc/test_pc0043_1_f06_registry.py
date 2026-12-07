"""PC-004.3.1 F06: consulta publica do registry nao entrega callable."""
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


def _registry(chamadas):
    registry = ToolRegistry()
    spec = ToolSpec("consulta", "teste", "teste", Risk.READ, ("windows",))
    manifest = ToolManifest.from_spec(spec, source="test_pc0043_1_f06")

    def consulta():
        chamadas.append("consulta")
        return "ok"

    registry.register(spec, consulta, manifest=manifest)
    return registry


class TestRegistroSemCallablePublico(unittest.TestCase):
    def test_get_nao_existe(self):
        registry = _registry([])
        self.assertFalse(hasattr(registry, "get"))

    def test_get_spec_devolve_somente_metadados(self):
        registry = _registry([])
        spec = registry.get_spec("consulta")
        self.assertIsInstance(spec, ToolSpec)
        self.assertEqual(spec.name, "consulta")
        self.assertFalse(hasattr(spec, "fn"))
        self.assertIsNone(registry.get_spec("inexistente"))

    def test_list_e_manifest_nao_expoem_callable(self):
        registry = _registry([])
        for spec in registry.list():
            self.assertIsInstance(spec, ToolSpec)
            self.assertFalse(hasattr(spec, "fn"))
        manifesto = registry.manifest("consulta")
        self.assertIsNotNone(manifesto)
        self.assertFalse(hasattr(manifesto, "fn"))

    def test_get_spec_devolve_copia_independente(self):
        registry = _registry([])
        primeira = registry.get_spec("consulta")
        primeira.description = "alterado externamente"
        segunda = registry.get_spec("consulta")
        self.assertNotEqual(segunda.description, "alterado externamente")

    def test_agent_core_continua_executando_pela_fronteira(self):
        chamadas = []
        core = AgentCore(_registry(chamadas), PolicyEngine(Autonomy.OBSERVADOR))
        resultado = core.run_tool(ToolCall("consulta"))
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.output, "ok")
        self.assertEqual(chamadas, ["consulta"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
