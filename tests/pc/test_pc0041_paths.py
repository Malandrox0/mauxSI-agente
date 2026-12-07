"""PC-004.1: regressao de C-04 e A-01 (PathSafetyChecker e workspace)."""
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from agent_core import AgentCore
from contracts import Autonomy, Risk, ToolCall, ToolSpec
from security import (
    SAFE,
    PolicyConfigurationError,
    PolicyEngine,
    WorkspacePolicy,
    validate_path,
)
from tools import (
    READ_FILE,
    READ_FILE_MANIFEST,
    ToolRegistry,
    create_read_file,
    default_registry,
)

WINDOWS = platform.system() == "Windows"


def _criar_junction(link, alvo):
    if not WINDOWS:
        return False
    resultado = subprocess.run(
        ["cmd", "/c", "mklink", "/J", link, alvo],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return resultado.returncode == 0 and os.path.isdir(link)


def _criar_symlink(link, alvo, diretorio=True):
    try:
        os.symlink(alvo, link, target_is_directory=diretorio)
        return True
    except OSError:
        return False


def _ler_com_registry(registry, path):
    core = AgentCore(registry, PolicyEngine(Autonomy.OBSERVADOR))
    return core.run_tool(ToolCall("read_file", {"path": path}))


class TestC04Canonicalizacao(unittest.TestCase):
    def test_ponto_final_no_windows_nao_e_seguro(self):
        for caminho in (
            r"C:\Windows.\win.ini",
            r"C:\Windows.\System32\drivers\etc\hosts",
        ):
            with self.subTest(caminho=caminho):
                resultado = validate_path(caminho, is_windows=True)
                self.assertNotEqual(resultado.status, SAFE, resultado.reason)

    def test_espaco_final_no_windows_nao_e_seguro(self):
        for caminho in (r"C:\Windows \win.ini", r"C:\Windows\System32 \x"):
            with self.subTest(caminho=caminho):
                resultado = validate_path(caminho, is_windows=True)
                self.assertNotEqual(resultado.status, SAFE, resultado.reason)

    def test_prefixo_estendido_protegido_nao_e_seguro(self):
        for caminho in (
            r"\\?\C:\Windows\System32\x",
            r"\\.\C:\Windows\System32\x",
        ):
            with self.subTest(caminho=caminho):
                resultado = validate_path(caminho, is_windows=True)
                self.assertNotEqual(resultado.status, SAFE, resultado.reason)

    def test_unc_e_relativo_ambiguo_nao_sao_seguros(self):
        for caminho in (
            r"\\server\share\Windows",
            r"\\?\UNC\server\share\Windows",
            r"C:Windows\System32",
            r"Windows\System32\x",
            "relative/file.txt",
        ):
            with self.subTest(caminho=caminho):
                resultado = validate_path(
                    caminho, is_windows=True, allow_relative=False
                )
                self.assertNotEqual(resultado.status, SAFE, resultado.reason)

    def test_caminho_seguro_e_aceito(self):
        with tempfile.TemporaryDirectory() as raiz:
            arquivo = os.path.join(raiz, "ok.txt")
            with open(arquivo, "w", encoding="utf-8") as f:
                f.write("ok")
            resultado = validate_path(arquivo)
            self.assertEqual(resultado.status, SAFE, resultado.reason)
            self.assertEqual(
                os.path.normcase(resultado.resolved),
                os.path.normcase(arquivo),
            )

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_junction_para_windows_nao_e_segura(self):
        if not os.path.isdir(r"C:\Windows"):
            self.skipTest("C:\\Windows ausente neste host")
        with tempfile.TemporaryDirectory() as raiz:
            link = os.path.join(raiz, "link-windows")
            if not _criar_junction(link, r"C:\Windows"):
                self.skipTest("nao foi possivel criar junction")
            alvo = os.path.join(link, "win.ini")
            resultado = validate_path(alvo)
            self.assertNotEqual(resultado.status, SAFE, resultado.reason)
            self.assertIn("reparse point", resultado.reason)

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_symlink_para_raiz_protegida_nao_e_seguro(self):
        if not os.path.isdir(r"C:\Windows"):
            self.skipTest("C:\\Windows ausente neste host")
        with tempfile.TemporaryDirectory() as raiz:
            link = os.path.join(raiz, "link-windows")
            if not _criar_symlink(link, r"C:\Windows", diretorio=True):
                self.skipTest("criacao de symlink nao permitida")
            resultado = validate_path(os.path.join(link, "win.ini"))
            self.assertNotEqual(resultado.status, SAFE, resultado.reason)

    def test_allow_missing_leaf_permite_apenas_folha(self):
        with tempfile.TemporaryDirectory() as raiz:
            novo = os.path.join(raiz, "novo.txt")
            resultado = validate_path(novo, allow_missing="leaf")
            self.assertEqual(resultado.status, SAFE, resultado.reason)
            self.assertFalse(resultado.evidence.get("exists", True))
            ausente_no_meio = os.path.join(raiz, "nao-existe", "novo.txt")
            resultado = validate_path(ausente_no_meio, allow_missing="leaf")
            self.assertNotEqual(resultado.status, SAFE, resultado.reason)

    def test_falha_de_resolucao_nao_vira_autorizacao(self):
        resultado = validate_path(
            r"C:\Windows\System32\x", is_windows=True, realpath=lambda p: (_ for _ in ()).throw(OSError("falha"))
        )
        self.assertNotEqual(resultado.status, SAFE)


class TestA01Workspace(unittest.TestCase):
    def test_leitura_dentro_do_workspace(self):
        with tempfile.TemporaryDirectory() as raiz:
            arquivo = os.path.join(raiz, "dentro.txt")
            with open(arquivo, "w", encoding="utf-8") as f:
                f.write("conteudo-permitido")
            resultado = _ler_com_registry(default_registry(workspace=raiz), arquivo)
            self.assertTrue(resultado.ok, resultado.error)
            self.assertEqual(resultado.output, "conteudo-permitido")

    def test_leitura_fora_do_workspace_e_negada_sem_abrir(self):
        with tempfile.TemporaryDirectory() as raiz:
            with tempfile.NamedTemporaryFile(
                "w", delete=False, suffix=".txt", encoding="utf-8"
            ) as externo:
                externo.write("segredo")
                nome_externo = externo.name
            try:
                with patch("builtins.open", side_effect=AssertionError("nao deveria abrir")):
                    resultado = _ler_com_registry(
                        default_registry(workspace=raiz), nome_externo
                    )
                self.assertFalse(resultado.ok)
                self.assertIn("fora do workspace", resultado.error)
            finally:
                os.unlink(nome_externo)

    def test_escape_por_ponto_ponto_e_negado(self):
        with tempfile.TemporaryDirectory() as pai:
            raiz = os.path.join(pai, "workspace")
            os.makedirs(raiz)
            segredo = os.path.join(pai, "segredo.txt")
            with open(segredo, "w", encoding="utf-8") as f:
                f.write("segredo")
            tentativa = os.path.join(raiz, "..", "segredo.txt")
            with patch("builtins.open", side_effect=AssertionError("nao deveria abrir")):
                resultado = _ler_com_registry(
                    default_registry(workspace=raiz), tentativa
                )
            self.assertFalse(resultado.ok)
            self.assertIn("fora do workspace", resultado.error)

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_escape_por_junction_e_negado(self):
        with tempfile.TemporaryDirectory() as raiz, tempfile.TemporaryDirectory() as fora:
            segredo = os.path.join(fora, "segredo.txt")
            with open(segredo, "w", encoding="utf-8") as f:
                f.write("segredo")
            link = os.path.join(raiz, "link")
            if not _criar_junction(link, fora):
                self.skipTest("nao foi possivel criar junction")
            tentativa = os.path.join(link, "segredo.txt")
            with patch("builtins.open", side_effect=AssertionError("nao deveria abrir")):
                resultado = _ler_com_registry(
                    default_registry(workspace=raiz), tentativa
                )
            self.assertFalse(resultado.ok)
            self.assertIn("reparse point", resultado.error)

    def test_workspace_ausente_nega_leitura(self):
        with tempfile.NamedTemporaryFile(
            "w", delete=False, suffix=".txt", encoding="utf-8"
        ) as arquivo:
            arquivo.write("x")
            nome = arquivo.name
        try:
            resultado = _ler_com_registry(default_registry(), nome)
            self.assertFalse(resultado.ok)
            self.assertIn("workspace", resultado.error)
        finally:
            os.unlink(nome)

    def test_workspace_invalido_falha_fechado(self):
        casos = [
            ["relativo"],
            [r"C:\Windows"],
        ]
        if WINDOWS and os.path.isdir(r"C:\Windows"):
            with tempfile.TemporaryDirectory() as raiz:
                link = os.path.join(raiz, "link-windows")
                if _criar_junction(link, r"C:\Windows"):
                    casos.append([link])
                with self.assertRaises(PolicyConfigurationError):
                    WorkspacePolicy(casos[0])
                with self.assertRaises(PolicyConfigurationError):
                    WorkspacePolicy(casos[1])
                if len(casos) == 3:
                    with self.assertRaises(PolicyConfigurationError):
                        WorkspacePolicy(casos[2])
                return
        for raizes in casos:
            with self.subTest(raizes=raizes):
                with self.assertRaises(PolicyConfigurationError):
                    WorkspacePolicy(raizes)

    def test_arquivo_protegido_e_negado_pelo_guard(self):
        with tempfile.TemporaryDirectory() as raiz:
            policy = WorkspacePolicy([raiz])
            ler = create_read_file(policy)
            with patch("builtins.open", side_effect=AssertionError("nao deveria abrir")):
                with self.assertRaises(PermissionError):
                    ler(r"C:\Windows\win.ini")
                with self.assertRaises(PermissionError):
                    ler(r"C:\Windows.\win.ini")
                with self.assertRaises(PermissionError):
                    ler(r"C:\Windows\System32\drivers\etc\hosts")

    def test_arquivo_ausente_nao_e_autorizado(self):
        with tempfile.TemporaryDirectory() as raiz:
            policy = WorkspacePolicy([raiz])
            resultado = policy.validate_read(os.path.join(raiz, "nao-existe.txt"))
            self.assertNotEqual(resultado.status, SAFE)

    def test_workspace_nao_configurado_nega_validacao(self):
        policy = WorkspacePolicy([])
        self.assertFalse(policy.configured)
        self.assertNotEqual(policy.validate_read("x").status, SAFE)
        self.assertNotEqual(policy.validate_write("x").status, SAFE)

    def test_escrita_leaf_segura_e_escape_negado(self):
        with tempfile.TemporaryDirectory() as raiz, tempfile.TemporaryDirectory() as fora:
            policy = WorkspacePolicy([raiz])
            dentro = policy.validate_write(os.path.join(raiz, "novo.txt"))
            self.assertEqual(dentro.status, SAFE, dentro.reason)
            escape = policy.validate_write(os.path.join(raiz, "..", "fora.txt"))
            self.assertNotEqual(escape.status, SAFE, escape.reason)
            escape_absoluto = policy.validate_write(os.path.join(fora, "fora.txt"))
            self.assertNotEqual(escape_absoluto.status, SAFE, escape_absoluto.reason)

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_workspace_com_junction_como_raiz_e_rejeitado(self):
        if not os.path.isdir(r"C:\Windows"):
            self.skipTest("C:\\Windows ausente neste host")
        with tempfile.TemporaryDirectory() as raiz:
            link = os.path.join(raiz, "link-windows")
            if not _criar_junction(link, r"C:\Windows"):
                self.skipTest("nao foi possivel criar junction")
            with self.assertRaises(PolicyConfigurationError):
                WorkspacePolicy([link])


class TestIntegracaoReadFile(unittest.TestCase):
    def test_read_file_continua_negando_protegido_na_politica(self):
        registro = ToolRegistry()
        registro.register(
            READ_FILE,
            lambda **kwargs: "nao deveria executar",
            manifest=READ_FILE_MANIFEST,
        )
        core = AgentCore(registro, PolicyEngine(Autonomy.TOTAL))
        resultado = core.run_tool(
            ToolCall("read_file", {"path": r"C:\Windows\System32\x"})
        )
        self.assertFalse(resultado.ok)
        self.assertIn("protegido", resultado.error)

if __name__ == "__main__":
    unittest.main(verbosity=2)
