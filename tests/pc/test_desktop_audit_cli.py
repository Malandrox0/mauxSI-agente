"""SEM-PC-06: exportacao/verificacao de auditoria."""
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

from contracts import Event
from security import PersistentAuditSink
from apps.desktop.audit import export_records, verify_audit


class TestDesktopAuditCli(unittest.TestCase):
    def _criar_audit(self, base, nome="audit.jsonl", registros=2):
        caminho = os.path.join(base, nome)
        sink = PersistentAuditSink(caminho)
        for i in range(registros):
            sink.append(Event("test.event", {"i": i, "token": "secret-abc"}))
        sink.close()
        return caminho

    def test_verify_ok(self):
        with tempfile.TemporaryDirectory() as base:
            caminho = self._criar_audit(base)
            resultado = verify_audit(caminho)
            self.assertTrue(resultado["ok"])
            self.assertEqual(resultado["records"], 2)
            self.assertTrue(resultado["anchored"])

    def test_verify_corrompido(self):
        with tempfile.TemporaryDirectory() as base:
            caminho = self._criar_audit(base)
            with open(caminho, "a", encoding="utf-8") as arquivo:
                arquivo.write("{\"seq\":99}\n")
            resultado = verify_audit(caminho)
            self.assertFalse(resultado["ok"])

    def test_export_jsonl(self):
        with tempfile.TemporaryDirectory() as base:
            caminho = self._criar_audit(base)
            saida = os.path.join(base, "out.jsonl")
            total = export_records(caminho, saida, fmt="jsonl")
            self.assertEqual(total, 2)
            linhas = [json.loads(l) for l in open(saida, encoding="utf-8") if l.strip()]
            self.assertEqual(len(linhas), 2)
            self.assertEqual(linhas[0]["type"], "test.event")
            # segredo deve estar redigido pelo sink
            self.assertNotIn("secret-abc", json.dumps(linhas))

    def test_export_csv(self):
        with tempfile.TemporaryDirectory() as base:
            caminho = self._criar_audit(base)
            saida = os.path.join(base, "out.csv")
            total = export_records(caminho, saida, fmt="csv")
            self.assertEqual(total, 2)
            conteudo = open(saida, encoding="utf-8").read()
            self.assertIn("seq,ts,event_id,type,prev_hash,hash,payload", conteudo.splitlines()[0])
            self.assertIn("test.event", conteudo)

    def test_cli_verify_json(self):
        with tempfile.TemporaryDirectory() as base:
            caminho = self._criar_audit(base)
            env = os.environ.copy()
            env["PYTHONDONTWRITEBYTECODE"] = "1"
            proc = subprocess.run(
                [sys.executable, "-m", "apps.desktop.audit", "--audit", caminho, "--verify", "--json"],
                cwd=RAIZ,
                capture_output=True,
                text=True,
                env=env,
                timeout=30,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            dados = json.loads(proc.stdout)
            self.assertTrue(dados["ok"])
            self.assertEqual(dados["records"], 2)


if __name__ == "__main__":
    unittest.main(verbosity=2)
