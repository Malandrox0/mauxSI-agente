"""PC-004.3.1 F08: CLI estritamente passiva, sem caminho para sondagens ativas."""
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from runtimes.desktop.cli import _build_parser, main as cli_main


class TestCliPassiva(unittest.TestCase):
    def test_cli_rejeita_flag_ativa(self):
        with redirect_stderr(StringIO()):
            with self.assertRaises(SystemExit):
                _build_parser().parse_args(["--probe-versions"])

    def test_cli_aceita_compatibilidade_passiva(self):
        args = _build_parser().parse_args(["--no-version-probes"])
        self.assertTrue(args.no_version_probes)
        self.assertFalse(hasattr(args, "probe_versions"))

    def test_cli_nao_executa_subprocesso(self):
        with tempfile.TemporaryDirectory() as temporario:
            with patch(
                "runtimes.desktop.probe_context.subprocess.run",
                side_effect=AssertionError("CLI passiva nao pode executar"),
            ):
                with redirect_stdout(StringIO()):
                    codigo = cli_main(
                        ["--workspace", temporario, "--format", "json"]
                    )
            self.assertEqual(codigo, 0)
            self.assertEqual(os.listdir(temporario), [])

    def test_path_adulterado_com_git_falso_nao_e_executado(self):
        with tempfile.TemporaryDirectory() as temporario:
            marcador = os.path.join(temporario, "executou.txt")
            falso = os.path.join(temporario, "git.cmd")
            with open(falso, "w", encoding="utf-8") as arquivo:
                arquivo.write(
                    "@echo off\r\n"
                    f'echo executado > "{marcador}"\r\n'
                    "echo git version 9.9.9\r\n"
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
            dados = json.loads(saida.getvalue())
            self.assertFalse(dados["system"]["environment"]["version_probes_enabled"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
