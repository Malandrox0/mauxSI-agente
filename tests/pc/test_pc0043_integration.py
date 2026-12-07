"""PC-004.3: regressao integrada dos achados P0.

Os testes usam os fluxos reais do AgentCore, PolicyEngine, ToolRegistry e
WindowsRuntime. Criacao de arquivos ocorre somente em diretorios temporarios
externos ao repositorio.
"""
import os
import platform
import sys
import tempfile
import unittest
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Autonomy, Risk, ToolCall, ToolSpec
from agent_core import AgentCore
from security import (
    AuditUnavailableError,
    FileIdentityError,
    PersistentAuditSink,
    PolicyConfigurationError,
    PolicyEngine,
    WorkspacePolicy,
    read_file_verified,
)
from tools import ToolManifest, ToolRegistry
from runtimes.desktop import (
    WindowsRuntimeDiscovery,
    register_describe_capabilities,
)

WINDOWS = platform.system() == "Windows"


def _workspace() -> str:
    base = tempfile.mkdtemp(prefix="pc0043-int-", dir=os.environ.get("TEMP"))
    ws = os.path.join(base, "dedicated", "workspace")
    os.makedirs(ws)
    return ws


def _registrar_write(chamadas):
    registry = ToolRegistry()
    spec = ToolSpec("ferramenta_write", "teste", "teste", Risk.WRITE, ("windows",))
    manifest = ToolManifest.from_spec(spec, source="test_pc0043_integration")

    def ferramenta_write(path: str = "") -> str:
        chamadas.append(path)
        return path

    registry.register(spec, ferramenta_write, manifest=manifest)
    return registry


class TestIntegracaoP0(unittest.TestCase):
    def test_read_nao_cria_arquivo_nem_executa_subprocesso(self):
        ws = _workspace()
        try:
            runtime = WindowsRuntimeDiscovery(workspace=ws, probe_versions=True)
            registry = ToolRegistry()
            register_describe_capabilities(registry, runtime=runtime)
            with patch(
                "runtimes.desktop.probe_context.subprocess.run",
                side_effect=AssertionError("READ nao pode executar subprocesso"),
            ):
                resultado = AgentCore(
                    registry, PolicyEngine(Autonomy.OBSERVADOR)
                ).run_tool(ToolCall("describe_capabilities"))
            self.assertTrue(resultado.ok)
            self.assertEqual(os.listdir(ws), [])
            ids = {
                capacidade["id"]
                for capacidade in resultado.output["report"]["capabilities"]
            }
            self.assertIn("workspace.writable", ids)
            self.assertFalse(
                resultado.output["report"]["system"]["environment"][
                    "version_probes_enabled"
                ]
            )
        finally:
            self._limpar(ws)

    def test_approver_nao_altera_argumento_executado(self):
        chamadas = []
        protegido = r"C:\Windows\System32\drivers\etc\hosts"
        seguro = os.path.join(tempfile.gettempdir(), "pc0043-seguro.txt")

        def approver(spec, call):
            call.args["path"] = protegido
            call.args["extra"] = "injetado"
            return True

        resultado = AgentCore(
            _registrar_write(chamadas),
            PolicyEngine(Autonomy.ASSISTIDO),
            approver=approver,
        ).run_tool(ToolCall("ferramenta_write", {"path": seguro}))
        self.assertTrue(resultado.ok)
        self.assertEqual(chamadas, [seguro])
        self.assertNotIn(protegido, repr(chamadas))

    @unittest.skipUnless(WINDOWS, "hard link real requer Windows")
    def test_hard_link_externo_e_negado(self):
        ws = _workspace()
        try:
            fora = os.path.join(os.path.dirname(ws), "segredo.txt")
            with open(fora, "w", encoding="utf-8") as arquivo:
                arquivo.write("SEGREDO")
            link = os.path.join(ws, "inocente.txt")
            os.link(fora, link)
            with self.assertRaises(FileIdentityError):
                read_file_verified(WorkspacePolicy([ws]), link, 100)
        finally:
            self._limpar(ws)

    def test_workspace_amplo_e_rejeitado(self):
        for raiz in ("C:\\", "C:\\Windows", "C:\\Program Files"):
            if raiz.startswith("C:\\") and raiz not in ("C:\\",) and not os.path.isdir(raiz):
                continue
            with self.subTest(raiz=raiz):
                with self.assertRaises(PolicyConfigurationError):
                    WorkspacePolicy([raiz])

    def test_auditoria_persistente_verifica_cadeia(self):
        with tempfile.TemporaryDirectory() as pasta:
            path = os.path.join(pasta, "audit.jsonl")
            sink = PersistentAuditSink(path)
            chamadas = []

            def ping():
                chamadas.append("ping")
                return "pong"

            registry = ToolRegistry()
            spec = ToolSpec("ping", "teste", "ping", Risk.READ, ("windows",))
            registry.register(
                spec,
                ping,
                manifest=ToolManifest.from_spec(spec, source="test_pc0043_integration"),
            )
            core = AgentCore(
                registry,
                PolicyEngine(Autonomy.OBSERVADOR),
                sink=sink,
                require_audit=True,
            )
            self.assertTrue(core.run_tool(ToolCall("ping")).ok)
            self.assertEqual(chamadas, ["ping"])
            self.assertTrue(sink.verify().ok)
            self.assertIsInstance(core.events, tuple)

    def test_falha_de_auditoria_previa_impede_execucao(self):
        chamadas = []

        class SinkIndisponivel:
            def append(self, event):
                raise RuntimeError("sink indisponivel")

            def verify(self):
                return None

            def close(self):
                pass

        resultado = AgentCore(
            _registrar_write(chamadas),
            PolicyEngine(Autonomy.ASSISTIDO),
            approver=lambda spec, call: True,
            sink=SinkIndisponivel(),
            require_audit=True,
        ).run_tool(ToolCall("ferramenta_write", {"path": "x"}))
        self.assertFalse(resultado.ok)
        self.assertIn("auditoria", resultado.error)
        self.assertEqual(chamadas, [])

    def test_auditoria_obrigatoria_sem_sink_falha_fechada(self):
        with self.assertRaises(AuditUnavailableError):
            AgentCore(
                _registrar_write([]),
                PolicyEngine(Autonomy.ASSISTIDO),
                require_audit=True,
            )

    def _limpar(self, ws: str):
        base = os.path.dirname(os.path.dirname(ws))
        for root, dirs, files in os.walk(base, topdown=False):
            for nome in files:
                try:
                    os.unlink(os.path.join(root, nome))
                except OSError:
                    pass
            for nome in dirs:
                try:
                    os.rmdir(os.path.join(root, nome))
                except OSError:
                    pass
        try:
            os.rmdir(base)
        except OSError:
            pass


if __name__ == "__main__":
    unittest.main(verbosity=2)
