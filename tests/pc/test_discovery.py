import json
import os
import platform
import stat
import sys
import tempfile
import unittest
from dataclasses import replace
from io import StringIO
from types import SimpleNamespace
from contextlib import redirect_stdout
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from runtimes.desktop import (
    Capability,
    CapabilityReport,
    CapabilityStatus,
    SystemInfo,
    WindowsRuntimeDiscovery,
    default_context,
    discover_capabilities,
)
from runtimes.desktop.cli import main as cli_main


def _lstat_simulado(caminho):
    nome = str(caminho).replace("/", "\\").rsplit("\\", 1)[-1]
    if ".mauxsi-probe-" in nome:
        return SimpleNamespace(st_mode=stat.S_IFREG, st_file_attributes=0)
    return SimpleNamespace(st_mode=stat.S_IFDIR, st_file_attributes=0)


def contexto(sistema="Windows", workspace=None, **sobrescritas):
    """Contexto simulado, deterministico e sem depender do host de CI."""
    base = default_context(workspace=None, probe_versions=False)
    base = replace(
        base,
        system_name=sistema,
        release="10.0",
        version="10.0.19045",
        machine="AMD64",
        platform_name="Windows-10",
        python_version="3.14.0",
        python_executable="C:\\Python\\python.exe",
        python_implementation="CPython",
        cwd="C:\\work",
        home="C:\\Users\\tester",
        workspace=workspace,
        detected_at="2026-01-01T00:00:00+00:00",
        probe_versions=False,
        which=lambda nome: None,
        exists=lambda caminho: True,
        is_dir=lambda caminho: True,
        is_symlink=lambda caminho: False,
        readable=lambda caminho: True,
        writable=lambda caminho: True,
        run_command=lambda argv: "",
        write_probe=lambda caminho: caminho + "\\.mauxsi-probe-1.tmp",
        remove_file=lambda caminho: None,
        realpath=lambda caminho: str(caminho),
        lstat=_lstat_simulado,
        expandvars=lambda caminho: str(caminho),
    )
    return replace(base, **sobrescritas)


def relatorio(ctx):
    return WindowsRuntimeDiscovery(context=ctx).discover()


class TestModelo(unittest.TestCase):
    def test_estrutura_do_capability_report(self):
        rel = relatorio(contexto(workspace="C:\\workspace"))
        dados = rel.to_dict()
        self.assertEqual(dados["schema_version"], "pc-windows-discovery/0.1")
        self.assertIn("system", dados)
        self.assertIn("summary", dados)
        self.assertIn("capabilities", dados)
        self.assertIn("errors", dados)
        self.assertTrue(dados["detected_at"])
        ids = [cap["id"] for cap in dados["capabilities"]]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertIn("os.windows", ids)
        self.assertIn("workspace.writable", ids)

    def test_estados_disponiveis_no_modelo(self):
        estados = [estado.value for estado in CapabilityStatus]
        self.assertEqual(
            estados,
            ["available", "unavailable", "requires_permission", "unknown"],
        )
        caps = [
            Capability("a", "A", CapabilityStatus.AVAILABLE),
            Capability("b", "B", "unavailable"),
            Capability("c", "C", CapabilityStatus.REQUIRES_PERMISSION),
            Capability("d", "D", CapabilityStatus.UNKNOWN),
        ]
        rel = CapabilityReport(
            schema_version="teste/1",
            detected_at="2026-01-01T00:00:00+00:00",
            system=SystemInfo("", "", "", "", "", "", "", ""),
            capabilities=caps,
        )
        self.assertEqual(len(rel.by_status(CapabilityStatus.UNKNOWN)), 1)
        self.assertTrue(rel.is_available("a"))
        self.assertFalse(rel.is_available("b"))
        self.assertIsNone(rel.get("inexistente"))

    def test_serializacao_json(self):
        rel = relatorio(contexto(workspace="C:\\workspace"))
        dados = json.loads(rel.to_json())
        self.assertIsInstance(dados["capabilities"], list)
        self.assertTrue(
            all(isinstance(cap["status"], str) for cap in dados["capabilities"])
        )
        self.assertIn("Windows", rel.to_text())


class TestDeteccao(unittest.TestCase):
    def test_identificacao_de_windows(self):
        cap = relatorio(contexto()).get("os.windows")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["architecture"], "AMD64")

    def test_identificacao_de_outro_sistema(self):
        cap = relatorio(contexto(sistema="Linux", machine="x86_64")).get("os.windows")
        self.assertEqual(cap.status, CapabilityStatus.UNAVAILABLE)
        self.assertIn("Linux", cap.reason)

    def test_versao_e_arquitetura(self):
        rel = relatorio(contexto())
        self.assertEqual(rel.get("os.version").status, CapabilityStatus.AVAILABLE)
        self.assertEqual(rel.get("os.architecture").status, CapabilityStatus.AVAILABLE)

    def test_versao_desconhecida_quando_ausente(self):
        ctx = contexto(version="", release="")
        self.assertEqual(
            relatorio(ctx).get("os.version").status, CapabilityStatus.UNKNOWN
        )

    def test_deteccao_de_python(self):
        cap = relatorio(contexto()).get("python")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["version"], "3.14.0")

    def test_deteccao_de_powershell_sem_executar_script(self):
        ctx = contexto(which=lambda nome: "C:\\PS\\powershell.exe" if nome == "powershell" else None)
        cap = relatorio(ctx).get("powershell")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["version"], "unknown")
        self.assertEqual(cap.metadata["version_status"], "unknown")
        self.assertEqual(
            cap.metadata["version_reason"], "sondagem de versao desabilitada"
        )

    def test_versao_do_powershell_com_argv_fixo(self):
        chamados = []

        def which(nome):
            return "C:\\PS\\powershell.exe" if nome == "powershell" else None

        def run(argv):
            chamados.append(argv)
            return "5.1.19041.1237\n"

        ctx = contexto(probe_versions=True, which=which, run_command=run)
        cap = relatorio(ctx).get("powershell")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["version"], "5.1.19041.1237")
        self.assertIn("-NoProfile", chamados[0])
        self.assertFalse(any(";" in arg for arg in chamados[0]))

    def test_deteccao_de_git(self):
        ctx = contexto(
            probe_versions=True,
            which=lambda nome: "C:\\Git\\git.exe" if nome == "git" else None,
            run_command=lambda argv: "git version 2.43.0\n",
        )
        cap = relatorio(ctx).get("git")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["version"], "2.43.0")

    def test_falha_na_versao_nao_esconde_a_ferramenta(self):
        def run(argv):
            raise RuntimeError("timeout simulado")

        ctx = contexto(
            probe_versions=True,
            which=lambda nome: "C:\\Git\\git.exe" if nome == "git" else None,
            run_command=run,
        )
        rel = relatorio(ctx)
        cap = rel.get("git")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.metadata["version_status"], "unknown")
        self.assertTrue(any(e.capability_id == "git" for e in rel.errors))

    def test_ferramentas_ausentes(self):
        rel = relatorio(contexto())
        for identificador in ("powershell", "git", "cmd"):
            with self.subTest(identificador=identificador):
                self.assertEqual(
                    rel.get(identificador).status, CapabilityStatus.UNAVAILABLE
                )

    def test_diretorios_inexistentes(self):
        ctx = contexto(workspace="C:\\ausente", exists=lambda caminho: False)
        rel = relatorio(ctx)
        self.assertEqual(
            rel.get("directories.user_home").status, CapabilityStatus.UNAVAILABLE
        )
        self.assertEqual(
            rel.get("workspace.exists").status, CapabilityStatus.UNAVAILABLE
        )

    def test_falta_de_permissao_de_leitura(self):
        def sem_permissao(caminho):
            raise PermissionError("acesso negado")

        ctx = contexto(workspace="C:\\workspace", readable=sem_permissao)
        rel = relatorio(ctx)
        self.assertEqual(
            rel.get("workspace.readable").status, CapabilityStatus.REQUIRES_PERMISSION
        )
        # A permissao de escrita e avaliada separadamente e nao realiza escrita.
        self.assertEqual(
            rel.get("workspace.writable").status, CapabilityStatus.AVAILABLE
        )

    def test_permissao_de_escrita_negada_nao_escreve(self):
        chamadas = []

        def negado(caminho):
            chamadas.append(caminho)
            return False

        ctx = contexto(workspace="C:\\workspace", writable=negado)
        rel = relatorio(ctx)
        cap = rel.get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.REQUIRES_PERMISSION)
        self.assertEqual(chamadas, ["C:\\workspace"])
        self.assertEqual(cap.evidence["write_test"], "not_performed")

    def test_leitura_negada_por_flag(self):
        ctx = contexto(workspace="C:\\workspace", readable=lambda caminho: False)
        self.assertEqual(
            relatorio(ctx).get("workspace.readable").status,
            CapabilityStatus.REQUIRES_PERMISSION,
        )

    def test_workspace_nao_configurado(self):
        rel = relatorio(contexto(workspace=None))
        for identificador in (
            "workspace.configured",
            "workspace.exists",
            "workspace.readable",
            "workspace.writable",
        ):
            with self.subTest(identificador=identificador):
                self.assertEqual(
                    rel.get(identificador).status, CapabilityStatus.UNAVAILABLE
                )

    def test_workspace_acessivel_sem_escrita(self):
        with tempfile.TemporaryDirectory() as temporario:
            chamadas = []
            ctx = contexto(
                workspace=temporario,
                exists=os.path.exists,
                is_dir=os.path.isdir,
                is_symlink=os.path.islink,
                writable=lambda caminho: os.access(caminho, os.W_OK),
                write_probe=lambda caminho: chamadas.append(caminho),
                remove_file=lambda caminho: chamadas.append(caminho),
            )
            rel = relatorio(ctx)
            gravavel = rel.get("workspace.writable")
            self.assertEqual(gravavel.status, CapabilityStatus.AVAILABLE)
            self.assertEqual(gravavel.evidence["write_test"], "not_performed")
            self.assertEqual(os.listdir(temporario), [])
            self.assertEqual(chamadas, [])

    def test_workspace_sem_permissao_de_escrita(self):
        removidos = []

        def negado(caminho):
            raise PermissionError("unidade protegida")

        ctx = contexto(
            workspace="C:\\workspace",
            writable=negado,
            remove_file=removidos.append,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.REQUIRES_PERMISSION)
        self.assertEqual(removidos, [])

    def test_erro_inesperado_durante_deteccao(self):
        def which(nome):
            if nome == "git":
                raise RuntimeError("falha interna simulada")
            return None

        rel = relatorio(contexto(which=which))
        self.assertEqual(rel.get("git").status, CapabilityStatus.UNKNOWN)
        self.assertTrue(any(e.capability_id == "git" for e in rel.errors))

    def test_comportamento_seguro_em_diretorio_protegido(self):
        chamados = []

        def writable(caminho):
            chamados.append(caminho)
            return True

        ctx = contexto(workspace="C:\\Windows\\System32", writable=writable)
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(chamados, [])

    def test_comportamento_seguro_com_symlink(self):
        chamados = []
        ctx = contexto(
            workspace="C:\\workspace",
            is_symlink=lambda caminho: True,
            writable=lambda caminho: chamados.append(caminho) or True,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(chamados, [])

    def test_falha_na_limpeza_nao_existe_na_descoberta_passiva(self):
        # A descoberta passiva nao cria arquivo, portanto nao ha limpeza.
        removidos = []
        rel = relatorio(
            contexto(
                workspace="C:\\workspace",
                remove_file=removidos.append,
            )
        )
        cap = rel.get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["write_test"], "not_performed")
        self.assertEqual(removidos, [])

    def test_workspace_por_variavel_de_ambiente(self):
        with tempfile.TemporaryDirectory() as temporario:
            with patch.dict(os.environ, {"MAUXSI_WORKSPACE": temporario}):
                ctx = default_context(probe_versions=False)
                self.assertEqual(ctx.workspace, os.path.abspath(temporario))

    @unittest.skipUnless(platform.system() == "Windows", "requer Windows real")
    def test_integracao_real_no_windows(self):
        with tempfile.TemporaryDirectory() as temporario:
            rel = discover_capabilities(workspace=temporario, probe_versions=False)
            self.assertEqual(rel.get("os.windows").status, CapabilityStatus.AVAILABLE)
            self.assertEqual(rel.get("python").status, CapabilityStatus.AVAILABLE)
            self.assertEqual(
                rel.get("workspace.writable").status, CapabilityStatus.AVAILABLE
            )
            self.assertEqual(os.listdir(temporario), [])


class TestCLI(unittest.TestCase):
    def test_cli_json(self):
        with tempfile.TemporaryDirectory() as temporario:
            saida = StringIO()
            with redirect_stdout(saida):
                codigo = cli_main(
                    [
                        "--workspace",
                        temporario,
                        "--format",
                        "json",
                        "--no-version-probes",
                    ]
                )
            self.assertEqual(codigo, 0)
            dados = json.loads(saida.getvalue())
            self.assertIn("capabilities", dados)

    def test_cli_texto(self):
        saida = StringIO()
        with redirect_stdout(saida):
            cli_main(["--format", "text", "--no-version-probes"])
        self.assertIn("RELATORIO DE CAPACIDADES", saida.getvalue())


if __name__ == "__main__":
    unittest.main(verbosity=2)
