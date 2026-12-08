"""SEM-PC-04: ferramentas READ list_dir/search_text."""
import os
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from security import WorkspacePolicy
from apps.desktop.read_tools import create_list_dir, create_search_text


class TestReadTools(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.base = self._dir.name
        self.ws = os.path.join(self.base, "workspace")
        os.makedirs(os.path.join(self.ws, "sub"))
        with open(os.path.join(self.ws, "a.txt"), "w", encoding="utf-8") as f:
            f.write("linha alpha\nlinha beta\nALPHA maiúsculo\n")
        with open(os.path.join(self.ws, "sub", "b.txt"), "w", encoding="utf-8") as f:
            f.write("outro alpha\n")
        with open(os.path.join(self.ws, "bin.dat"), "wb") as f:
            f.write(b"\x00\x01alpha\x00")
        self.policy = WorkspacePolicy((self.ws,))
        self.list_dir = create_list_dir(self.policy)
        self.search = create_search_text(self.policy)

    def tearDown(self):
        self._dir.cleanup()

    def test_list_dir_ordena_dirs_primeiro(self):
        resultado = self.list_dir(self.ws)
        self.assertEqual(resultado["path"], os.path.abspath(self.ws))
        nomes = [e["name"] for e in resultado["entries"]]
        self.assertEqual(nomes[0], "sub")
        self.assertIn("a.txt", nomes)
        self.assertIn("bin.dat", nomes)
        tipos = {e["name"]: e["type"] for e in resultado["entries"]}
        self.assertEqual(tipos["sub"], "dir")
        self.assertEqual(tipos["a.txt"], "file")

    def test_list_dir_limite(self):
        resultado = self.list_dir(self.ws, max_entries=1)
        self.assertEqual(len(resultado["entries"]), 1)
        self.assertTrue(resultado["truncated"])

    def test_list_dir_fora_do_workspace_e_negado(self):
        with self.assertRaises(PermissionError):
            self.list_dir(self.base)

    def test_list_dir_arquivo_e_negado(self):
        with self.assertRaises(PermissionError):
            self.list_dir(os.path.join(self.ws, "a.txt"))

    def test_search_case_insensitive(self):
        resultado = self.search(self.ws, "alpha")
        linhas = {(os.path.basename(m["path"]), m["line"]) for m in resultado["matches"]}
        self.assertEqual(
            linhas,
            {("a.txt", 1), ("a.txt", 3), ("b.txt", 1)},
        )
        self.assertGreaterEqual(resultado["files_scanned"], 2)

    def test_search_case_sensitive(self):
        resultado = self.search(self.ws, "ALPHA", case_sensitive=True)
        self.assertEqual(len(resultado["matches"]), 1)
        self.assertEqual(resultado["matches"][0]["line"], 3)

    def test_search_ignora_binario(self):
        resultado = self.search(self.ws, "alpha")
        self.assertNotIn("bin.dat", {os.path.basename(m["path"]) for m in resultado["matches"]})

    def test_search_fora_do_workspace_e_negado(self):
        with self.assertRaises(PermissionError):
            self.search(self.base, "alpha")

    def test_search_pattern_invalido(self):
        with self.assertRaises(ValueError):
            self.search(self.ws, "")
        with self.assertRaises(ValueError):
            self.search(self.ws, "x" * 300)

    def test_search_limite_de_resultados(self):
        resultado = self.search(self.ws, "alpha", max_matches=1)
        self.assertEqual(len(resultado["matches"]), 1)
        self.assertTrue(resultado["truncated"])

    def test_symlink_e_negado_se_suportado(self):
        link = os.path.join(self.ws, "link.txt")
        destino = os.path.join(self.ws, "a.txt")
        try:
            os.symlink(destino, link)
        except (OSError, NotImplementedError):
            self.skipTest("symlink sem privilegio neste Windows")
        try:
            with self.assertRaises(PermissionError):
                self.list_dir(link)
        finally:
            os.unlink(link)


if __name__ == "__main__":
    unittest.main(verbosity=2)
