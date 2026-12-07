"""PC-003: preservacao do caminho original no fluxo real do Runtime.

Estes testes usam ``default_context()``, ``WindowsRuntimeDiscovery`` e
``discover_capabilities()`` de verdade. Somente o ``lstat`` e o ``realpath``
sao observados/injetados quando o objetivo e provar a ordem da inspecao ou
simular uma corrida; a inicializacao do caminho nunca e simulada.
"""
import os
import platform
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if RAIZ not in sys.path:
    sys.path.insert(0, RAIZ)

from runtimes.desktop import (
    CapabilityStatus,
    WindowsRuntimeDiscovery,
    default_context,
    discover_capabilities,
)

WINDOWS = platform.system() == "Windows"


def _criar_junction(link, alvo):
    """Cria uma junction real (reparse point) sem exigir privilegio de symlink."""
    if not WINDOWS:
        return False
    resultado = subprocess.run(
        ["cmd", "/c", "mklink", "/J", link, alvo],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return resultado.returncode == 0 and os.path.isdir(link)


def _probes(diretorio):
    try:
        return [
            nome for nome in os.listdir(diretorio)
            if nome.startswith(".mauxsi-probe-")
        ]
    except OSError:
        return []


class TestPreservacaoDoCaminho(unittest.TestCase):
    def test_default_context_preserva_original_expandido_e_candidato(self):
        with tempfile.TemporaryDirectory() as raiz:
            alvo = os.path.join(raiz, "alvo")
            os.makedirs(alvo)
            bruto = os.path.join(alvo, "..", "alvo")

            ctx = default_context(workspace=bruto, probe_versions=False)

            self.assertEqual(ctx.workspace_original, bruto)
            self.assertEqual(
                ctx.workspace_expanded,
                os.path.expandvars(os.path.expanduser(bruto)),
            )
            self.assertEqual(ctx.workspace_candidate, bruto)
            self.assertIn("..", ctx.workspace_candidate)
            # Prova que o candidato NAO e o resultado de normpath/abspath.
            self.assertNotEqual(ctx.workspace_candidate, os.path.normpath(bruto))

    def test_default_context_resolve_relativo_sem_normalizar_cedo(self):
        anterior = os.getcwd()
        with tempfile.TemporaryDirectory() as pasta:
            pai = os.path.dirname(pasta)
            nome = os.path.basename(pasta)
            bruto = os.path.join(nome, "..", nome)
            try:
                os.chdir(pai)
                ctx = default_context(workspace=bruto, probe_versions=False)
            finally:
                os.chdir(anterior)

            self.assertEqual(ctx.workspace_original, bruto)
            self.assertEqual(ctx.workspace_candidate, os.path.join(pai, bruto))
            self.assertIn("..", ctx.workspace_candidate)

    def test_caminho_absoluto_fluxo_real(self):
        with tempfile.TemporaryDirectory() as temporario:
            rel = discover_capabilities(workspace=temporario, probe_versions=False)
            cap = rel.get("workspace.writable")
            self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
            self.assertEqual(cap.evidence["workspace_original"], temporario)
            self.assertEqual(_probes(temporario), [])

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_link_seguido_de_ponto_ponto_no_fluxo_real(self):
        with tempfile.TemporaryDirectory() as raiz:
            alvo = os.path.join(raiz, "alvo")
            os.makedirs(alvo)
            link = os.path.join(raiz, "link")
            if not _criar_junction(link, alvo):
                self.skipTest("nao foi possivel criar junction real")

            bruto = os.path.join(link, "..")
            ctx = default_context(workspace=bruto, probe_versions=False)
            self.assertIn("..", ctx.workspace_candidate)
            self.assertEqual(os.path.normpath(ctx.workspace_candidate), raiz)

            inspecionados = []
            lstat_real = ctx.lstat

            def lstat_observador(caminho):
                inspecionados.append(caminho)
                return lstat_real(caminho)

            rel = WindowsRuntimeDiscovery(
                context=replace(ctx, lstat=lstat_observador)
            ).discover()
            cap = rel.get("workspace.writable")

            self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
            self.assertIn("junction", cap.reason)
            link_normalizado = os.path.normcase(os.path.normpath(link))
            vistos = [
                os.path.normcase(os.path.normpath(item))
                for item in inspecionados
            ]
            # Se o caminho tivesse sido normalizado cedo, ``link`` nao apareceria
            # na inspecao; o resultado seria o diretorio pai (seguro).
            self.assertIn(link_normalizado, vistos)
            self.assertEqual(
                os.path.normcase(cap.evidence["path_evidence"]["link_component"]),
                link_normalizado,
            )
            self.assertEqual(sorted(os.listdir(raiz)), sorted(["alvo", "link"]))
            self.assertEqual(os.listdir(alvo), [])

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_componente_intermediario_junction_fluxo_real(self):
        with tempfile.TemporaryDirectory() as raiz:
            alvo = os.path.join(raiz, "alvo")
            sub = os.path.join(alvo, "sub")
            os.makedirs(sub)
            link = os.path.join(raiz, "link")
            if not _criar_junction(link, alvo):
                self.skipTest("nao foi possivel criar junction real")

            caminho = os.path.join(link, "sub")
            rel = discover_capabilities(workspace=caminho, probe_versions=False)
            cap = rel.get("workspace.writable")

            self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
            self.assertIn(
                "link_component", cap.evidence["path_evidence"]
            )
            self.assertEqual(os.listdir(sub), [])

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_junction_apontando_para_diretorio_protegido(self):
        protegido = r"C:\Windows\System32"
        if not os.path.isdir(protegido):
            self.skipTest("diretorio protegido ausente neste host")
        with tempfile.TemporaryDirectory() as raiz:
            link = os.path.join(raiz, "link-system32")
            if not _criar_junction(link, protegido):
                self.skipTest("nao foi possivel criar junction real")

            rel = discover_capabilities(workspace=link, probe_versions=False)
            cap = rel.get("workspace.writable")

            self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
            self.assertTrue(
                "reparse" in cap.reason or "protegido" in cap.reason,
                cap.reason,
            )

    def test_variavel_de_ambiente_resolvida_fluxo_real(self):
        if WINDOWS:
            token = "%MAUXSI_PC003_WS%"
        else:
            token = "$MAUXSI_PC003_WS"
        with tempfile.TemporaryDirectory() as temporario:
            with patch.dict(os.environ, {"MAUXSI_PC003_WS": temporario}):
                ctx = default_context(workspace=token, probe_versions=False)
                self.assertEqual(ctx.workspace_original, token)
                self.assertEqual(
                    os.path.normcase(ctx.workspace_candidate),
                    os.path.normcase(temporario),
                )
                rel = WindowsRuntimeDiscovery(context=ctx).discover()
            cap = rel.get("workspace.writable")
            self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
            self.assertEqual(_probes(temporario), [])

    def test_variavel_de_ambiente_nao_resolvida_fluxo_real(self):
        if WINDOWS:
            token = "%MAUXSI_PC003_INEXISTENTE%\\workspace"
        else:
            token = "$MAUXSI_PC003_INEXISTENTE/workspace"

        rel = discover_capabilities(workspace=token, probe_versions=False)
        cap = rel.get("workspace.writable")

        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertIn("variavel", cap.reason.lower())

    @unittest.skipUnless(WINDOWS, "separadores alternativos sao do Windows")
    def test_separadores_alternativos_fluxo_real(self):
        with tempfile.TemporaryDirectory() as temporario:
            caminho = temporario.replace("\\", "/")
            rel = discover_capabilities(workspace=caminho, probe_versions=False)
            cap = rel.get("workspace.writable")
            self.assertEqual(cap.status, CapabilityStatus.AVAILABLE)
            self.assertEqual(_probes(temporario), [])

    @unittest.skipUnless(WINDOWS, "requer Windows real")
    def test_caminho_protegido_variacao_de_maiusculas_fluxo_real(self):
        caminho = "c:/WiNdOwS/SyStEm32"
        if not os.path.isdir(caminho):
            self.skipTest("diretorio protegido ausente neste host")

        rel = discover_capabilities(workspace=caminho, probe_versions=False)
        cap = rel.get("workspace.writable")

        self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
        self.assertIn("protegido", cap.reason)

    def test_componentes_inexistentes_fluxo_real(self):
        with tempfile.TemporaryDirectory() as raiz:
            caminho = os.path.join(raiz, "nao-existe", "sub")
            rel = discover_capabilities(workspace=caminho, probe_versions=False)
            self.assertEqual(
                rel.get("workspace.exists").status, CapabilityStatus.UNAVAILABLE
            )
            self.assertEqual(
                rel.get("workspace.writable").status,
                CapabilityStatus.UNAVAILABLE,
            )

    def test_workspace_alterado_entre_verificacao_e_escrita_fluxo_real(self):
        with tempfile.TemporaryDirectory() as raiz:
            realpath_real = os.path.realpath
            chamadas = {"total": 0}

            def realpath_variante(caminho):
                chamadas["total"] += 1
                if chamadas["total"] >= 2:
                    return os.path.join(raiz, "movido")
                return realpath_real(caminho)

            ctx = default_context(workspace=raiz, probe_versions=False)
            ctx = replace(ctx, realpath=realpath_variante)
            rel = WindowsRuntimeDiscovery(context=ctx).discover()
            cap = rel.get("workspace.writable")

            self.assertEqual(cap.status, CapabilityStatus.UNKNOWN)
            self.assertTrue(
                any(erro.error_type == "TOCTOU" for erro in rel.errors)
            )
            self.assertGreaterEqual(chamadas["total"], 2)
            self.assertEqual(_probes(raiz), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
