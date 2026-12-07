import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "packages"))
from contracts import *
from security import PolicyEngine
from tools import ToolManifest, default_registry
from agent_core import AgentCore

def tmpfile(text="olá", workspace=None):
    f = tempfile.NamedTemporaryFile(
        "w", delete=False, suffix=".txt", encoding="utf-8", dir=workspace
    )
    f.write(text); f.close(); return f.name

class T(unittest.TestCase):
    def setUp(self):
        self._workspace = tempfile.TemporaryDirectory()
        self.workspace = self._workspace.name

    def tearDown(self):
        self._workspace.cleanup()

    def core(self, level, **kw):
        return AgentCore(default_registry(workspace=self.workspace), PolicyEngine(level, **kw))

    def test_leitura_permitida_em_observador(self):
        r = self.core(Autonomy.OBSERVADOR).run_tool(
            ToolCall("read_file", {"path": tmpfile(workspace=self.workspace)})
        )
        self.assertTrue(r.ok); self.assertEqual(r.output, "olá")

    def test_caminho_protegido_negado_mesmo_no_total(self):
        r = self.core(Autonomy.TOTAL).run_tool(ToolCall("read_file", {"path": "/data/app/x"}))
        self.assertFalse(r.ok); self.assertIn("protegido", r.error)

    def test_ferramenta_desconhecida(self):
        self.assertFalse(self.core(Autonomy.TOTAL).run_tool(ToolCall("nada")).ok)

    def test_personalizado_padrao_nega(self):
        r = self.core(Autonomy.PERSONALIZADO).run_tool(
            ToolCall("read_file", {"path": tmpfile(workspace=self.workspace)})
        )
        self.assertFalse(r.ok)

    def test_personalizado_permite_categoria(self):
        c = self.core(Autonomy.PERSONALIZADO, custom={"arquivos": Decision.ALLOW})
        self.assertTrue(
            c.run_tool(
                ToolCall("read_file", {"path": tmpfile(workspace=self.workspace)})
            ).ok
        )

    def test_eventos_emitidos(self):
        c = self.core(Autonomy.OBSERVADOR)
        c.run_tool(
            ToolCall("read_file", {"path": tmpfile(workspace=self.workspace)})
        )
        self.assertEqual(
            [e.type for e in c.events],
            ["tool.requested", "policy.decided", "tool.completed"],
        )
        decisao = [e for e in c.events if e.type == "policy.decided"][0]
        self.assertEqual(decisao.payload["decision"], Decision.ALLOW.value)
        self.assertIn("risk", decisao.payload)
        self.assertIn("platform", decisao.payload)

    def test_ask_com_aprovacao(self):
        from tools import ToolRegistry
        from contracts import ToolSpec, Risk
        reg = ToolRegistry()
        spec_w = ToolSpec("w", "arquivos", "", Risk.WRITE)
        reg.register(spec_w, lambda: "ok", manifest=ToolManifest.from_spec(spec_w))
        c = AgentCore(reg, PolicyEngine(Autonomy.ASSISTIDO), approver=lambda s, c: True)
        self.assertTrue(c.run_tool(ToolCall("w")).ok)
        c2 = AgentCore(reg, PolicyEngine(Autonomy.ASSISTIDO))
        self.assertFalse(c2.run_tool(ToolCall("w")).ok)

    def test_sessao_modos(self):
        s = Session("operar", ContextMode.SHARED, linked_session_id="abc")
        self.assertEqual(s.context_mode.value, "shared")

if __name__ == "__main__": unittest.main()
