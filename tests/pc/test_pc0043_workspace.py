"""PC-004.3 F05: workspace dedicado e suficientemente especifico."""
import os
import platform
import subprocess
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from security import PolicyConfigurationError, WorkspacePolicy

WINDOWS = platform.system() == "Windows"
HOME = os.path.expanduser("~")


def _criar_junction(link, alvo):
    if not WINDOWS:
        return False
    resultado = subprocess.run(
        ["cmd", "/c", "mklink", "/J", link, alvo],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return resultado.returncode == 0 and os.path.isdir(link)


class TestEspecificidadeDoWorkspace(unittest.TestCase):
    def _rejeita(self, raiz, *, allow_broad=False):
        with self.assertRaises(PolicyConfigurationError):
            WorkspacePolicy([raiz], allow_broad=allow_broad)

    def _aceita(self, raiz, *, allow_broad=False):
        policy = WorkspacePolicy([raiz], allow_broad=allow_broad)
        self.assertTrue(policy.configured)
        return policy

    def test_rejeita_raiz_de_unidade(self):
        for raiz in ("C:\\", "D:\\"):
            with self.subTest(raiz=raiz):
                self._rejeita(raiz)

    def test_rejeita_unc(self):
        for raiz in (r"\\servidor\share", r"\\?\UNC\servidor\share"):
            with self.subTest(raiz=raiz):
                self._rejeita(raiz)

    def test_rejeita_diretorios_de_sistema(self):
        for raiz in (
            r"C:\Windows",
            r"C:\Windows\System32",
            r"C:\Program Files",
            r"C:\Program Files (x86)",
            r"C:\ProgramData",
        ):
            if not os.path.isdir(raiz):
                continue
            with self.subTest(raiz=raiz):
                self._rejeita(raiz)

    def test_rejeita_home_e_documentos(self):
        for raiz in (
            HOME,
            os.path.join(HOME, "Documents"),
            os.path.join(HOME, "Desktop"),
            os.path.join(HOME, "Downloads"),
            r"C:\Users",
        ):
            if not os.path.isdir(raiz):
                continue
            with self.subTest(raiz=raiz):
                self._rejeita(raiz)

    def test_rejeita_caminho_inexistente(self):
        with tempfile.TemporaryDirectory() as base:
            self._rejeita(os.path.join(base, "nao-existe", "sub"))

    @unittest.skipUnless(WINDOWS, "junction real requer Windows")
    def test_rejeita_junction_como_raiz(self):
        with tempfile.TemporaryDirectory() as base:
            alvo = os.path.join(base, "alvo")
            os.makedirs(alvo)
            link = os.path.join(base, "link")
            if not _criar_junction(link, alvo):
                self.skipTest("nao foi possivel criar junction real")
            self._rejeita(link)

    @unittest.skipUnless(WINDOWS, "symlink real requer Windows")
    def test_rejeita_symlink_como_raiz(self):
        with tempfile.TemporaryDirectory() as base:
            alvo = os.path.join(base, "alvo")
            os.makedirs(alvo)
            link = os.path.join(base, "link")
            try:
                os.symlink(alvo, link, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"symlink nao permitido: {exc}")
            self._rejeita(link)

    def test_rejeita_componentes_ambiguos(self):
        with tempfile.TemporaryDirectory() as base:
            self._rejeita(os.path.join(base, "sub", "..", "sub"))
            self._rejeita(os.path.join(base, "sub."))
            self._rejeita(os.path.join(base, "sub "))

    def test_aceita_diretorio_dedicado_com_espacos(self):
        with tempfile.TemporaryDirectory() as base:
            dedicado = os.path.join(base, "workspace dedicado", "projeto")
            os.makedirs(dedicado)
            self._aceita(dedicado)

    def test_aceita_workspace_de_desenvolvimento(self):
        self._aceita(os.getcwd())

    def test_allow_broad_explicito_permite_home(self):
        if not os.path.isdir(HOME):
            self.skipTest("home ausente")
        self._aceita(HOME, allow_broad=True)

    def test_allow_broad_nao_permite_raiz_de_unidade(self):
        self._rejeita("C:\\", allow_broad=True)

    def test_write_probe_ativo_recusa_workspace_invalido(self):
        from runtimes.desktop import run_workspace_write_probe

        with self.assertRaises(Exception):
            run_workspace_write_probe("C:\\")
        with self.assertRaises(Exception):
            run_workspace_write_probe("C:\\Windows\\System32")


if __name__ == "__main__":
    unittest.main(verbosity=2)
