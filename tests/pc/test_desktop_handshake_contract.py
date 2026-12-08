"""SEM-PC-01: contrato do handshake do sidecar (Python -> Rust).

Valida o JSON emitido contra `apps/desktop/handshake.schema.json` sem depender
de biblioteca externa. O schema é o contrato que o shell Tauri deve consumir.
"""
import json
import os
import re
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from apps.desktop import DesktopConfig, build_desktop_application
from apps.desktop.sidecar import read_token_file, start_sidecar

SCHEMA_PATH = os.path.join(RAIZ, "apps", "desktop", "handshake.schema.json")


def _validate(instancia, schema, caminho="$"):
    erros = []
    tipo = schema.get("type")
    if tipo == "object":
        if not isinstance(instancia, dict):
            return [f"{caminho}: esperado objeto"]
        requeridos = schema.get("required", [])
        for chave in requeridos:
            if chave not in instancia:
                erros.append(f"{caminho}: campo obrigatorio ausente {chave!r}")
        if schema.get("additionalProperties") is False:
            extras = set(instancia) - set(schema.get("properties", {}))
            for chave in sorted(extras):
                erros.append(f"{caminho}: campo nao permitido {chave!r}")
        for chave, sub in schema.get("properties", {}).items():
            if chave in instancia:
                erros.extend(_validate(instancia[chave], sub, f"{caminho}.{chave}"))
        return erros
    if "const" in schema and instancia != schema["const"]:
        erros.append(f"{caminho}: esperado {schema['const']!r}")
    if tipo == "string":
        if not isinstance(instancia, str):
            return erros + [f"{caminho}: esperado string"]
        if len(instancia) < schema.get("minLength", 0):
            erros.append(f"{caminho}: string curta demais")
        padrao = schema.get("pattern")
        if padrao and re.search(padrao, instancia) is None:
            erros.append(f"{caminho}: nao casa com {padrao!r}")
    if tipo == "integer":
        if isinstance(instancia, bool) or not isinstance(instancia, int):
            return erros + [f"{caminho}: esperado inteiro"]
        if "minimum" in schema and instancia < schema["minimum"]:
            erros.append(f"{caminho}: abaixo do minimo {schema['minimum']}")
    if tipo == "number":
        if isinstance(instancia, bool) or not isinstance(instancia, (int, float)):
            return erros + [f"{caminho}: esperado numero"]
        if "exclusiveMinimum" in schema and not instancia > schema["exclusiveMinimum"]:
            erros.append(f"{caminho}: precisa ser > {schema['exclusiveMinimum']}")
    return erros


class TestHandshakeContract(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.workspace = os.path.join(self.base, "workspace")
        os.makedirs(self.workspace)
        self.token_file = os.path.join(self.base, "runtime", "token.txt")
        self.handshake_file = os.path.join(self.base, "runtime", "handshake.json")
        self.app = build_desktop_application(
            DesktopConfig(
                workspace=self.workspace,
                audit_path=os.path.join(self.base, "audit", "audit.jsonl"),
            )
        )
        self.handle = start_sidecar(
            self.app,
            token_file=self.token_file,
            handshake_file=self.handshake_file,
        )

    def tearDown(self):
        self.handle.stop()
        self._dir.cleanup()

    def _schema(self):
        with open(SCHEMA_PATH, encoding="utf-8") as arquivo:
            return json.load(arquivo)

    def test_schema_e_json_valido(self):
        schema = self._schema()
        self.assertEqual(schema["$schema"], "https://json-schema.org/draft/2020-12/schema")
        self.assertEqual(schema["properties"]["service"]["const"], "mauxsi-desktop-sidecar")
        self.assertNotIn("token", schema["properties"])

    def test_handshake_do_arquivo_casa_com_schema(self):
        with open(self.handshake_file, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        erros = _validate(dados, self._schema())
        self.assertEqual(erros, [])
        self.assertEqual(set(dados), {
            "service", "version", "url", "pid", "started_at", "token_file",
        })

    def test_handshake_em_memoria_casa_com_schema(self):
        erros = _validate(self.handle.handshake.to_dict(), self._schema())
        self.assertEqual(erros, [])

    def test_token_do_arquivo_autoriza_a_ponte(self):
        # O handshake aponta para o arquivo; o token real fica só nele.
        with open(self.handshake_file, encoding="utf-8") as arquivo:
            dados = json.load(arquivo)
        self.assertEqual(dados["token_file"], os.path.abspath(self.token_file))
        token = read_token_file(dados["token_file"])
        self.assertGreaterEqual(len(token), 16)
        self.assertNotIn(token, json.dumps(dados))

    def test_validacao_rejeita_campos_extras_e_url_fora_de_loopback(self):
        schema = self._schema()
        base = self.handle.handshake.to_dict()
        com_extra = dict(base, token="vazou")
        self.assertTrue(_validate(com_extra, schema))
        com_url = dict(base, url="http://192.168.0.10:8765")
        self.assertTrue(_validate(com_url, schema))


if __name__ == "__main__":
    unittest.main(verbosity=2)
