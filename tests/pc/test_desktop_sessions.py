"""SEM-PC-02: store local de sessões/histórico."""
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

from apps.desktop.sessions import (
    SessionNotFoundError,
    SessionStore,
    SessionStoreError,
)


class TestSessionStore(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.root = os.path.join(self._dir.name, "sessions")
        self.store = SessionStore(self.root)

    def tearDown(self):
        self._dir.cleanup()

    def test_criar_listar_carregar(self):
        info = self.store.create("Minha sessão")
        self.assertTrue(info.session_id.startswith("s_"))
        self.assertEqual(info.title, "Minha sessão")
        self.assertEqual(info.message_count, 0)

        lista = self.store.list()
        self.assertEqual(len(lista), 1)
        self.assertEqual(lista[0].session_id, info.session_id)

        dados = self.store.load(info.session_id)
        self.assertEqual(dados["session"]["title"], "Minha sessão")
        self.assertEqual(dados["messages"], [])

    def test_append_atualiza_contagem_e_ordem(self):
        a = self.store.create("A")
        b = self.store.create("B")
        self.store.append_message(a.session_id, "user", "olá")
        mensagem = self.store.append_message(a.session_id, "assistant", "oi")

        dados = self.store.load(a.session_id)
        self.assertEqual(len(dados["messages"]), 2)
        self.assertEqual(dados["messages"][1]["content"], "oi")
        self.assertEqual(dados["messages"][1]["id"], mensagem["id"])

        # A ficou mais recente que B.
        self.assertEqual(self.store.list()[0].session_id, a.session_id)

    def test_rename_e_delete(self):
        info = self.store.create("Antigo")
        renomeada = self.store.rename(info.session_id, "  Novo   título  ")
        self.assertEqual(renomeada.title, "Novo título")
        self.assertEqual(self.store.load(info.session_id)["session"]["title"], "Novo título")

        self.store.delete(info.session_id)
        self.assertFalse(os.path.exists(info.path))
        with self.assertRaises(SessionNotFoundError):
            self.store.load(info.session_id)

    def test_sessao_inexistente(self):
        with self.assertRaises(SessionNotFoundError):
            self.store.load("s_nao_existe")
        with self.assertRaises(SessionNotFoundError):
            self.store.append_message("s_nao_existe", "user", "x")

    def test_ids_e_conteudos_invalidos(self):
        with self.assertRaises(SessionStoreError):
            self.store.load("../fora")
        with self.assertRaises(SessionStoreError):
            self.store.create(123)
        info = self.store.create()
        with self.assertRaises(SessionStoreError):
            self.store.append_message(info.session_id, "root", "x")
        with self.assertRaises(SessionStoreError):
            self.store.append_message(info.session_id, "user", 123)
        with self.assertRaises(SessionStoreError):
            self.store.append_message(info.session_id, "user", "x" * 70_000)

    def test_titulo_vazio_vira_padrao(self):
        info = self.store.create("   ")
        self.assertEqual(info.title, "Nova sessão")

    def test_arquivo_corrompido_nao_derruba_listagem(self):
        info = self.store.create("ok")
        with open(os.path.join(self.root, "s_corrompida.jsonl"), "w", encoding="utf-8") as f:
            f.write("{nao-e-json}\n")
        lista = self.store.list()
        self.assertEqual([i.session_id for i in lista], [info.session_id])
        with self.assertRaises(SessionStoreError):
            self.store.load("s_corrompida")

    def test_ficheiro_e_jsonl_com_header(self):
        info = self.store.create("header")
        with open(info.path, encoding="utf-8") as f:
            primeira = json.loads(f.readline())
        self.assertEqual(primeira["type"], "session")
        self.assertEqual(primeira["version"], 1)
        self.assertEqual(primeira["session_id"], info.session_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
