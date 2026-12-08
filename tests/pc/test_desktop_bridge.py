"""P9.8: ponte REST local (loopback, token) sobre o composition root."""
import http.client
import json
import os
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from apps.desktop import (
    BridgeConfig,
    DesktopConfig,
    build_desktop_application,
    start_bridge,
)
from apps.desktop.bridge import read_token_file, resolve_token
from apps.desktop.sessions import SessionStore


def _request(
    port,
    method,
    path,
    *,
    token=None,
    body=None,
    origin=None,
    content_length=None,
):
    conexao = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if origin:
        headers["Origin"] = origin
    dados = None
    if body is not None:
        dados = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    if content_length is not None:
        headers["Content-Length"] = str(content_length)
    conexao.request(method, path, body=dados, headers=headers)
    resposta = conexao.getresponse()
    bruto = resposta.read()
    status = resposta.status
    cabecalhos = dict(resposta.getheaders())
    conexao.close()
    payload = None
    if bruto:
        try:
            payload = json.loads(bruto.decode("utf-8"))
        except (UnicodeError, json.JSONDecodeError):
            payload = bruto
    return status, payload, cabecalhos


class TestDesktopBridge(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.workspace = os.path.join(self.base, "workspace")
        os.makedirs(self.workspace)
        self.audit = os.path.join(self.base, "audit", "audit.jsonl")
        self.config = DesktopConfig(
            workspace=self.workspace, audit_path=self.audit
        )
        self.app = build_desktop_application(self.config)
        self.token = "t" * 32
        self.sessions = SessionStore(os.path.join(self.base, "sessions"))
        self.bridge = start_bridge(
            self.app, token=self.token, sessions=self.sessions
        )
        self.port = self.bridge.port

    def tearDown(self):
        self.bridge.stop()
        self.app.close()
        self._dir.cleanup()

    def test_health_e_publico(self):
        status, payload, _ = _request(self.port, "GET", "/health")
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["service"], "mauxsi-desktop-bridge")

    def test_tools_sem_token_e_401(self):
        status, payload, _ = _request(self.port, "GET", "/tools")
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])

    def test_tools_com_token_lista_metadados(self):
        status, payload, _ = _request(
            self.port, "GET", "/tools", token=self.token
        )
        self.assertEqual(status, 200)
        nomes = {item["name"] for item in payload["tools"]}
        self.assertEqual(
            nomes,
            {"describe_capabilities", "read_file", "list_dir", "search_text"},
        )
        for item in payload["tools"]:
            self.assertNotIn("fn", item)
            self.assertEqual(item["risk"], "READ")

    def test_run_describe_capabilities(self):
        status, payload, _ = _request(
            self.port,
            "POST",
            "/run",
            token=self.token,
            body={"name": "describe_capabilities", "args": {}},
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"], payload)
        self.assertTrue(payload["result"]["ok"])
        self.assertIn("report", payload["result"]["output"])

        verificacao = self.app.verify_audit()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertGreaterEqual(verificacao.records, 3)

    def test_run_token_invalido_e_401(self):
        status, payload, _ = _request(
            self.port,
            "POST",
            "/run",
            token="x" * 32,
            body={"name": "describe_capabilities", "args": {}},
        )
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])

    def test_corpo_grande_e_413(self):
        status, payload, _ = _request(
            self.port,
            "POST",
            "/run",
            token=self.token,
            content_length=100_000,
        )
        self.assertEqual(status, 413)
        self.assertFalse(payload["ok"])

    def test_origem_permitida_recebe_cors(self):
        status, _, cabecalhos = _request(
            self.port,
            "OPTIONS",
            "/run",
            origin="http://localhost:1420",
        )
        self.assertEqual(status, 204)
        self.assertEqual(
            cabecalhos.get("Access-Control-Allow-Origin"),
            "http://localhost:1420",
        )

    def test_origem_nao_permitida_e_403(self):
        status, payload, _ = _request(
            self.port,
            "GET",
            "/tools",
            token=self.token,
            origin="http://evil.example",
        )
        self.assertEqual(status, 403)
        self.assertFalse(payload["ok"])

    def test_rota_desconhecida_e_404(self):
        status, payload, _ = _request(
            self.port, "GET", "/nao-existe", token=self.token
        )
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_argumentos_invalidos_e_400(self):
        status, payload, _ = _request(
            self.port,
            "POST",
            "/run",
            token=self.token,
            body={"name": 123, "args": {}},
        )
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])

    def test_ferramenta_desconhecida_nega_sem_quebrar(self):
        status, payload, _ = _request(
            self.port,
            "POST",
            "/run",
            token=self.token,
            body={"name": "nao_existe", "args": {}},
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])
        self.assertIn("desconhecida", payload["result"]["error"])

    def test_bind_somente_loopback(self):
        self.assertEqual(self.bridge.config.host, "127.0.0.1")
        self.assertGreater(self.port, 0)

    def test_token_curto_e_rejeitado(self):
        with self.assertRaises(ValueError):
            BridgeConfig(token="curto")

    def test_parada_idempotente(self):
        self.bridge.stop()
        self.bridge.stop()

    def test_token_file_valido(self):
        caminho = os.path.join(self.base, "token.txt")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("  " + ("k" * 24) + "\n")
        self.assertEqual(read_token_file(caminho), "k" * 24)

    def test_token_file_curto_e_rejeitado(self):
        caminho = os.path.join(self.base, "token-curto.txt")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("curto")
        with self.assertRaises(ValueError):
            read_token_file(caminho)

    def test_token_file_ausente_e_rejeitado(self):
        with self.assertRaises(OSError):
            read_token_file(os.path.join(self.base, "nao-existe.txt"))

    def test_resolve_token_respeita_precedencia(self):
        caminho = os.path.join(self.base, "token.txt")
        with open(caminho, "w", encoding="utf-8") as arquivo:
            arquivo.write("arquivo-token-123456")

        class Args:
            pass

        args = Args()
        args.token = "direto-token-123456"
        args.token_file = caminho
        self.assertEqual(resolve_token(args), "direto-token-123456")

        args.token = None
        self.assertEqual(resolve_token(args), "arquivo-token-123456")

        args.token_file = None
        os.environ["MAUXSI_BRIDGE_TOKEN"] = "env-token-123456"
        try:
            self.assertEqual(resolve_token(args), "env-token-123456")
        finally:
            os.environ.pop("MAUXSI_BRIDGE_TOKEN", None)


    def test_info_autenticado(self):
        status, payload, _ = _request(
            self.port, "GET", "/info", token=self.token
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        self.assertEqual(payload["service"], "mauxsi-desktop-bridge")
        self.assertEqual(payload["autonomy"], "OBSERVADOR")
        self.assertEqual(os.path.abspath(payload["workspace"]), os.path.abspath(self.workspace))
        self.assertNotIn(self.token, json.dumps(payload))

    def test_info_sem_token_e_401(self):
        status, payload, _ = _request(self.port, "GET", "/info")
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])

    def test_sessoes_criar_listar_carregar_anexar(self):
        status, payload, _ = _request(
            self.port,
            "POST",
            "/sessions",
            token=self.token,
            body={"title": "Sessão de teste"},
        )
        self.assertEqual(status, 201)
        session_id = payload["session"]["session_id"]

        status, payload, _ = _request(
            self.port, "GET", "/sessions", token=self.token
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["sessions"][0]["session_id"], session_id)

        status, payload, _ = _request(
            self.port, "POST", f"/sessions/{session_id}/messages",
            token=self.token, body={"role": "user", "content": "olá"},
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])

        status, payload, _ = _request(
            self.port, "GET", f"/sessions/{session_id}", token=self.token
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["messages"][0]["content"], "olá")

    def test_sessao_renomear_e_apagar(self):
        _, payload, _ = _request(
            self.port, "POST", "/sessions", token=self.token, body={}
        )
        session_id = payload["session"]["session_id"]

        status, payload, _ = _request(
            self.port, "PATCH", f"/sessions/{session_id}",
            token=self.token, body={"title": "Novo"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["session"]["title"], "Novo")

        status, payload, _ = _request(
            self.port, "DELETE", f"/sessions/{session_id}", token=self.token
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["deleted"])

        status, payload, _ = _request(
            self.port, "GET", f"/sessions/{session_id}", token=self.token
        )
        self.assertEqual(status, 404)

    def test_sessao_inexistente_e_404(self):
        status, payload, _ = _request(
            self.port, "GET", "/sessions/s_nao_existe", token=self.token
        )
        self.assertEqual(status, 404)
        self.assertFalse(payload["ok"])

    def test_sessao_sem_token_e_401(self):
        status, payload, _ = _request(self.port, "POST", "/sessions", body={})
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
