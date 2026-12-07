"""PC-004.3 F03/F04: identidade por handle, hard links e TOCTOU."""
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

from security import (
    SAFE,
    FileIdentity,
    FileIdentityError,
    NativeFileAccessUnavailable,
    PathValidation,
    WorkspacePolicy,
    create_verified_temp_file,
    open_verified_read,
    read_file_verified,
    same_file_identity,
)
from security.file_access import _open_verified_posix

WINDOWS = platform.system() == "Windows"


def _workspace() -> str:
    base = tempfile.mkdtemp(prefix="pc0043-fi-", dir=os.environ.get("TEMP"))
    ws = os.path.join(base, "dedicated", "workspace")
    outside = os.path.join(base, "outside")
    os.makedirs(ws)
    os.makedirs(outside)
    return ws, outside


def _criar_junction(link, alvo):
    if not WINDOWS:
        return False
    resultado = subprocess.run(
        ["cmd", "/c", "mklink", "/J", link, alvo],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return resultado.returncode == 0 and os.path.isdir(link)


class TestIdentidadeDeArquivo(unittest.TestCase):
    def tearDown(self):
        for raiz in getattr(self, "_raizes", []):
            for root, dirs, files in os.walk(raiz, topdown=False):
                for nome in files:
                    try:
                        os.unlink(os.path.join(root, nome))
                    except OSError:
                        pass
                for nome in dirs:
                    try:
                        os.rmdir(os.path.join(root, nome))
                    except OSError:
                        pass
            try:
                os.rmdir(raiz)
            except OSError:
                pass

    def _setup(self):
        ws, outside = _workspace()
        self._raizes = [os.path.dirname(ws)]
        return ws, outside

    def test_arquivo_normal_dentro_do_workspace(self):
        ws, _ = self._setup()
        arquivo = os.path.join(ws, "normal.txt")
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write("conteudo-normal")
        policy = WorkspacePolicy([ws])
        self.assertEqual(read_file_verified(policy, arquivo, 100), "conteudo-normal")

    def test_hard_link_apontando_para_arquivo_externo(self):
        ws, outside = self._setup()
        segredo = os.path.join(outside, "segredo.txt")
        with open(segredo, "w", encoding="utf-8") as f:
            f.write("SEGREDO-EXTERNO")
        link = os.path.join(ws, "inocente.txt")
        os.link(segredo, link)
        policy = WorkspacePolicy([ws])
        with self.assertRaises(FileIdentityError):
            read_file_verified(policy, link, 100)

    def test_hard_link_com_conteudo_sensivel_nao_vaza(self):
        ws, outside = self._setup()
        segredo = os.path.join(outside, "segredo.txt")
        with open(segredo, "w", encoding="utf-8") as f:
            f.write("TOKEN-SUPER-SECRETO")
        link = os.path.join(ws, "inocente.txt")
        os.link(segredo, link)
        policy = WorkspacePolicy([ws])
        try:
            read_file_verified(policy, link, 100)
        except FileIdentityError as exc:
            self.assertNotIn("TOKEN-SUPER-SECRETO", str(exc))
        else:
            self.fail("hard link deveria ser negado")

    def test_hard_link_dentro_do_mesmo_workspace_tambem_e_negado(self):
        ws, _ = self._setup()
        original = os.path.join(ws, "original.txt")
        with open(original, "w", encoding="utf-8") as f:
            f.write("x")
        link = os.path.join(ws, "link.txt")
        os.link(original, link)
        policy = WorkspacePolicy([ws])
        with self.assertRaises(FileIdentityError):
            read_file_verified(policy, link, 100)

    @unittest.skipUnless(WINDOWS, "symlink real requer Windows")
    def test_symlink_e_negado(self):
        ws, outside = self._setup()
        segredo = os.path.join(outside, "segredo.txt")
        with open(segredo, "w", encoding="utf-8") as f:
            f.write("x")
        link = os.path.join(ws, "link.txt")
        try:
            os.symlink(segredo, link)
        except OSError as exc:
            self.skipTest(f"symlink nao permitido: {exc}")
        policy = WorkspacePolicy([ws])
        with self.assertRaises(PermissionError):
            read_file_verified(policy, link, 100)

    @unittest.skipUnless(WINDOWS, "junction real requer Windows")
    def test_junction_e_negada(self):
        ws, _ = self._setup()
        alvo = os.path.join(os.path.dirname(ws), "alvo")
        os.makedirs(alvo)
        link = os.path.join(ws, "junction")
        if not _criar_junction(link, alvo):
            self.skipTest("nao foi possivel criar junction real")
        policy = WorkspacePolicy([ws])
        with self.assertRaises(PermissionError):
            read_file_verified(policy, link, 100)

    @unittest.skipUnless(WINDOWS, "teste de handle requer Windows")
    def test_toctou_troca_para_hardlink_externo(self):
        ws, outside = self._setup()
        arquivo = os.path.join(ws, "alvo.txt")
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write("seguro")
        segredo = os.path.join(outside, "segredo.txt")
        with open(segredo, "w", encoding="utf-8") as f:
            f.write("SEGREDO")

        class PoliticaTroca(WorkspacePolicy):
            def __init__(self):
                super().__init__([ws])
                self._trocou = False

            def validate_read(self, caminho):
                resultado = super().validate_read(caminho)
                if not self._trocou:
                    self._trocou = True
                    os.unlink(arquivo)
                    os.link(segredo, arquivo)
                return resultado

        with self.assertRaises(FileIdentityError):
            read_file_verified(PoliticaTroca(), arquivo, 100)

    @unittest.skipUnless(WINDOWS, "teste de handle requer Windows")
    def test_toctou_troca_para_symlink(self):
        ws, outside = self._setup()
        arquivo = os.path.join(ws, "alvo.txt")
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write("seguro")
        segredo = os.path.join(outside, "segredo.txt")
        with open(segredo, "w", encoding="utf-8") as f:
            f.write("SEGREDO")

        class PoliticaTroca(WorkspacePolicy):
            def __init__(self):
                super().__init__([ws])
                self._trocou = False

            def validate_read(self, caminho):
                resultado = super().validate_read(caminho)
                if not self._trocou:
                    self._trocou = True
                    os.unlink(arquivo)
                    os.symlink(segredo, arquivo)
                return resultado

        with self.assertRaises(PermissionError):
            read_file_verified(PoliticaTroca(), arquivo, 100)

    @unittest.skipUnless(WINDOWS, "teste de handle requer Windows")
    def test_arquivo_removido_durante_a_operacao(self):
        ws, _ = self._setup()
        arquivo = os.path.join(ws, "alvo.txt")
        with open(arquivo, "w", encoding="utf-8") as f:
            f.write("seguro")

        class PoliticaRemove(WorkspacePolicy):
            def __init__(self):
                super().__init__([ws])
                self._removeu = False

            def validate_read(self, caminho):
                resultado = super().validate_read(caminho)
                if not self._removeu:
                    self._removeu = True
                    os.unlink(arquivo)
                return resultado

        with self.assertRaises(OSError):
            read_file_verified(PoliticaRemove(), arquivo, 100)

    def test_file_id_divergente_e_detectado(self):
        ws, _ = self._setup()
        a = os.path.join(ws, "a.txt")
        b = os.path.join(ws, "b.txt")
        for caminho in (a, b):
            with open(caminho, "w", encoding="utf-8") as f:
                f.write("x")
        policy = WorkspacePolicy([ws])
        arquivo_a, id_a = open_verified_read(policy, a)
        arquivo_b, id_b = open_verified_read(policy, b)
        try:
            self.assertFalse(same_file_identity(id_a, id_b))
        finally:
            arquivo_a.close()
            arquivo_b.close()

    def test_file_id_igual_para_mesmo_arquivo(self):
        ws, _ = self._setup()
        caminho = os.path.join(ws, "a.txt")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("x")
        policy = WorkspacePolicy([ws])
        primeiro, id1 = open_verified_read(policy, caminho)
        segundo, id2 = open_verified_read(policy, caminho)
        try:
            self.assertTrue(same_file_identity(id1, id2))
        finally:
            primeiro.close()
            segundo.close()

    def test_plataforma_sem_suporte_falha_fechada(self):
        if not WINDOWS:
            self.skipTest("teste simula ausencia de /proc no Windows")

        class PoliticaFalsa:
            is_windows = False

            def validate_read(self, caminho):
                return PathValidation(SAFE, "ok", resolved=str(caminho))

        ws, _ = self._setup()
        caminho = os.path.join(ws, "a.txt")
        with open(caminho, "w", encoding="utf-8") as f:
            f.write("x")
        with self.assertRaises(NativeFileAccessUnavailable):
            _open_verified_posix(
                PoliticaFalsa(), caminho, flags=os.O_RDONLY
            )

    def test_write_probe_verificado_nao_deixa_residuo(self):
        ws, _ = self._setup()
        policy = WorkspacePolicy([ws])
        identidade = create_verified_temp_file(policy, ws, "probe")
        self.assertIsInstance(identidade, FileIdentity)
        self.assertEqual(identidade.links, 1)
        self.assertTrue(identidade.final_path.lower().endswith(".tmp"))
        self.assertEqual(os.listdir(ws), [])

    def test_write_probe_ativo_e_write_e_exige_aprovacao(self):
        from contracts import Autonomy, ToolCall
        from agent_core import AgentCore
        from security import PolicyEngine
        from tools import ToolRegistry
        from runtimes.desktop import (
            WORKSPACE_WRITE_PROBE_SPEC,
            register_workspace_write_probe,
            run_workspace_write_probe,
        )

        self.assertEqual(WORKSPACE_WRITE_PROBE_SPEC.risk.value, 2)  # Risk.WRITE
        with tempfile.TemporaryDirectory() as temporario:
            resultado = run_workspace_write_probe(temporario)
            self.assertTrue(resultado["ok"])
            self.assertEqual(resultado["write_test"], "verified_temporary_file")
            self.assertTrue(resultado["identity_verified"])
            self.assertEqual(os.listdir(temporario), [])

            registry = ToolRegistry()
            spec = register_workspace_write_probe(registry, temporario)
            self.assertEqual(spec.risk.value, 2)
            self.assertNotEqual(spec.name, "describe_capabilities")

            negado = AgentCore(
                registry,
                PolicyEngine(Autonomy.ASSISTIDO),
                approver=lambda spec, call: False,
            ).run_tool(ToolCall("workspace_write_probe"))
            self.assertFalse(negado.ok)
            self.assertEqual(os.listdir(temporario), [])

            aprovado = AgentCore(
                registry,
                PolicyEngine(Autonomy.ASSISTIDO),
                approver=lambda spec, call: True,
            ).run_tool(ToolCall("workspace_write_probe"))
            self.assertTrue(aprovado.ok)
            self.assertTrue(aprovado.output["ok"])
            self.assertEqual(os.listdir(temporario), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
