"""P10/P3: ferramentas de escrita e execucao do modo Codar."""
import base64
import os
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from apps.desktop import DesktopConfig, build_desktop_application
from contracts import Autonomy


def _b64(valor):
    return base64.urlsafe_b64encode(valor.encode("utf-8")).decode("ascii").rstrip("=")


class TestDesktopCodeTools(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.workspace = os.path.join(self.base, "workspace")
        os.makedirs(self.workspace)
        self.audit = os.path.join(self.base, "audit", "audit.jsonl")
        self.app = build_desktop_application(
            DesktopConfig(
                workspace=self.workspace,
                audit_path=self.audit,
                autonomy=Autonomy.AVANCADO,
                code_enabled=True,
            )
        )

    def tearDown(self):
        try:
            self.app.close()
        finally:
            self._dir.cleanup()

    def test_lista_inclui_ferramentas_de_codigo(self):
        nomes = {spec.name for spec in self.app.list_tools()}
        self.assertTrue(
            {"write_file", "make_dir", "run_command"}.issubset(nomes), nomes
        )

    def test_write_e_read_dentro_do_workspace(self):
        destino = os.path.join(self.workspace, "src", "nota.txt")
        os.makedirs(os.path.dirname(destino))
        resultado = self.app.run_tool(
            "write_file",
            {"path": destino, "content_b64": _b64("linha 1\nlinha 2")},
        )
        self.assertTrue(resultado.ok, resultado.error)
        self.assertEqual(resultado.output["bytes"], 15)
        self.assertTrue(resultado.output["created"])
        leitura = self.app.read_file(destino)
        self.assertTrue(leitura.ok, leitura.error)
        self.assertEqual(leitura.output, "linha 1\nlinha 2")

    def test_append_preserva_conteudo(self):
        destino = os.path.join(self.workspace, "log.txt")
        self.app.run_tool(
            "write_file", {"path": destino, "content_b64": _b64("a")}
        )
        resultado = self.app.run_tool(
            "write_file",
            {"path": destino, "content_b64": _b64("b"), "append": True},
        )
        self.assertTrue(resultado.ok, resultado.error)
        self.assertEqual(self.app.read_file(destino).output, "ab")

    def test_write_fora_do_workspace_e_negado(self):
        destino = os.path.join(self.base, "fora.txt")
        resultado = self.app.run_tool(
            "write_file", {"path": destino, "content_b64": _b64("x")}
        )
        self.assertFalse(resultado.ok)
        self.assertIn("negado", resultado.error)
        self.assertFalse(os.path.exists(destino))

    def test_make_dir_dentro_do_workspace(self):
        destino = os.path.join(self.workspace, "pacote", "sub")
        resultado = self.app.run_tool("make_dir", {"path": destino})
        self.assertTrue(resultado.ok, resultado.error)
        self.assertTrue(os.path.isdir(destino))

    def test_run_command_retorna_saida_e_codigo(self):
        resultado = self.app.run_tool(
            "run_command",
            {"command_b64": _b64("echo mauxsi-code"), "timeout_seconds": 60},
        )
        self.assertTrue(resultado.ok, resultado.error)
        self.assertFalse(resultado.output["timed_out"])
        self.assertEqual(resultado.output["exit_code"], 0)
        self.assertIn("mauxsi-code", resultado.output["stdout"])

    def test_run_command_propaga_codigo_de_saida(self):
        resultado = self.app.run_tool(
            "run_command",
            {"command_b64": _b64("exit 7"), "timeout_seconds": 60},
        )
        self.assertTrue(resultado.ok, resultado.error)
        self.assertEqual(resultado.output["exit_code"], 7)

    def test_run_command_cwd_fora_do_workspace_e_negado(self):
        resultado = self.app.run_tool(
            "run_command",
            {
                "command_b64": _b64("echo x"),
                "cwd": self.base,
                "timeout_seconds": 30,
            },
        )
        self.assertFalse(resultado.ok)
        self.assertIn("negado", resultado.error)

    def test_auditoria_continua_valida(self):
        self.app.run_tool(
            "write_file",
            {
                "path": os.path.join(self.workspace, "a.txt"),
                "content_b64": _b64("ok"),
            },
        )
        verificacao = self.app.verify_audit()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertGreaterEqual(verificacao.records, 3)


if __name__ == "__main__":
    unittest.main(verbosity=2)
