import json
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "runtimes", "android"))
import capabilities as caps


class T(unittest.TestCase):
    def test_relatorio_tem_estrutura(self):
        r = caps.detect()
        self.assertEqual(r["schema"], caps.SCHEMA)
        self.assertIn(r["platform"], ("android", "windows", "linux"))
        self.assertTrue(r["capabilities"])
        for name, c in r["capabilities"].items():
            self.assertEqual(c["name"], name)
            self.assertIn(c["state"], (caps.AVAILABLE, caps.UNAVAILABLE, caps.REQUIRES_PERMISSION))
            if c["state"] != caps.AVAILABLE:
                self.assertTrue(c["reason"].strip(), name + " sem motivo")

    def test_relatorio_e_json_serializavel(self):
        json.dumps(caps.detect())

    def test_nao_presume_capacidade(self):
        self.assertNotIn("nao.existe", caps.detect()["capabilities"])

    def test_capacidades_essenciais_presentes(self):
        caps_presentes = set(caps.detect()["capabilities"])
        for nome in ("fs.read", "fs.write", "shell.exec", "net.http", "root", "shizuku"):
            self.assertIn(nome, caps_presentes)


if __name__ == "__main__":
    unittest.main()
