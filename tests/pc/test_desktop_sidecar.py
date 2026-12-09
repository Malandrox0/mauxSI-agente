"""SEM-PC-01: sidecar com token por sessão e handshake."""
import http.client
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

from apps.desktop import DesktopConfig, build_desktop_application
from apps.desktop.sidecar import (
    read_token_file,
    start_sidecar,
    write_token_file,
)


def _get(port, path, token=None):
    conexao = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    conexao.request("GET", path, headers=headers)
    resposta = conexao.getresponse()
    corpo = resposta.read()
    status = resposta.status
    conexao.close()
    return status, json.loads(corpo.decode("utf-8"))


class TestDesktopSidecar(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.workspace = os.path.join(self.base, "workspace")
        os.makedirs(self.workspace)
        self.audit = os.path.join(self.base, "audit", "audit.jsonl")
        self.token_file = os.path.join(self.base, "runtime", "token.txt")
        self.handshake_file = os.path.join(self.base, "runtime", "handshake.json")
        self.config = DesktopConfig(
            workspace=self.workspace, audit_path=self.audit
        )
        self._handles = []

    def tearDown(self):
        for handle in self._handles:
            try:
                handle.stop()
            except Exception:
                pass
        self._dir.cleanup()

    def _start(self, **kwargs):
        app = build_desktop_application(self.config)
        handle = start_sidecar(
            app,
            token_file=self.token_file,
            handshake_file=self.handshake_file,
            **kwargs,
        )
        self._handles.append(handle)
        return handle

    def test_handshake_e_token_por_sessao(self):
        handle = self._start()
        token = read_token_file(self.token_file)
        self.assertGreaterEqual(len(token), 16)
        self.assertNotIn(token, handle.handshake.to_json())

        dados = json.loads(open(self.handshake_file, encoding="utf-8").read())
        self.assertEqual(dados["service"], "mauxsi-desktop-sidecar")
        self.assertEqual(dados["url"], handle.handshake.url)
        self.assertEqual(dados["token_file"], os.path.abspath(self.token_file))
        self.assertGreater(dados["pid"], 0)

        status, payload = _get(handle.bridge.port, "/health")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        status, payload = _get(handle.bridge.port, "/tools", token)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])

    def test_stop_remove_token_e_handshake(self):
        handle = self._start()
        self.assertTrue(os.path.exists(self.token_file))
        self.assertTrue(os.path.exists(self.handshake_file))
        handle.stop()
        self.assertFalse(os.path.exists(self.token_file))
        self.assertFalse(os.path.exists(self.handshake_file))
        self.assertFalse(handle.is_running)

    def test_sessions_root_customizado(self):
        sessions_root = os.path.join(self.base, "sessoes")
        handle = self._start(sessions_root=sessions_root)
        self.assertEqual(
            handle.bridge.sessions.root, os.path.abspath(sessions_root)
        )
        info = handle.bridge.sessions.create("sidecar")
        self.assertTrue(os.path.exists(info.path))
        self.assertEqual(
            [item.session_id for item in handle.bridge.sessions.list()],
            [info.session_id],
        )

    def test_token_curto_rejeitado(self):
        with self.assertRaises(ValueError):
            write_token_file(self.token_file, "curto")

    def test_cli_imprime_handshake_e_encerra(self):
        env = os.environ.copy()
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run(
            [
                sys.executable,
                "-m",
                "apps.desktop.sidecar",
                "--workspace",
                self.workspace,
                "--audit",
                self.audit,
                "--token-file",
                self.token_file,
                "--handshake-file",
                self.handshake_file,
                "--print-handshake",
                "--stop-after",
                "1",
            ],
            cwd=RAIZ,
            capture_output=True,
            text=True,
            env=env,
            timeout=30,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        linha = [l for l in proc.stdout.splitlines() if l.startswith("{")]
        self.assertEqual(len(linha), 1)
        dados = json.loads(linha[0])
        self.assertEqual(dados["service"], "mauxsi-desktop-sidecar")
        self.assertNotIn("token", dados)
        self.assertNotIn("secret", dados)
        # Ao encerrar, token e handshake são removidos.
        self.assertFalse(os.path.exists(self.token_file))
        self.assertFalse(os.path.exists(self.handshake_file))


if __name__ == "__main__":
    unittest.main(verbosity=2)
