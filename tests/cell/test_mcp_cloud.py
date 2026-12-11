#!/usr/bin/env python3
"""Testes do servidor MCP na nuvem (runtimes/cloud/mcp_server_cloud.py).

Rode no PC:
    python tests/cell/test_mcp_cloud.py

Sobe o servidor de verdade em 127.0.0.1 (porta efemera) por subprocesso e
fala com ele por HTTP, como um cliente MCP faria. Cobre o que a versao na
nuvem promete: token obrigatorio, somente leitura por padrao, escrita so
quando ligada explicitamente e sempre com approve=true, e recusa de fuga
da pasta do projeto.
"""
import http.client
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPT = os.path.join(ROOT, "runtimes", "cloud", "mcp_server_cloud.py")
TOKEN = "teste-token-nuvem-1234567890abcdef"


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class CloudMcpTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        with open(os.path.join(self.root, "nota.txt"), "w", encoding="utf-8") as f:
            f.write("linha um\nlinha dois MCP\n")
        self.proc = None
        self.port = None

    def tearDown(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(5)
            except subprocess.TimeoutExpired:
                self.proc.kill()
        if self.proc:
            for pipe in (self.proc.stdout, self.proc.stderr):
                if pipe:
                    pipe.close()
        self._tmp.cleanup()

    # -- helpers ---------------------------------------------------------
    def start(self, allow_writes=False, token=TOKEN):
        self.port = free_port()
        env = dict(os.environ)
        env.update({
            "PORT": str(self.port),
            "MAUXSI_MCP_TOKEN": token,
            "MAUXSI_CLOUD_ROOT": self.root,
            "MAUXSI_CLOUD_ALLOW_WRITES": "1" if allow_writes else "0",
        })
        self.proc = subprocess.Popen(
            [sys.executable, SCRIPT], env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        deadline = time.time() + 15
        while time.time() < deadline:
            try:
                status, _ = self.req("GET", "/health", token=None)
                if status == 200:
                    return
            except OSError:
                pass
            time.sleep(0.2)
        err = self.proc.stderr.read() if self.proc.stderr else ""
        self.fail("servidor nao subiu: " + err[:300])

    def req(self, method, path, body=None, token=TOKEN):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        headers = {}
        if token:
            headers["Authorization"] = "Bearer " + token
        payload = json.dumps(body) if body is not None else None
        if payload is not None:
            headers["Content-Type"] = "application/json"
            headers["Accept"] = "application/json, text/event-stream"
        conn.request(method, path, body=payload, headers=headers)
        resp = conn.getresponse()
        data = resp.read().decode("utf-8")
        conn.close()
        return resp.status, data

    def rpc(self, method, params=None):
        body = {"jsonrpc": "2.0", "id": 1, "method": method}
        if params is not None:
            body["params"] = params
        status, data = self.req("POST", "/mcp", body)
        return status, json.loads(data)

    def tool(self, name, arguments):
        _, data = self.rpc("tools/call", {"name": name, "arguments": arguments})
        result = data["result"]
        return result.get("isError"), "".join(
            c.get("text", "") for c in result.get("content", []))

    # -- testes ----------------------------------------------------------
    def test_sem_token_nao_sobe(self):
        env = dict(os.environ)
        env["PORT"] = str(free_port())
        env.pop("MAUXSI_MCP_TOKEN", None)
        done = subprocess.run([sys.executable, SCRIPT], env=env,
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(done.returncode, 2)
        self.assertIn("MAUXSI_MCP_TOKEN", done.stderr)

    def test_token_curto_nao_sobe(self):
        env = dict(os.environ)
        env["PORT"] = str(free_port())
        env["MAUXSI_MCP_TOKEN"] = "curto"
        done = subprocess.run([sys.executable, SCRIPT], env=env,
                              capture_output=True, text=True, timeout=20)
        self.assertEqual(done.returncode, 2)

    def test_somente_leitura_por_padrao(self):
        self.start()
        status, data = self.req("GET", "/health", token=None)
        self.assertEqual(status, 200)
        health = json.loads(data)
        self.assertEqual(health["name"], "mauxsi-mcp-cloud")
        self.assertFalse(health["writes"])
        self.assertEqual(health["tools"], 3)

        self.assertEqual(self.req("GET", "/mcp", token=None)[0], 401)
        self.assertEqual(self.req("GET", "/mcp", token="x" * 32)[0], 401)
        self.assertEqual(self.req("POST", "/mcp", {"jsonrpc": "2.0"},
                                  token=None)[0], 401)

        status, data = self.rpc("initialize", {
            "protocolVersion": "2025-06-18",
            "capabilities": {},
            "clientInfo": {"name": "teste", "version": "1"}})
        self.assertEqual(status, 200)
        self.assertIn("protocolVersion", data["result"])

        _, data = self.rpc("tools/list")
        names = [t["name"] for t in data["result"]["tools"]]
        self.assertEqual(names, ["list_dir", "read_file", "search_text"])
        for proibida in ("run_command", "delete", "copy", "move", "apk_sign"):
            self.assertNotIn(proibida, names)

    def test_le_e_busca_mas_nao_escreve_nem_foge_da_raiz(self):
        self.start()
        erro, texto = self.tool("read_file", {"path": "nota.txt"})
        self.assertFalse(erro)
        self.assertIn("MCP", texto)

        erro, texto = self.tool("search_text", {"pattern": "MCP"})
        self.assertFalse(erro)
        self.assertIn("nota.txt:2", texto)

        erro, texto = self.tool("write_file", {
            "path": "novo.txt", "content": "x", "approve": True})
        self.assertTrue(erro)
        self.assertIn("desligada", texto)

        erro, texto = self.tool("read_file", {"path": "../fora.txt"})
        self.assertTrue(erro)
        self.assertIn("fora da pasta", texto)

        erro, texto = self.tool("make_dir", {"path": "pasta", "approve": True})
        self.assertTrue(erro)

    def test_escrita_ligada_exige_approve(self):
        self.start(allow_writes=True)
        _, data = self.rpc("tools/list")
        names = [t["name"] for t in data["result"]["tools"]]
        self.assertIn("write_file", names)
        self.assertIn("make_dir", names)

        erro, texto = self.tool("write_file", {
            "path": "novo.txt", "content": "ok"})
        self.assertTrue(erro)
        self.assertIn("approval_required", texto)

        erro, texto = self.tool("write_file", {
            "path": "novo.txt", "content": "ok", "approve": True})
        self.assertFalse(erro)

        erro, texto = self.tool("read_file", {"path": "novo.txt"})
        self.assertFalse(erro)
        self.assertEqual(texto, "ok")


if __name__ == "__main__":
    unittest.main(verbosity=2)
