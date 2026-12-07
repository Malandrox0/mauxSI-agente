"""PC-004.3.1: regressao integrada do fechamento das pendencias."""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from io import StringIO
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Autonomy, Event, Risk, ToolCall
from agent_core import AgentCore
from security import AuditIntegrityError, PersistentAuditSink, PolicyEngine
from tools import ToolRegistry
from runtimes.desktop import register_describe_capabilities
from runtimes.desktop.cli import main as cli_main


class RuntimeAtivoSemPassivo:
    def __init__(self):
        self.discover_calls = 0

    def discover(self):
        self.discover_calls += 1
        raise AssertionError("descoberta ativa nao pode executar")


class TestFechamentoIntegrado(unittest.TestCase):
    def test_read_nao_usa_fallback_ativo_e_registry_nao_expoe_callable(self):
        runtime = RuntimeAtivoSemPassivo()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)

        self.assertFalse(hasattr(registry, "get"))
        spec = registry.get_spec("describe_capabilities")
        self.assertEqual(spec.risk, Risk.READ)
        self.assertFalse(hasattr(spec, "fn"))

        resultado = AgentCore(
            registry, PolicyEngine(Autonomy.OBSERVADOR)
        ).run_tool(ToolCall("describe_capabilities"))
        self.assertFalse(resultado.ok)
        self.assertIn("discover_passive", resultado.error)
        self.assertEqual(runtime.discover_calls, 0)

    def test_cli_nao_executa_path_adulterado(self):
        with tempfile.TemporaryDirectory() as temporario:
            marcador = os.path.join(temporario, "executou.txt")
            falso = os.path.join(temporario, "git.cmd")
            with open(falso, "w", encoding="utf-8") as arquivo:
                arquivo.write(
                    "@echo off\r\n"
                    f'echo executado > "{marcador}"\r\n'
                )
            workspace = os.path.join(temporario, "workspace")
            os.makedirs(workspace)
            saida = StringIO()
            with patch.dict(os.environ, {"PATH": temporario}, clear=False):
                with redirect_stdout(saida):
                    codigo = cli_main(
                        ["--workspace", workspace, "--format", "json"]
                    )
            self.assertEqual(codigo, 0)
            self.assertFalse(os.path.exists(marcador))
            self.assertFalse(
                json.loads(saida.getvalue())["system"]["environment"][
                    "version_probes_enabled"
                ]
            )

    def test_cadeia_corrompida_impede_nova_sessao(self):
        with tempfile.TemporaryDirectory() as pasta:
            path = os.path.join(pasta, "audit.jsonl")
            sink = PersistentAuditSink(path)
            sink.append(Event("tool.test", {"n": 1}))
            sink.close()

            with open(path, "r", encoding="utf-8") as arquivo:
                conteudo = arquivo.read()
            with open(path, "w", encoding="utf-8", newline="\n") as arquivo:
                arquivo.write(conteudo.replace('"tool.test"', '"adulterado"'))

            with self.assertRaises(AuditIntegrityError):
                PersistentAuditSink(path)


if __name__ == "__main__":
    unittest.main(verbosity=2)
