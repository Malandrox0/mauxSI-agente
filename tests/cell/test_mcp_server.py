#!/usr/bin/env python3
"""Testes do servidor MCP do mauxSI (C6).

Rode no PC:
    python tests/cell/test_mcp_server.py

Sobe o servidor de verdade em 127.0.0.1 (porta efêmera) e fala com ele
por HTTP, como um cliente MCP faria: health, descoberta, initialize,
tools/list, tools/call, token errado, aprovação e as ferramentas novas
(apk_info, apk_sign, project_create).
"""
import http.client
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages"))
sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

from contracts import Autonomy  # noqa: E402
from mcp_server import create_mcp_server  # noqa: E402

TOKEN = "teste-token-mcp-1234567890"


class McpTest(unittest.TestCase):
    def setUp(self):
        os.environ["MAUXSI_MCP_TOKEN"] = TOKEN
        self._tmp = tempfile.TemporaryDirectory()
        self.box = self._tmp.name
        self.trash = os.path.join(self.box, "trash")
        self.server = create_mcp_server(
            port=0, level=Autonomy.ASSISTIDO, trash_root=self.trash)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.session = None

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self._tmp.cleanup()

    # -- helpers ---------------------------------------------------------
    def _req(self, method, path, body=None, token=True, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        hdrs = dict(headers or {})
        if token:
            hdrs["Authorization"] = "Bearer " + TOKEN
        payload = json.dumps(body) if body is not None else None
        if payload is not None:
            hdrs["Content-Type"] = "application/json"
            hdrs["Accept"] = "application/json, text/event-stream"
        conn.request(method, path, body=payload, headers=hdrs)
        resp = conn.getresponse()
        raw = resp.read()
        conn.close()
        data = json.loads(raw) if raw else {}
        session = resp.getheader("mcp-session-id")
        if session:
            self.session = session
        return resp.status, data

    def _rpc(self, method, params=None, req_id=1):
        body = {"jsonrpc": "2.0", "id": req_id, "method": method}
        if params is not None:
            body["params"] = params
        headers = {}
        if self.session:
            headers["mcp-session-id"] = self.session
        return self._req("POST", "/mcp", body, headers=headers)

    def _initialize(self):
        status, data = self._rpc("initialize", {
            "protocolVersion": "2025-06-18", "capabilities": {},
            "clientInfo": {"name": "teste", "version": "0"}})
        self.assertEqual(status, 200)
        self.assertEqual(data["result"]["protocolVersion"], "2025-06-18")
        self.assertEqual(data["result"]["serverInfo"]["name"], "mauxsi-mcp")
        self.assertIsNotNone(self.session)
        self._rpc("notifications/initialized", req_id=None)

    def _call(self, name, args, req_id=3):
        status, data = self._rpc("tools/call", {"name": name, "arguments": args},
                                 req_id=req_id)
        self.assertEqual(status, 200)
        result = data["result"]
        text = "".join(p.get("text", "") for p in result.get("content", []))
        return result.get("isError", False), text

    # -- testes ----------------------------------------------------------
    def test_health_and_discovery(self):
        status, data = self._req("GET", "/health", token=False)
        self.assertEqual(status, 200)
        self.assertEqual(data["status"], "ok")
        self.assertGreaterEqual(data["tools"], 14)
        status, data = self._req("GET", "/mcp", token=False)
        self.assertEqual(status, 200)
        self.assertIn("apk_sign", data["tools"])
        self.assertIn("project_create", data["tools"])

    def test_auth_required(self):
        status, data = self._req("POST", "/mcp",
                                 {"jsonrpc": "2.0", "id": 1,
                                  "method": "tools/list"}, token=False)
        self.assertEqual(status, 401)
        status, _ = self._req("POST", "/mcp",
                              {"jsonrpc": "2.0", "id": 1,
                               "method": "tools/list"}, token=False,
                              headers={"Authorization": "Bearer errado"})
        self.assertEqual(status, 401)

    def test_initialize_and_tools_list(self):
        self._initialize()
        status, data = self._rpc("tools/list", {}, req_id=2)
        self.assertEqual(status, 200)
        names = [t["name"] for t in data["result"]["tools"]]
        for expected in ("list_dir", "read_file", "write_file", "copy",
                         "move", "delete", "run_command", "apk_info",
                         "apk_search", "apk_sign", "project_create"):
            self.assertIn(expected, names)
        schemas = {t["name"]: t["inputSchema"]
                   for t in data["result"]["tools"]}
        self.assertIn("path", schemas["read_file"]["required"])
        self.assertIn("pattern", schemas["apk_search"]["required"])
        self.assertIn("root", schemas["project_create"]["required"])
        self.assertIn("variant", schemas["project_create"]["required"])

    def test_list_dir_and_read(self):
        self._initialize()
        with open(os.path.join(self.box, "oi.txt"), "w", encoding="utf-8") as fh:
            fh.write("olá mauxSI")
        err, text = self._call("list_dir", {"path": self.box})
        self.assertFalse(err)
        self.assertIn("oi.txt", text)
        err, text = self._call("read_file", {"path": os.path.join(self.box, "oi.txt")})
        self.assertFalse(err)
        self.assertIn("olá mauxSI", text)

    def test_write_needs_approval_then_ok(self):
        self._initialize()
        target = os.path.join(self.box, "novo.txt")
        err, text = self._call("write_file", {"path": target, "content": "x"})
        self.assertTrue(err)
        self.assertIn("approval_required", text)
        self.assertFalse(os.path.exists(target))
        err, _ = self._call("write_file", {"path": target, "content": "x",
                                           "approve": True})
        self.assertFalse(err)
        with open(target) as fh:
            self.assertEqual(fh.read(), "x")

    def test_protected_path_denied(self):
        self._initialize()
        err, text = self._call("read_file", {"path": "/system/build.prop"})
        self.assertTrue(err)
        self.assertIn("negado", text)

    def test_unknown_tool_and_method(self):
        self._initialize()
        err, text = self._call("nao_existe", {})
        self.assertTrue(err)
        status, data = self._rpc("metodo/estranho", {}, req_id=9)
        self.assertIn("error", data)

    def test_project_create_variants(self):
        self._initialize()
        for variant, marker in (
                ("android_app", "app/src/main/AndroidManifest.xml"),
                ("java_library", "lib/src/main/java/com/example/app/Library.java"),
                ("android_splitscreen", "app/src/main/java/com/example/app/DetailActivity.kt")):
            err, text = self._call("project_create", {
                "root": self.box, "variant": variant,
                "package": "com.example.app", "name": "Proj" + variant,
                "approve": True})
            self.assertFalse(err, text)
            self.assertTrue(os.path.isfile(
                os.path.join(self.box, "Proj" + variant, marker)), marker)
        manifest = os.path.join(
            self.box, "Projandroid_splitscreen",
            "app/src/main/AndroidManifest.xml")
        with open(manifest) as fh:
            self.assertIn("resizeableActivity", fh.read())
        err, text = self._call("project_create", {
            "root": self.box, "variant": "nao_existe", "approve": True})
        self.assertTrue(err)

    def test_apk_info_fake_apk(self):
        self._initialize()
        apk = os.path.join(self.box, "app.apk")
        with zipfile.ZipFile(apk, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"\x03\x00\x08\x00")
            zf.writestr("classes.dex", b"dex\n035\x00")
            zf.writestr("META-INF/CERT.RSA", b"fake")
            zf.writestr("res/layout/a.xml", b"<x/>")
        err, text = self._call("apk_info", {"path": apk})
        self.assertFalse(err, text)
        info = json.loads(text)
        self.assertTrue(info["has_manifest"])
        self.assertTrue(info["has_classes_dex"])
        self.assertEqual(len(info["sha256"]), 64)
        self.assertIn("META-INF/CERT.RSA", info["signature_files"])
        self.assertIsNone(info["package"])  # sem aapt2 no PC de teste

    def test_apk_search_finds_text_in_dex(self):
        self._initialize()
        apk = os.path.join(self.box, "busca.apk")
        with zipfile.ZipFile(apk, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"package=mauxsi")
            zf.writestr("classes.dex", b"dex\n035\x00mauxsi_native_tool\x00")
            zf.writestr("assets/ignorado.bin", b"mauxsi_native_tool")
        err, text = self._call("apk_search", {"path": apk,
                                              "pattern": "mauxsi_native_tool"})
        self.assertFalse(err, text)
        found = json.loads(text)
        entries = {m["entry"] for m in found["matches"]}
        self.assertIn("classes.dex", entries)
        self.assertNotIn("assets/ignorado.bin", entries)  # so entradas de texto
        self.assertGreaterEqual(found["matches_count"], 1)

        err, text = self._call("apk_search", {"path": apk,
                                              "pattern": "MAUXSI_NATIVE",
                                              "case_sensitive": False})
        self.assertFalse(err, text)
        self.assertGreaterEqual(json.loads(text)["matches_count"], 1)

    def test_apk_sign_without_apksigner(self):
        self._initialize()
        apk = os.path.join(self.box, "app.apk")
        with zipfile.ZipFile(apk, "w") as zf:
            zf.writestr("AndroidManifest.xml", b"x")
        err, text = self._call("apk_sign", {"path": apk, "approve": True})
        self.assertTrue(err)
        self.assertIn("apksigner", text)

    def test_disabled_tool(self):
        config = os.path.join(self.box, "mcp_enabled.json")
        with open(config, "w") as fh:
            json.dump({"apk_sign": False}, fh)
        self.server.shutdown()
        self.server.server_close()
        self.server = create_mcp_server(
            port=0, level=Autonomy.ASSISTIDO, trash_root=self.trash,
            config_path=config)
        self.thread = threading.Thread(target=self.server.serve_forever,
                                       daemon=True)
        self.thread.start()
        self.port = self.server.server_address[1]
        self.session = None
        self._initialize()
        status, data = self._rpc("tools/list", {}, req_id=2)
        names = [t["name"] for t in data["result"]["tools"]]
        self.assertNotIn("apk_sign", names)
        err, text = self._call("apk_sign", {"path": "/tmp/x.apk"})
        self.assertTrue(err)
        self.assertIn("desligada", text)


if __name__ == "__main__":
    unittest.main(verbosity=2)
