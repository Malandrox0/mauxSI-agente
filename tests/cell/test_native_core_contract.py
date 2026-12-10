#!/usr/bin/env python3
"""Paridade nucleo nativo (Kotlin) x nucleo Python (v1.11).

O nucleo nativo (NativePolicy.kt / NativeFileTools.kt / NativeCore.kt)
e um porte do Python. Estes testes travam os valores que os dois lados
precisam concordar: se alguem mudar a matriz ou os bloqueios no Python,
o Kotlin precisa mudar junto (e vice-versa).

Roda no cloud:  python3 tests/cell/test_native_core_contract.py
"""

import json
import os
import sys
import threading
import unittest
import urllib.request

_HERE = os.path.dirname(os.path.abspath(__file__))
# No repositorio o arquivo vive em tests/cell/ (raiz = ../..). Aqui no
# cloud ele foi escrito fora do checkout; nesse caso usa MAUXSI_REPO.
_CANDIDATES = [
    os.path.join(_HERE, "..", ".."),
    os.environ.get("MAUXSI_REPO", ""),
    os.path.expanduser("~/workspace/mauxSI-agente"),
]
_REPO = None
for _c in _CANDIDATES:
    if _c and os.path.isdir(os.path.join(_c, "packages", "contracts")):
        _REPO = os.path.abspath(_c)
        break
if _REPO is None:
    raise SystemExit("repositorio mauxSI-agente nao encontrado (MAUXSI_REPO?)")
_ANDROID = os.path.join(_REPO, "runtimes", "android")
_PACKAGES = os.path.join(_REPO, "packages")
for path in (_PACKAGES, _ANDROID):
    if path not in sys.path:
        sys.path.insert(0, path)

from contracts import Autonomy, Risk, Decision  # noqa: E402
from security import BLOCKED_PREFIXES, PolicyEngine, is_protected  # noqa: E402


class TestPolicyParity(unittest.TestCase):
    """A matriz que o NativePolicy.kt porta, valor por valor."""

    def test_blocked_prefixes(self):
        self.assertEqual(
            set(BLOCKED_PREFIXES),
            {"/data/app", "/data/data", "/data/user", "/system",
             "C:\\Windows\\System32"},
        )

    def test_matrix_assistido(self):
        engine = PolicyEngine(Autonomy.ASSISTIDO)
        self.assertEqual(engine.evaluate(_spec(Risk.READ), _call()).decision, Decision.ALLOW)
        self.assertEqual(engine.evaluate(_spec(Risk.WRITE), _call()).decision, Decision.ASK)
        self.assertEqual(engine.evaluate(_spec(Risk.EXECUTE), _call()).decision, Decision.ASK)
        self.assertEqual(engine.evaluate(_spec(Risk.DESTRUCTIVE), _call()).decision, Decision.ASK)

    def test_matrix_total_still_blocks_protected(self):
        engine = PolicyEngine(Autonomy.TOTAL)
        decision = engine.evaluate(_spec(Risk.READ), _call("/data/app/com.outro"))
        self.assertEqual(decision.decision, Decision.DENY)

    def test_matrix_observador_denies_writes(self):
        engine = PolicyEngine(Autonomy.OBSERVADOR)
        self.assertEqual(engine.evaluate(_spec(Risk.WRITE), _call()).decision, Decision.DENY)


def _spec(risk):
    from contracts import ToolSpec
    return ToolSpec("x", "arquivos", "teste", risk)


def _call(path="/tmp/ok.txt"):
    from contracts import ToolCall
    return ToolCall("read_file", {"path": path})


class TestCoreHttpContract(unittest.TestCase):
    """O contrato HTTP que o NativeCore.kt precisa reproduzir."""

    @classmethod
    def setUpClass(cls):
        from server_min import create_server
        cls.server = create_server(port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def _get(self, path):
        with urllib.request.urlopen("http://127.0.0.1:%d%s" % (self.port, path)) as r:
            return json.loads(r.read().decode("utf-8"))

    def _post(self, path, payload):
        req = urllib.request.Request(
            "http://127.0.0.1:%d%s" % (self.port, path),
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req) as r:
            return json.loads(r.read().decode("utf-8"))

    def test_health_shape(self):
        data = self._get("/health")
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["name"], "mauxsi-core")
        for key in ("version", "level", "tools"):
            self.assertIn(key, data)

    def test_tool_names_match_native_core(self):
        # Mesmos 11 nomes que NativeCore.toolDefs() expoe.
        names = {t["name"] for t in self._get("/tools")["tools"]}
        self.assertEqual(
            names,
            {"list_dir", "read_file", "search_text", "trash_list", "write_file",
             "make_dir", "copy", "move", "delete", "undo", "run_command"},
        )

    def test_tool_needs_approval_without_approve(self):
        # Python: ASK sem approve vira DENY ("negado ... usuario negou"),
        # com eventos permission.asked + tool.denied. O NativeCore.kt
        # devolve o marcador "approval_required" no MESMO caso, para a
        # tela saber que deve mostrar o dialogo e reenviar com approve.
        # Os dois negam a execucao; so o sinal para a tela difere.
        result = self._post("/tool", {"tool": "write_file",
                                      "args": {"path": "/tmp/x.txt", "content": "x"}})
        self.assertFalse(result["ok"])
        self.assertIn("negado", result["error"])
        self.assertIn("permission.asked", result["events"])
        self.assertIn("tool.denied", result["events"])

    def test_echo(self):
        self.assertEqual(self._post("/echo", {"text": "oi"})["echo"], "oi")


if __name__ == "__main__":
    unittest.main()
