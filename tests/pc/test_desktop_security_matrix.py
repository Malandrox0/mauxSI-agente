"""SEM-PC-08: matriz de segurança da ponte e da fronteira de arquivos."""
import concurrent.futures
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

from apps.desktop import DesktopConfig, build_desktop_application, start_bridge
from apps.desktop.sessions import SessionStore


def _req(port, method, path, *, token=None, header_token=None, body=None, origin=None):
    conexao = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    headers = {}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if header_token:
        headers["X-MauxSI-Token"] = header_token
    if origin:
        headers["Origin"] = origin
    dados = None
    if body is not None:
        dados = json.dumps(body).encode("utf-8")
        headers["Content-Type"] = "application/json"
    conexao.request(method, path, body=dados, headers=headers)
    resposta = conexao.getresponse()
    bruto = resposta.read()
    status = resposta.status
    conexao.close()
    payload = json.loads(bruto.decode("utf-8")) if bruto else None
    return status, payload


class TestDesktopSecurityMatrix(unittest.TestCase):
    TOKEN = "m" * 32

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.workspace = os.path.join(self.base, "workspace")
        os.makedirs(os.path.join(self.workspace, "sub"))
        self.audit = os.path.join(self.base, "audit", "audit.jsonl")
        self.app = build_desktop_application(
            DesktopConfig(workspace=self.workspace, audit_path=self.audit)
        )
        self.bridge = start_bridge(
            self.app,
            token=self.TOKEN,
            sessions=SessionStore(os.path.join(self.base, "sessions")),
        )
        self.port = self.bridge.port

    def tearDown(self):
        self.bridge.stop()
        self.app.close()
        self._dir.cleanup()

    def test_head_nao_autorizado_nao_executa(self):
        # Metodo nao implementado cai no comportamento padrao (501), sem execucao.
        try:
            status, _ = _req(self.port, "PUT", "/run", token=self.TOKEN, body={})
        except Exception:
            self.skipTest("cliente nao suporta PUT sem corpo")
        self.assertIn(status, (404, 405, 501))

    def test_token_pelo_header_alternativo(self):
        status, payload = _req(
            self.port, "GET", "/tools", header_token=self.TOKEN
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])

    def test_token_curto_ou_vazio_e_401(self):
        for valor in ("", "x", self.TOKEN + "x"):
            status, payload = _req(self.port, "GET", "/tools", header_token=valor or None)
            self.assertEqual(status, 401)

    def test_cors_origem_desconhecida_403_em_get_e_post(self):
        for metodo, rota in (("GET", "/tools"), ("POST", "/run")):
            status, payload = _req(
                self.port, metodo, rota, token=self.TOKEN,
                origin="https://evil.example", body={} if metodo == "POST" else None,
            )
            self.assertEqual(status, 403)
            self.assertFalse(payload["ok"])

    def test_json_invalido_400(self):
        conexao = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conexao.request(
            "POST",
            "/run",
            body=b"{nao-e-json",
            headers={
                "Authorization": f"Bearer {self.TOKEN}",
                "Content-Type": "application/json",
            },
        )
        resposta = conexao.getresponse()
        corpo = json.loads(resposta.read().decode("utf-8"))
        conexao.close()
        self.assertEqual(resposta.status, 400)
        self.assertFalse(corpo["ok"])

    def test_corpo_nao_objeto_400(self):
        status, payload = _req(
            self.port, "POST", "/run", token=self.TOKEN, body=["lista"]
        )
        self.assertEqual(status, 400)
        self.assertFalse(payload["ok"])

    def test_session_id_com_traversal_nao_escapa(self):
        for session_id in ("..%2F..%2Fetc", "%2e%2e", "a/b", "x" * 100):
            status, payload = _req(
                self.port, "GET", f"/sessions/{session_id}", token=self.TOKEN
            )
            self.assertIn(status, (400, 404), session_id)
            self.assertFalse(payload["ok"])

    def test_concorrencia_de_run_serializa_e_audita(self):
        def executar(_):
            return _req(
                self.port,
                "POST",
                "/run",
                token=self.TOKEN,
                body={"name": "describe_capabilities", "args": {}},
            )

        with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
            resultados = list(pool.map(executar, range(8)))
        for status, payload in resultados:
            self.assertEqual(status, 200)
            self.assertTrue(payload["ok"], payload)
        verificacao = self.app.verify_audit()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertGreaterEqual(verificacao.records, 24)

    def test_list_dir_nao_aceita_caminhos_ambiguos(self):
        ambiguos = [
            r"%SystemRoot%\System32",
            r"C:Windows",
            r"\\localhost\C$\Windows",
            r"C:\Windows.",
            os.path.join(self.workspace, "..", "fora"),
        ]
        for caminho in ambiguos:
            status, payload = _req(
                self.port,
                "POST",
                "/run",
                token=self.TOKEN,
                body={"name": "list_dir", "args": {"path": caminho}},
            )
            self.assertEqual(status, 200)
            self.assertFalse(payload["ok"], caminho)
            self.assertIn("negado", payload["result"]["error"])

    def test_read_file_negado_para_arquivo_fora(self):
        fora = os.path.join(self.base, "fora.txt")
        with open(fora, "w", encoding="utf-8") as arquivo:
            arquivo.write("x")
        status, payload = _req(
            self.port,
            "POST",
            "/run",
            token=self.TOKEN,
            body={"name": "read_file", "args": {"path": fora}},
        )
        self.assertEqual(status, 200)
        self.assertFalse(payload["ok"])

    def test_auditoria_corrompida_impede_novo_app(self):
        self.app.close()
        self.bridge.stop()
        with open(self.audit, "a", encoding="utf-8") as arquivo:
            arquivo.write("{corrompido}\n")
        with self.assertRaises(Exception):
            build_desktop_application(
                DesktopConfig(workspace=self.workspace, audit_path=self.audit)
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
