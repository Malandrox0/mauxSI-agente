#!/usr/bin/env python3
"""Testes das ferramentas de arquivos do runtime Android (Fase C2).

Rode no PC:
    python tests/cell/test_file_tools.py
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "packages"))
sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

from agent_core import AgentCore  # noqa: E402
from contracts import Autonomy, Risk, ToolCall  # noqa: E402
from security import PolicyEngine  # noqa: E402
from file_tools import SPECS, Trash, build_registry  # noqa: E402


class FileToolsTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = self._tmp.name
        self.box = os.path.join(self.root, "box")
        os.makedirs(self.box)
        self.trash = Trash(os.path.join(self.root, "trash"))
        self.registry = build_registry(self.trash)

    def tearDown(self):
        self._tmp.cleanup()

    # --- helpers ---------------------------------------------------------
    def core(self, level=Autonomy.TOTAL, approver=None):
        return AgentCore(self.registry, PolicyEngine(level), approver=approver)

    def call(self, tool, level=Autonomy.TOTAL, approver=None, **args):
        return self.core(level, approver).run_tool(ToolCall(tool, args))

    def p(self, *parts):
        return os.path.join(self.box, *parts)

    def make(self, name="a.txt", text="olá"):
        path = self.p(name)
        parent = os.path.dirname(path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        return path

    def read(self, path):
        with open(path, "r", encoding="utf-8") as f:
            return f.read()

    # --- leitura ---------------------------------------------------------
    def test_read_file(self):
        r = self.call("read_file", path=self.make(text="conteúdo"))
        self.assertTrue(r.ok)
        self.assertEqual(r.output, "conteúdo")

    def test_read_file_respeita_max_bytes(self):
        r = self.call("read_file", path=self.make(text="abcdef"), max_bytes=3)
        self.assertTrue(r.ok)
        self.assertEqual(r.output, "abc")

    def test_list_dir_mostra_arquivo_e_pasta(self):
        self.make("a.txt")
        os.makedirs(self.p("sub"))
        r = self.call("list_dir", path=self.box)
        self.assertTrue(r.ok)
        self.assertEqual(r.output["count"], 2)
        kinds = {e["name"]: e["kind"] for e in r.output["entries"]}
        self.assertEqual(kinds, {"a.txt": "file", "sub": "dir"})

    def test_search_text_encontra_linhas(self):
        self.make("a.txt", "primeira\nagulha aqui\noutra")
        self.make("b.txt", "nada")
        r = self.call("search_text", pattern="agulha", path=self.box)
        self.assertTrue(r.ok)
        self.assertEqual(len(r.output["matches"]), 1)
        self.assertEqual(r.output["matches"][0]["line"], 2)

    def test_search_text_respeita_include(self):
        self.make("a.txt", "agulha")
        self.make("b.md", "agulha")
        r = self.call("search_text", pattern="agulha", path=self.box, include="*.txt")
        self.assertTrue(r.ok)
        self.assertEqual([m["path"] for m in r.output["matches"]], [self.p("a.txt")])

    def test_search_text_ignora_binario(self):
        path = self.p("bin.dat")
        with open(path, "wb") as f:
            f.write(b"\x00\x01agulha\x00")
        r = self.call("search_text", pattern="agulha", path=self.box)
        self.assertTrue(r.ok)
        self.assertEqual(r.output["matches"], [])

    # --- escrita e desfazer ---------------------------------------------
    def test_write_cria_arquivo_e_undo_remove(self):
        path = self.p("novo.txt")
        r = self.call("write_file", path=path, content="texto")
        self.assertTrue(r.ok)
        self.assertEqual(self.read(path), "texto")
        undo_id = r.output["undo"]
        u = self.call("undo", entry=undo_id)
        self.assertTrue(u.ok)
        self.assertFalse(os.path.exists(path))
        self.assertEqual(self.trash.list(), [])

    def test_write_sobrescreve_e_undo_restaura(self):
        path = self.make(text="velho")
        r = self.call("write_file", path=path, content="novo")
        self.assertTrue(r.ok)
        self.assertEqual(self.read(path), "novo")
        u = self.call("undo", entry=r.output["undo"])
        self.assertTrue(u.ok)
        self.assertEqual(self.read(path), "velho")
        self.assertTrue(u.output["saved_current"])

    def test_undo_de_criacao_recusa_arquivo_modificado(self):
        path = self.p("novo.txt")
        r = self.call("write_file", path=path, content="texto")
        with open(path, "a", encoding="utf-8") as f:
            f.write(" editado")
        u = self.call("undo", entry=r.output["undo"])
        self.assertFalse(u.ok)
        self.assertIn("mudou", u.error)
        self.assertTrue(os.path.exists(path))
        forced = self.call("undo", entry=r.output["undo"], force=True)
        self.assertTrue(forced.ok)
        self.assertFalse(os.path.exists(path))

    def test_write_negado_no_observador(self):
        r = self.call("write_file", path=self.p("x.txt"), content="x", level=Autonomy.OBSERVADOR)
        self.assertFalse(r.ok)
        self.assertIn("negado", r.error)
        self.assertFalse(os.path.exists(self.p("x.txt")))

    def test_make_dir(self):
        target = self.p("a", "b")
        r = self.call("make_dir", path=target)
        self.assertTrue(r.ok)
        self.assertTrue(r.output["created"])
        self.assertTrue(os.path.isdir(target))
        again = self.call("make_dir", path=target)
        self.assertTrue(again.ok)
        self.assertFalse(again.output["created"])

    def test_copy_arquivo_e_pasta(self):
        src = self.make(text="A")
        dst = self.p("copia.txt")
        r = self.call("copy", src=src, dst=dst)
        self.assertTrue(r.ok)
        self.assertEqual(self.read(dst), "A")
        again = self.call("copy", src=src, dst=dst)
        self.assertFalse(again.ok)
        self.assertIn("existe", again.error)

        folder = self.p("pasta")
        os.makedirs(folder)
        self.make("pasta/f.txt", "F")
        r2 = self.call("copy", src=folder, dst=self.p("pasta2"))
        self.assertTrue(r2.ok)
        self.assertEqual(self.read(self.p("pasta2", "f.txt")), "F")

    def test_move_e_undo(self):
        src = self.make(text="A")
        dst = self.p("b.txt")
        r = self.call("move", src=src, dst=dst)
        self.assertTrue(r.ok)
        self.assertFalse(os.path.exists(src))
        self.assertEqual(self.read(dst), "A")
        u = self.call("undo", entry=r.output["undo"])
        self.assertTrue(u.ok)
        self.assertTrue(os.path.exists(src))
        self.assertFalse(os.path.exists(dst))

    def test_move_nao_sobrescreve_sem_flag(self):
        src = self.make("a.txt", "A")
        dst = self.make("b.txt", "B")
        r = self.call("move", src=src, dst=dst)
        self.assertFalse(r.ok)
        self.assertEqual(self.read(src), "A")
        self.assertEqual(self.read(dst), "B")

    def test_move_sobrescreve_guarda_backup(self):
        src = self.make("a.txt", "A")
        dst = self.make("b.txt", "B")
        r = self.call("move", src=src, dst=dst, overwrite=True)
        self.assertTrue(r.ok)
        self.assertEqual(self.read(dst), "A")
        self.assertTrue(r.output["backup"])
        self.call("undo", entry=r.output["undo"])
        self.assertTrue(os.path.exists(src))
        self.assertFalse(os.path.exists(dst))
        restored = self.call("undo", entry=r.output["backup"])
        self.assertTrue(restored.ok)
        self.assertEqual(self.read(dst), "B")

    def test_delete_negado_sem_aprovacao_no_assistido(self):
        path = self.make()
        r = self.call("delete", path=path, level=Autonomy.ASSISTIDO)
        self.assertFalse(r.ok)
        self.assertIn("negado", r.error)
        self.assertTrue(os.path.exists(path))

    def test_delete_aprovado_pede_permissao_e_undo_restaura(self):
        path = self.make(text="importante")
        core = self.core(Autonomy.ASSISTIDO, approver=lambda spec, call: True)
        r = core.run_tool(ToolCall("delete", {"path": path}))
        self.assertTrue(r.ok)
        self.assertIn("permission.asked", [e.type for e in core.events])
        self.assertFalse(os.path.exists(path))
        u = self.call("undo", entry=r.output["undo"])
        self.assertTrue(u.ok)
        self.assertEqual(self.read(path), "importante")

    def test_apagar_caminho_protegido_negado_ate_no_total(self):
        r = self.call("delete", path="/data/app/com.outro/base.apk")
        self.assertFalse(r.ok)
        self.assertIn("protegido", r.error)

    def test_copiar_caminho_protegido_negado(self):
        r = self.call("copy", src="/data/app/com.outro/base.apk", dst=self.p("x.apk"))
        self.assertFalse(r.ok)
        self.assertIn("protegido", r.error)

    def test_apagar_a_propria_lixeira_e_recusado(self):
        os.makedirs(self.trash.root)
        marker = os.path.join(self.trash.root, "marcador")
        with open(marker, "w", encoding="utf-8") as f:
            f.write("fica")
        r = self.call("delete", path=self.trash.root)
        self.assertFalse(r.ok)
        self.assertIn("raiz do ambiente", r.error)
        self.assertEqual(self.read(marker), "fica")

    def test_trash_list_mostra_entrada(self):
        path = self.make()
        r = self.call("delete", path=path)
        listing = self.call("trash_list")
        self.assertTrue(listing.ok)
        self.assertEqual(len(listing.output["entries"]), 1)
        self.assertEqual(listing.output["entries"][0]["original"], path)
        self.assertEqual(listing.output["entries"][0]["id"], r.output["trash"])

    def test_todas_as_ferramentas_declaram_risco(self):
        risks = {s.name: s.risk for s in SPECS}
        self.assertEqual(risks["read_file"], Risk.READ)
        self.assertEqual(risks["list_dir"], Risk.READ)
        self.assertEqual(risks["search_text"], Risk.READ)
        self.assertEqual(risks["trash_list"], Risk.READ)
        self.assertEqual(risks["write_file"], Risk.WRITE)
        self.assertEqual(risks["make_dir"], Risk.WRITE)
        self.assertEqual(risks["copy"], Risk.WRITE)
        self.assertEqual(risks["move"], Risk.WRITE)
        self.assertEqual(risks["delete"], Risk.DESTRUCTIVE)
        self.assertEqual(risks["undo"], Risk.DESTRUCTIVE)


if __name__ == "__main__":
    unittest.main()
