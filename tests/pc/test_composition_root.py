"""A-02: composition root do desktop com auditoria obrigatoria e fail-closed."""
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

from contracts import Autonomy, Event, ToolSpec
from security import (
    AuditIntegrityError,
    AuditVerification,
    PersistentAuditSink,
    PolicyConfigurationError,
)
from apps.desktop import DesktopConfig, build_desktop_application
from apps.desktop.__main__ import main as app_main
from apps.desktop.composition import default_audit_path


class TestCompositionRoot(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.workspace = os.path.join(self.base, "workspace")
        os.makedirs(self.workspace)
        self.audit = os.path.join(self.base, "audit", "audit.jsonl")
        self.config = DesktopConfig(
            workspace=self.workspace, audit_path=self.audit
        )
        self._apps = []

    def tearDown(self):
        for app in self._apps:
            try:
                app.close()
            except Exception:
                pass
        self._dir.cleanup()

    def _app(self, **kwargs):
        app = build_desktop_application(self.config, **kwargs)
        self._apps.append(app)
        return app

    def test_lista_somente_metadados_read(self):
        app = self._app()
        specs = app.list_tools()
        self.assertEqual(
            {spec.name for spec in specs},
            {"describe_capabilities", "read_file", "list_dir", "search_text"},
        )
        for spec in specs:
            self.assertIsInstance(spec, ToolSpec)
            self.assertEqual(spec.risk.name, "READ")
            self.assertFalse(hasattr(spec, "fn"))

    def test_describe_capabilities_passa_pelo_agente_e_audita(self):
        app = self._app()
        resultado = app.describe_capabilities()
        self.assertTrue(resultado.ok, resultado.error)
        self.assertIn("report", resultado.output)

        verificacao = app.verify_audit()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertGreaterEqual(verificacao.records, 3)

        with open(self.audit, "r", encoding="utf-8") as arquivo:
            tipos = [
                json.loads(linha)["type"]
                for linha in arquivo
                if linha.strip()
            ]
        self.assertIn("tool.requested", tipos)
        self.assertIn("policy.decided", tipos)
        self.assertIn("tool.completed", tipos)

    def test_read_file_dentro_do_workspace(self):
        caminho = os.path.join(self.workspace, "nota.txt")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("conteudo permitido")
        app = self._app()
        resultado = app.read_file(caminho)
        self.assertTrue(resultado.ok, resultado.error)
        self.assertEqual(resultado.output, "conteudo permitido")

    def test_read_file_fora_do_workspace_e_negado(self):
        fora = os.path.join(self.base, "fora.txt")
        with open(fora, "w", encoding="utf-8") as arquivo:
            arquivo.write("nao pode ler")
        app = self._app()
        resultado = app.read_file(fora)
        self.assertFalse(resultado.ok)
        self.assertIn("negado", resultado.error)

    def test_workspace_inexistente_e_rejeitado(self):
        with self.assertRaises(PolicyConfigurationError):
            DesktopConfig(
                workspace=os.path.join(self.base, "nao-existe"),
                audit_path=self.audit,
            )

    def test_workspace_amplo_e_rejeitado(self):
        with self.assertRaises(PolicyConfigurationError):
            DesktopConfig(
                workspace=os.path.abspath(os.sep),
                audit_path=self.audit,
            )

    def test_auditoria_dentro_do_workspace_e_rejeitada(self):
        with self.assertRaises(PolicyConfigurationError):
            DesktopConfig(
                workspace=self.workspace,
                audit_path=os.path.join(self.workspace, "audit.jsonl"),
            )

    def test_auditoria_corrompida_impede_inicio(self):
        sink = PersistentAuditSink(self.audit)
        sink.append(Event("tool.test", {"n": 1}))
        sink.close()

        with open(self.audit, "r", encoding="utf-8") as arquivo:
            conteudo = arquivo.read()
        with open(self.audit, "w", encoding="utf-8", newline="\n") as arquivo:
            arquivo.write(conteudo.replace('"tool.test"', '"adulterado"'))

        with self.assertRaises(AuditIntegrityError):
            build_desktop_application(self.config)

    def test_api_publica_nao_expoe_callable(self):
        app = self._app()
        for atributo in ("core", "registry", "sink", "resolve", "get_spec"):
            self.assertFalse(hasattr(app, atributo))
        for spec in app.list_tools():
            self.assertFalse(hasattr(spec, "fn"))

    def test_close_idempotente_e_bloqueia_execucao(self):
        app = self._app()
        app.close()
        app.close()
        resultado = app.run_tool("describe_capabilities")
        self.assertFalse(resultado.ok)
        self.assertIn("encerrada", resultado.error)

    def test_ferramenta_desconhecida_e_negada(self):
        resultado = self._app().run_tool("nao_existe")
        self.assertFalse(resultado.ok)
        self.assertIn("desconhecida", resultado.error)

    def test_falha_de_auditoria_nega_execucao(self):
        class SinkFalha:
            def verify(self):
                return AuditVerification(True, 0, True, "")

            def append(self, event):
                raise OSError("disco cheio")

            def close(self):
                pass

        app = self._app(sink=SinkFalha())
        resultado = app.run_tool("describe_capabilities")
        self.assertFalse(resultado.ok)
        self.assertIn("auditoria", resultado.error)

    def test_config_from_environment(self):
        ambiente = {
            "MAUXSI_WORKSPACE": self.workspace,
            "MAUXSI_AUDIT_PATH": self.audit,
            "MAUXSI_AUTONOMY": "OBSERVADOR",
        }
        with patch.dict(os.environ, ambiente, clear=False):
            config = DesktopConfig.from_environment()
        self.assertEqual(config.workspace, os.path.abspath(self.workspace))
        self.assertEqual(config.audit_path, os.path.abspath(self.audit))
        self.assertEqual(config.autonomy, Autonomy.OBSERVADOR)

    def test_autonomia_desconhecida_e_rejeitada(self):
        ambiente = {
            "MAUXSI_WORKSPACE": self.workspace,
            "MAUXSI_AUDIT_PATH": self.audit,
            "MAUXSI_AUTONOMY": "ROOT",
        }
        with patch.dict(os.environ, ambiente, clear=False):
            with self.assertRaises(PolicyConfigurationError):
                DesktopConfig.from_environment()

    def test_cli_headless_usa_o_composition_root(self):
        saida = StringIO()
        with redirect_stdout(saida):
            codigo = app_main(
                [
                    "--workspace",
                    self.workspace,
                    "--audit",
                    self.audit,
                    "--json",
                ]
            )
        self.assertEqual(codigo, 0)
        dados = json.loads(saida.getvalue())
        self.assertTrue(dados["ok"], dados.get("error"))
        self.assertIn("report", dados["output"])
        self.assertTrue(dados["audit"]["ok"])
        self.assertGreaterEqual(dados["audit"]["records"], 3)

    def test_default_audit_path_e_absoluto(self):
        caminho = default_audit_path()
        self.assertTrue(os.path.isabs(caminho))


if __name__ == "__main__":
    unittest.main(verbosity=2)
