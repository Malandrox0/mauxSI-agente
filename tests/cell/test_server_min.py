#!/usr/bin/env python3
"""Testes do servidor mínimo e do endpoint /tool (C2 no app).

Rode no PC:
    python tests/cell/test_server_min.py
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages"))
sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

from contracts import Autonomy  # noqa: E402
from server_min import create_server  # noqa: E402


class ServerTest(unittest.TestCase):
    level = Autonomy.ASSISTIDO

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.box = self._tmp.name
        self.server = create_server(
            port=0,
            level=self.level,
            trash_root=os.path.join(self.box, "trash"),
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=5)
        self._tmp.cleanup()

    # --- helpers ---------------------------------------------------------
    def request(self, method, path, body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            payload = None if body is None else json.dumps(body).encode("utf-8")
            headers = {"Content-Type": "application/json"} if payload else {}
            conn.request(method, path, body=payload, headers=headers)
            response = conn.getresponse()
            text = response.read().decode("utf-8")
            return response.status, json.loads(text)
        finally:
            conn.close()

    def tool(self, name, approve=False, **args):
        return self.request("POST", "/tool", {"tool": name, "args": args, "approve": approve})

    def make(self, name="a.txt", text="olá"):
        path = os.path.join(self.box, name)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    # --- endpoints -------------------------------------------------------
    def test_health(self):
        code, body = self.request("GET", "/health")
        self.assertEqual(code, 200)
        self.assertEqual(body["status"], "ok")
        self.assertEqual(body["name"], "mauxsi-core")
        self.assertGreater(body["tools"], 0)

    def test_tools_lista_riscos(self):
        code, body = self.request("GET", "/tools")
        self.assertEqual(code, 200)
        risks = {t["name"]: t["risk"] for t in body["tools"]}
        self.assertEqual(risks["read_file"], "READ")
        self.assertEqual(risks["delete"], "DESTRUCTIVE")
        self.assertEqual(risks["run_command"], "EXECUTE")

    def test_echo_continua(self):
        code, body = self.request("POST", "/echo", {"text": "oi"})
        self.assertEqual(code, 200)
        self.assertEqual(body["echo"], "oi")

    def test_list_dir(self):
        self.make("a.txt")
        os.makedirs(os.path.join(self.box, "sub"))
        code, body = self.tool("list_dir", path=self.box)
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"], body["error"])
        self.assertEqual(body["output"]["count"], 2)

    def test_read_file(self):
        path = self.make(text="conteúdo")
        code, body = self.tool("read_file", path=path)
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"], body["error"])
        self.assertEqual(body["output"], "conteúdo")

    def test_delete_sem_aprovacao_nega_e_com_aprovacao_apaga(self):
        path = self.make()
        code, body = self.tool("delete", approve=False, path=path)
        self.assertEqual(code, 200)
        self.assertFalse(body["ok"])
        self.assertIn("negado", body["error"])
        self.assertTrue(os.path.exists(path))

        code, body = self.tool("delete", approve=True, path=path)
        self.assertTrue(body["ok"], body["error"])
        self.assertFalse(os.path.exists(path))

    def test_undo_restaura(self):
        path = self.make(text="importante")
        _, deleted = self.tool("delete", approve=True, path=path)
        undo_id = deleted["output"]["undo"]
        code, body = self.tool("undo", approve=True, entry=undo_id)
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"], body["error"])
        with open(path, "r", encoding="utf-8") as f:
            self.assertEqual(f.read(), "importante")

    def test_caminho_protegido_negado(self):
        code, body = self.tool("read_file", path="/data/app/com.outro/base.apk")
        self.assertEqual(code, 200)
        self.assertFalse(body["ok"])
        self.assertIn("protegido", body["error"])

    def test_run_command_sem_aprovacao_nega(self):
        code, body = self.tool("run_command", command="echo oi")
        self.assertEqual(code, 200)
        self.assertFalse(body["ok"])
        self.assertIn("negado", body["error"])

    def test_run_command_com_aprovacao(self):
        code, body = self.tool("run_command", approve=True, command="echo oi")
        self.assertEqual(code, 200)
        self.assertTrue(body["ok"], body["error"])
        self.assertIn("oi", body["output"]["stdout"])

    def test_ferramenta_desconhecida(self):
        code, body = self.tool("nada")
        self.assertEqual(code, 200)
        self.assertFalse(body["ok"])
        self.assertIn("desconhecida", body["error"])

    def test_tool_obrigatoria(self):
        code, body = self.request("POST", "/tool", {"args": {}})
        self.assertEqual(code, 400)
        self.assertIn("tool", body["error"])

    def test_args_precisa_ser_objeto(self):
        code, body = self.request("POST", "/tool", {"tool": "read_file", "args": "x"})
        self.assertEqual(code, 400)
        self.assertIn("args", body["error"])

    def test_json_invalido(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        try:
            conn.request("POST", "/tool", body=b"{",
                         headers={"Content-Type": "application/json"})
            response = conn.getresponse()
            body = json.loads(response.read().decode("utf-8"))
            self.assertEqual(response.status, 400)
            self.assertIn("JSON", body["error"])
        finally:
            conn.close()


class ServerObservadorTest(ServerTest):
    level = Autonomy.OBSERVADOR

    def test_delete_sem_aprovacao_nega_e_com_aprovacao_apaga(self):
        path = self.make()
        _, body = self.tool("delete", approve=True, path=path)
        self.assertFalse(body["ok"])
        self.assertIn("negado", body["error"])
        self.assertTrue(os.path.exists(path))

    def test_undo_restaura(self):
        self.skipTest("no Observador não há exclusão para desfazer")

    def test_run_command_com_aprovacao(self):
        _, body = self.tool("run_command", approve=True, command="echo oi")
        self.assertFalse(body["ok"])
        self.assertIn("negado", body["error"])


if __name__ == "__main__":
    unittest.main()
