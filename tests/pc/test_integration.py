import json
import os
import pathlib
import sys
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Autonomy, Decision, Risk, ToolCall, ToolSpec
from agent_core import AgentCore
from security import PolicyEngine
from tools import ToolManifest, ToolRegistry
from runtimes.desktop import (
    CAPABILITY_TOOL_SPEC,
    Capability,
    CapabilityReport,
    CapabilityStatus,
    SystemInfo,
    register_describe_capabilities,
)
from runtimes.desktop.integration import PERMISSION_NOTICE


def relatorio_fake():
    capacidades = [
        Capability(
            "powershell",
            "PowerShell",
            CapabilityStatus.AVAILABLE,
            description="PowerShell disponivel",
            reason="Executavel encontrado no PATH.",
            evidence={"path": "C:\\PS\\powershell.exe", "version": "unknown"},
        ),
        Capability(
            "workspace.writable",
            "Escrita no workspace",
            CapabilityStatus.AVAILABLE,
            description="Workspace gravavel",
            reason="Arquivo temporario proprio criado.",
            evidence={"path": "C:\\workspace"},
        ),
    ]
    return CapabilityReport(
        schema_version="pc-windows-discovery/0.1",
        detected_at="2026-01-01T00:00:00+00:00",
        system=SystemInfo(
            os_name="Windows",
            release="11",
            version="10.0.26200",
            architecture="AMD64",
            platform="Windows-11",
            python_version="3.14.0",
            python_executable="C:\\Python\\python.exe",
            python_implementation="CPython",
            workspace="C:\\workspace",
            detected_at="2026-01-01T00:00:00+00:00",
        ),
        capabilities=capacidades,
    )


class RuntimeFake:
    def __init__(self, report=None, erro=None):
        self.report = report or relatorio_fake()
        self.erro = erro
        self.calls = 0

    def discover(self):
        self.calls += 1
        if self.erro:
            raise self.erro
        return self.report

    def discover_passive(self):
        return self.discover()


def core_com_ferramenta(runtime=None, regulator=Autonomy.OBSERVADOR, **policy_kw):
    registry = ToolRegistry()
    register_describe_capabilities(registry, runtime=runtime or RuntimeFake())
    policy = PolicyEngine(regulator, **policy_kw)
    return AgentCore(registry, policy), registry


class TestFerramenta(unittest.TestCase):
    def test_registro_e_metadados(self):
        core, registry = core_com_ferramenta()
        encontrado = registry.get_spec("describe_capabilities")
        self.assertIsNotNone(encontrado)
        spec = encontrado
        self.assertEqual(spec.name, "describe_capabilities")
        self.assertEqual(spec.risk, Risk.READ)
        self.assertEqual(spec.category, "diagnostico")
        self.assertEqual(spec.platforms, ("windows",))
        self.assertIn("descoberta passiva", spec.description)
        self.assertIn("Nao cria", spec.description)
        self.assertFalse(hasattr(spec, "fn"))
        self.assertIn(CAPABILITY_TOOL_SPEC, registry.list())

    def test_retorno_estruturado_e_json(self):
        core, _ = core_com_ferramenta()
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.output["permission_notice"], PERMISSION_NOTICE)
        self.assertIn("report", resultado.output)
        dados = resultado.output["report"]
        self.assertEqual(dados["schema_version"], "pc-windows-discovery/0.1")
        self.assertEqual(len(dados["capabilities"]), 2)
        json.dumps(resultado.output)

    def test_consulta_de_capacidade_especifica(self):
        core, _ = core_com_ferramenta()
        resultado = core.run_tool(
            ToolCall("describe_capabilities", {"capability_id": "powershell"})
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(resultado.output["capability"]["id"], "powershell")
        self.assertNotIn("report", resultado.output)

    def test_capacidade_inexistente_e_chamada_invalida(self):
        core, _ = core_com_ferramenta()
        resultado = core.run_tool(
            ToolCall("describe_capabilities", {"capability_id": "nao_existe"})
        )
        self.assertFalse(resultado.ok)
        self.assertIn("desconhecida", resultado.error)

        resultado = core.run_tool(
            ToolCall("describe_capabilities", {"capability_id": 123})
        )
        self.assertFalse(resultado.ok)
        self.assertIn("string", resultado.error)

    def test_relatorio_e_cacheado(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        core.run_tool(ToolCall("describe_capabilities"))
        core.run_tool(ToolCall("describe_capabilities"))
        self.assertEqual(runtime.calls, 1)

    def test_falha_do_runtime_vira_toolresult_erro(self):
        runtime = RuntimeFake(erro=RuntimeError("falha simulada"))
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertFalse(resultado.ok)
        self.assertIn("falha simulada", resultado.error)
        self.assertIn("tool.failed", [evento.type for evento in core.events])


class TestPolitica(unittest.TestCase):
    def test_politica_permite(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertTrue(resultado.ok)
        self.assertEqual(runtime.calls, 1)
        tipos = [evento.type for evento in core.events]
        self.assertIn("tool.requested", tipos)
        self.assertIn("tool.completed", tipos)

    def test_politica_nega_e_nao_executa(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(
            runtime=runtime,
            regulator=Autonomy.PERSONALIZADO,
            custom={"diagnostico": Decision.DENY},
        )
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertFalse(resultado.ok)
        self.assertIn("negado", resultado.error)
        self.assertEqual(runtime.calls, 0)
        self.assertIn("tool.denied", [evento.type for evento in core.events])

    def test_politica_ask_com_aprovacao(self):
        runtime = RuntimeFake()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"diagnostico": Decision.ASK}
        )
        core = AgentCore(registry, policy, approver=lambda spec, call: True)
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertTrue(resultado.ok)
        self.assertEqual(runtime.calls, 1)
        self.assertIn("permission.asked", [e.type for e in core.events])

    def test_politica_ask_sem_aprovacao_nega(self):
        runtime = RuntimeFake()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"diagnostico": Decision.ASK}
        )
        core = AgentCore(registry, policy)
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertFalse(resultado.ok)
        self.assertEqual(runtime.calls, 0)

        tipos = [evento.type for evento in core.events]
        self.assertIn("permission.asked", tipos)
        self.assertIn("tool.denied", tipos)

    def test_caminho_bloqueado_e_negado_antes_da_execucao(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall(
                "describe_capabilities",
                {"path": "C:\\Windows\\System32\\qualquer.txt"},
            )
        )
        self.assertFalse(resultado.ok)
        self.assertIn("protegido", resultado.error)
        self.assertEqual(runtime.calls, 0)

    def test_ask_aprovado_conta_chamadas_reais(self):
        runtime = RuntimeFake()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"diagnostico": Decision.ASK}
        )
        aprovacoes = []

        def approver(spec, call):
            aprovacoes.append(call.tool)
            return True

        core = AgentCore(registry, policy, approver=approver)
        resultado = core.run_tool(ToolCall("describe_capabilities"))

        self.assertTrue(resultado.ok)
        self.assertEqual(runtime.calls, 1)
        self.assertEqual(aprovacoes, ["describe_capabilities"])

    def test_ask_negado_conta_chamadas_reais(self):
        runtime = RuntimeFake()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"diagnostico": Decision.ASK}
        )
        aprovacoes = []

        def approver(spec, call):
            aprovacoes.append(call.tool)
            return False

        core = AgentCore(registry, policy, approver=approver)
        resultado = core.run_tool(ToolCall("describe_capabilities"))

        self.assertFalse(resultado.ok)
        self.assertEqual(runtime.calls, 0)
        self.assertEqual(aprovacoes, ["describe_capabilities"])

    def test_deny_conta_chamadas_reais(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(
            runtime=runtime,
            regulator=Autonomy.PERSONALIZADO,
            custom={"diagnostico": Decision.DENY},
        )
        resultado = core.run_tool(ToolCall("describe_capabilities"))
        self.assertFalse(resultado.ok)
        self.assertEqual(runtime.calls, 0)

    def test_argumento_de_caminho_invalido_nao_executa(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall("describe_capabilities", {"path": 123})
        )
        self.assertFalse(resultado.ok)
        self.assertIn("inválido", resultado.error)
        self.assertEqual(runtime.calls, 0)

    def test_argumento_alternativo_protegido_nao_executa(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall(
                "describe_capabilities",
                {"target": "C:/Windows/System32/qualquer.txt"},
            )
        )
        self.assertFalse(resultado.ok)
        self.assertIn("protegido", resultado.error)
        self.assertEqual(runtime.calls, 0)

    def test_raiz_windows_protegida_nao_executa(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall(
                "describe_capabilities",
                {"path": "C:\\Windows\\arquivo.txt"},
            )
        )
        self.assertFalse(resultado.ok)
        self.assertIn("protegido", resultado.error)
        self.assertEqual(runtime.calls, 0)

    def test_caminho_relativo_windows_ambiguo_nao_executa(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall(
                "describe_capabilities",
                {"path": "Windows\\System32\\qualquer.txt"},
            )
        )
        self.assertFalse(resultado.ok)
        self.assertIn("ambíguo", resultado.error)
        self.assertEqual(runtime.calls, 0)

    def test_pathlike_protegido_em_argumento_alternativo_nao_executa(self):
        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall(
                "describe_capabilities",
                {
                    "target": pathlib.PureWindowsPath(
                        r"C:\Windows\System32\qualquer.txt"
                    )
                },
            )
        )
        self.assertFalse(resultado.ok)
        self.assertIn("protegido", resultado.error)
        self.assertEqual(runtime.calls, 0)

    def test_pathlike_convertido_uma_vez_pelo_agent_core(self):
        class PathLikeContador(os.PathLike):
            def __init__(self, caminho):
                self.caminho = caminho
                self.chamadas = 0

            def __fspath__(self):
                self.chamadas += 1
                return self.caminho

        execucoes = {"total": 0}
        registry = ToolRegistry()
        spec = ToolSpec("ferramenta_pathlike", "diagnostico", "", Risk.READ)

        def ferramenta(**kwargs):
            execucoes["total"] += 1
            return {"campos": sorted(kwargs)}

        registry.register(spec, ferramenta, manifest=ToolManifest.from_spec(spec))
        core = AgentCore(registry, PolicyEngine(Autonomy.TOTAL))

        objeto = PathLikeContador(r"C:\WindowsApps\seguro.txt")
        resultado = core.run_tool(
            ToolCall(
                "ferramenta_pathlike",
                {"path": objeto, "target": objeto},
            )
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(objeto.chamadas, 1)
        self.assertEqual(execucoes["total"], 1)

    def test_pathlike_com_conversao_invalida_nao_executa(self):
        class PathLikeFalha(os.PathLike):
            def __fspath__(self):
                raise RuntimeError("falha proposital")

        runtime = RuntimeFake()
        core, _ = core_com_ferramenta(runtime=runtime)
        resultado = core.run_tool(
            ToolCall("describe_capabilities", {"target": PathLikeFalha()})
        )
        self.assertFalse(resultado.ok)
        self.assertIn("inválido", resultado.error)
        self.assertEqual(runtime.calls, 0)


class TestPontaAPonta(unittest.TestCase):
    def test_fluxo_completo_agent_core_registry_policy_runtime(self):
        runtime = RuntimeFake()
        core, registry = core_com_ferramenta(runtime=runtime)
        self.assertIsNotNone(registry.get_spec("describe_capabilities"))

        resultado = core.run_tool(ToolCall("describe_capabilities"))

        self.assertTrue(resultado.ok)
        self.assertEqual(runtime.calls, 1)
        self.assertEqual(
            resultado.output["report"]["capabilities"][0]["id"], "powershell"
        )
        tipos = [evento.type for evento in core.events]
        self.assertIn("tool.requested", tipos)
        self.assertIn("tool.completed", tipos)

    def test_capacidade_available_nao_autoriza_execute(self):
        runtime = RuntimeFake()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        executou = []

        def run_powershell():
            executou.append("powershell")
            return "nao deveria executar"

        spec_powershell = ToolSpec(
            "run_powershell", "terminal", "Executa PowerShell", Risk.EXECUTE
        )
        registry.register(
            spec_powershell,
            run_powershell,
            manifest=ToolManifest.from_spec(spec_powershell),
        )
        core = AgentCore(registry, PolicyEngine(Autonomy.OBSERVADOR))

        descricao = core.run_tool(ToolCall("describe_capabilities"))
        execucao = core.run_tool(ToolCall("run_powershell"))

        self.assertTrue(descricao.ok)
        self.assertEqual(
            descricao.output["report"]["capabilities"][0]["status"], "available"
        )
        self.assertFalse(execucao.ok)
        self.assertIn("negado", execucao.error)
        self.assertEqual(executou, [])

    def test_capacidade_writable_nao_autoriza_write(self):
        runtime = RuntimeFake()
        registry = ToolRegistry()
        register_describe_capabilities(registry, runtime=runtime)
        escreveu = []
        spec_write = ToolSpec(
            "write_file", "arquivos", "Escreve arquivo", Risk.WRITE
        )
        registry.register(
            spec_write,
            lambda path="": escreveu.append(path) or "ok",
            manifest=ToolManifest.from_spec(spec_write),
        )
        core = AgentCore(registry, PolicyEngine(Autonomy.OBSERVADOR))

        descricao = core.run_tool(ToolCall("describe_capabilities"))
        escrita = core.run_tool(
            ToolCall("write_file", {"path": "C:\\workspace\\x.txt"})
        )

        self.assertTrue(descricao.ok)
        self.assertTrue(
            descricao.output["report"]["capabilities"][1]["id"]
            == "workspace.writable"
        )
        self.assertFalse(escrita.ok)
        self.assertEqual(escreveu, [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
