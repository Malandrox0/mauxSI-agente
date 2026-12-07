import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "packages"))
from contracts import *
from security import PolicyEngine
from tools import default_registry
from agent_core import AgentCore

def tmpfile(text="olá"):
    f = tempfile.NamedTemporaryFile("w", delete=False, suffix=".txt", encoding="utf-8")
    f.write(text); f.close(); return f.name

class T(unittest.TestCase):
    def core(self, level, **kw):
        return AgentCore(default_registry(), PolicyEngine(level, **kw))
    def test_leitura_permitida_em_observador(self):
        r = self.core(Autonomy.OBSERVADOR).run_tool(ToolCall("read_file", {"path": tmpfile()}))
        self.assertTrue(r.ok); self.assertEqual(r.output, "olá")
    def test_caminho_protegido_negado_mesmo_no_total(self):
        r = self.core(Autonomy.TOTAL).run_tool(ToolCall("read_file", {"path": "/data/app/x"}))
        self.assertFalse(r.ok); self.assertIn("protegido", r.error)
    def test_ferramenta_desconhecida(self):
        self.assertFalse(self.core(Autonomy.TOTAL).run_tool(ToolCall("nada")).ok)
    def test_personalizado_padrao_nega(self):
        r = self.core(Autonomy.PERSONALIZADO).run_tool(ToolCall("read_file", {"path": tmpfile()}))
        self.assertFalse(r.ok)
    def test_personalizado_permite_categoria(self):
        c = self.core(Autonomy.PERSONALIZADO, custom={"arquivos": Decision.ALLOW})
        self.assertTrue(c.run_tool(ToolCall("read_file", {"path": tmpfile()})).ok)
    def test_eventos_emitidos(self):
        c = self.core(Autonomy.OBSERVADOR)
        c.run_tool(ToolCall("read_file", {"path": tmpfile()}))
        self.assertEqual([e.type for e in c.events], ["tool.requested", "tool.completed"])
    def test_ask_com_aprovacao(self):
        from tools import ToolRegistry
        from contracts import ToolSpec, Risk
        reg = ToolRegistry(); reg.register(ToolSpec("w", "arquivos", "", Risk.WRITE), lambda: "ok")
        c = AgentCore(reg, PolicyEngine(Autonomy.ASSISTIDO), approver=lambda s, c: True)
        self.assertTrue(c.run_tool(ToolCall("w")).ok)
        c2 = AgentCore(reg, PolicyEngine(Autonomy.ASSISTIDO))
        self.assertFalse(c2.run_tool(ToolCall("w")).ok)
    def test_sessao_modos(self):
        s = Session("operar", ContextMode.SHARED, linked_session_id="abc")
        self.assertEqual(s.context_mode.value, "shared")
    def test_proprio_ambiente_no_android_nao_e_protegido(self):
        """No Termux o HOME/TMPDIR ficam em /data/data/com.termux (mesmo prefixo dos apps)."""
        from security import is_protected
        saved = {k: os.environ.get(k) for k in ("HOME", "TMPDIR", "PREFIX")}
        os.environ["HOME"] = "/data/data/com.termux/files/home"
        os.environ["TMPDIR"] = "/data/data/com.termux/files/usr/tmp"
        os.environ["PREFIX"] = "/data/data/com.termux/files/usr"
        try:
            self.assertFalse(is_protected("/data/data/com.termux/files/home/x.txt"))
            self.assertFalse(is_protected("/data/data/com.termux/files/usr/tmp/t1.txt"))
            self.assertTrue(is_protected("/data/data/com.outro.app/files/x"))
            self.assertTrue(is_protected("/data/app/com.outro/base.apk"))
            self.assertTrue(is_protected("/system/build.prop"))
        finally:
            for k, v in saved.items():
                if v is None: os.environ.pop(k, None)
                else: os.environ[k] = v

if __name__ == "__main__": unittest.main()
