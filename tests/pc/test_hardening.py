"""PC-004.3: descoberta passiva, separacao de risco e probe ativo explicito."""
import os
import platform
import stat
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from runtimes.desktop import (
    CapabilityStatus,
    WindowsRuntimeDiscovery,
    default_context,
    discover_capabilities,
)
from runtimes.desktop.cli import main as cli_main

REPARSE = 0x400


def stat_fake(*, tipo="dir", reparse=False, symlink=False):
    if symlink:
        modo = stat.S_IFLNK | 0o777
    elif tipo == "file":
        modo = stat.S_IFREG | 0o666
    else:
        modo = stat.S_IFDIR | 0o777
    return SimpleNamespace(
        st_mode=modo,
        st_file_attributes=(REPARSE if reparse else 0),
    )


def lstat_padrao(caminho):
    nome = str(caminho).replace("/", "\\").rsplit("\\", 1)[-1]
    if nome.startswith(".mauxsi-probe-"):
        return stat_fake(tipo="file")
    return stat_fake(tipo="dir")


def contexto(workspace, **sobrescritas):
    base = default_context(workspace=None, probe_versions=False)
    base = replace(
        base,
        system_name="Windows",
        release="11",
        version="10.0.26200",
        machine="AMD64",
        platform_name="Windows-11",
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
        lstat=lstat_padrao,
        expandvars=lambda caminho: str(caminho),
    )
    return replace(base, **sobrescritas)


def relatorio(ctx):
    return WindowsRuntimeDiscovery(context=ctx).discover()


class TestDescobertaPassiva(unittest.TestCase):
    def test_symlink_apontando_para_diretorio_protegido(self):
        chamadas = []
        ctx = contexto(
            "C:\\workspace\\link",
            lstat=lambda caminho: stat_fake(symlink=True)
            if str(caminho).endswith("link")
            else stat_fake(tipo="dir"),
            realpath=lambda caminho: "C:\\Windows\\System32",
            writable=lambda caminho: chamadas.append(caminho) or True,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(chamadas, [])
        self.assertIn("reparse point", cap.reason)

    def test_junction_ou_reparse_point(self):
        chamadas = []
        ctx = contexto(
            "C:\\workspace",
            lstat=lambda caminho: stat_fake(reparse=True)
            if str(caminho).endswith("workspace")
            else stat_fake(tipo="dir"),
            writable=lambda caminho: chamadas.append(caminho) or True,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(chamadas, [])
        self.assertIn("junction", cap.reason)

    def test_componente_intermediario_que_e_link(self):
        chamadas = []
        ctx = contexto(
            "C:\\links\\workspace",
            lstat=lambda caminho: stat_fake(reparse=True)
            if str(caminho).lower() == "c:\\links"
            else stat_fake(tipo="dir"),
            writable=lambda caminho: chamadas.append(caminho) or True,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(chamadas, [])
        self.assertIn("link_component", cap.evidence["path_evidence"])

    def test_caminho_relativo_sem_escrita(self):
        anterior = os.getcwd()
        with tempfile.TemporaryDirectory() as pasta:
            pai = os.path.dirname(pasta)
            nome = os.path.basename(pasta)
            try:
                os.chdir(pai)
                rel = discover_capabilities(workspace=nome, probe_versions=False)
            finally:
                os.chdir(anterior)
            cap = rel.get("workspace.writable")
            self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
            self.assertEqual(cap.evidence["write_test"], "not_performed")
            self.assertEqual(
                [
                    item
                    for item in os.listdir(pasta)
                    if item.startswith(".mauxsi-probe-")
                ],
                [],
            )

    def test_caminho_normalizado_sem_escrita(self):
        with tempfile.TemporaryDirectory() as temporario:
            sub = os.path.join(temporario, "sub")
            os.makedirs(sub)
            caminho = os.path.join(sub, "..")
            rel = discover_capabilities(workspace=caminho, probe_versions=False)
            cap = rel.get("workspace.writable")
            self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
            self.assertEqual(cap.evidence["write_test"], "not_performed")
            self.assertEqual(
                [
                    nome
                    for nome in os.listdir(temporario)
                    if nome.startswith(".mauxsi-probe-")
                ],
                [],
            )

    def test_caminho_protegido_com_variacao_de_maiusculas(self):
        chamadas = []
        ctx = contexto(
            "c:\\WiNdOwS\\SyStEm32\\x",
            writable=lambda caminho: chamadas.append(caminho) or True,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(chamadas, [])
        self.assertIn("protegido", cap.reason)

    def test_caminho_semelhante_mas_nao_descendente(self):
        chamadas = []
        ctx = contexto(
            "C:\\WindowsApps\\workspace",
            writable=lambda caminho: chamadas.append(caminho) or True,
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(chamadas, ["C:\\WindowsApps\\workspace"])

    def test_link_seguido_de_ponto_ponto_nao_burla_a_protecao(self):
        ctx = contexto(
            "C:\\links\\..\\workspace",
            lstat=lambda caminho: stat_fake(reparse=True)
            if str(caminho).lower() == "c:\\links"
            else stat_fake(tipo="dir"),
        )
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertEqual(
            cap.evidence["path_evidence"]["link_component"].lower(), "c:\\links"
        )

    def test_variavel_de_ambiente_nao_resolvida(self):
        ctx = contexto("%MAUXSI_NAO_EXISTE%\\workspace")
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertIn("variavel", cap.reason)

    def test_permissao_de_escrita_negada(self):
        ctx = contexto("C:\\workspace", writable=lambda caminho: False)
        cap = relatorio(ctx).get("workspace.writable")
        self.assertEqual(cap.status, CapabilityStatus.REQUIRES_PERMISSION)
        self.assertEqual(cap.evidence["write_test"], "not_performed")

    def test_descoberta_passiva_nao_chama_write_probe_nem_run_command(self):
        def proibido(*args, **kwargs):
            raise AssertionError("descoberta passiva nao pode ter efeito colateral")

        with tempfile.TemporaryDirectory() as temporario:
            ctx = contexto(
                temporario,
                exists=os.path.exists,
                is_dir=os.path.isdir,
                is_symlink=os.path.islink,
                writable=lambda caminho: os.access(caminho, os.W_OK),
                write_probe=proibido,
                remove_file=proibido,
                run_command=proibido,
            )
            rel = WindowsRuntimeDiscovery(context=ctx).discover_passive()
            self.assertEqual(
                rel.get("workspace.writable").status, CapabilityStatus.AVAILABLE
            )
            self.assertEqual(os.listdir(temporario), [])

    def test_cli_passiva_nao_executa_nem_escreve(self):
        with tempfile.TemporaryDirectory() as temporario:
            with patch(
                "runtimes.desktop.probe_context.subprocess.run",
                side_effect=AssertionError("CLI passiva nao pode executar subprocesso"),
            ):
                codigo = cli_main(
                    ["--workspace", temporario, "--format", "json"]
                )
            self.assertEqual(codigo, 0)
            self.assertEqual(os.listdir(temporario), [])

    @unittest.skipUnless(platform.system() == "Windows", "requer Windows real")
    def test_symlink_real_quando_suportado(self):
        with tempfile.TemporaryDirectory() as alvo, tempfile.TemporaryDirectory() as pai:
            link = os.path.join(pai, "workspace-link")
            try:
                os.symlink(alvo, link, target_is_directory=True)
            except OSError as exc:
                self.skipTest(f"criacao de symlink nao permitida: {exc}")
            rel = discover_capabilities(workspace=link, probe_versions=False)
            cap = rel.get("workspace.writable")
            self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
            self.assertEqual(
                [n for n in os.listdir(alvo) if n.startswith(".mauxsi-probe-")],
                [],
            )


class TestSondagensExternas(unittest.TestCase):
    def test_subprocesso_nao_executado_por_padrao(self):
        with tempfile.TemporaryDirectory() as temporario:
            with patch(
                "runtimes.desktop.probe_context.subprocess.run",
                side_effect=AssertionError("subprocesso nao deveria executar"),
            ):
                rel = discover_capabilities(workspace=temporario)
            cap = rel.get("git")
            self.assertIn(
                cap.status,
                (CapabilityStatus.AVAILABLE, CapabilityStatus.UNAVAILABLE),
            )
            if cap.status == CapabilityStatus.AVAILABLE:
                self.assertEqual(
                    cap.metadata["version_reason"],
                    "sondagem de versao desabilitada",
                )
            self.assertFalse(rel.system.environment["version_probes_enabled"])

    def test_executavel_encontrado_sem_probe_nao_executa(self):
        chamadas = []
        ctx = contexto(
            "C:\\workspace",
            which=lambda nome: "C:\\fake\\git.exe" if nome == "git" else None,
            run_command=lambda argv: chamadas.append(argv) or "",
            probe_versions=False,
        )
        cap = relatorio(ctx).get("git")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(chamadas, [])
        self.assertEqual(
            cap.metadata["version_reason"], "sondagem de versao desabilitada"
        )

    def test_subprocesso_executado_somente_quando_habilitado(self):
        with tempfile.TemporaryDirectory() as temporario:
            ctx = default_context(workspace=temporario, probe_versions=True)
            ctx = replace(
                ctx,
                which=lambda nome: "C:\\fake\\git.exe" if nome == "git" else None,
            )
            concluido = subprocess.CompletedProcess(
                args=["git"],
                returncode=0,
                stdout=b"git version 2.43.0\n",
                stderr=b"",
            )
            with patch(
                "runtimes.desktop.probe_context.subprocess.run",
                return_value=concluido,
            ) as run:
                rel = WindowsRuntimeDiscovery(context=ctx).discover()
            self.assertTrue(run.called)
            self.assertEqual(rel.get("git").evidence["version"], "2.43.0")

    def test_timeout_e_registrado_sem_perder_a_ferramenta(self):
        def timeout(argv):
            raise subprocess.TimeoutExpired(cmd=argv, timeout=1)

        ctx = contexto(
            "C:\\workspace",
            probe_versions=True,
            which=lambda nome: "C:\\Git\\git.exe" if nome == "git" else None,
            run_command=timeout,
        )
        rel = relatorio(ctx)
        cap = rel.get("git")
        self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
        self.assertEqual(cap.evidence["version"], "unknown")
        self.assertTrue(any(e.error_type == "TimeoutExpired" for e in rel.errors))

    def test_executavel_ausente(self):
        cap = relatorio(contexto("C:\\workspace")).get("git")
        self.assertEqual(cap.status, CapabilityStatus.UNAVAILABLE)
        self.assertIsNone(cap.evidence["path"])

    def test_cli_nao_oferece_probe_ativo(self):
        from runtimes.desktop.cli import _build_parser

        args = _build_parser().parse_args([])
        self.assertFalse(hasattr(args, "probe_versions"))
        with self.assertRaises(SystemExit):
            _build_parser().parse_args(["--probe-versions"])
        args = _build_parser().parse_args(["--no-version-probes"])
        self.assertTrue(args.no_version_probes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
