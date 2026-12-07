"""PC-004.3 F09: auditoria persistente, hash chain, redaction e fail-closed."""
import errno
import json
import os
import sys
import tempfile
import unittest

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from contracts import Autonomy, Event, Risk, ToolCall, ToolSpec
from agent_core import AgentCore
from security import (
    AuditUnavailableError,
    PersistentAuditSink,
    PolicyEngine,
)
from tools import ToolManifest, ToolRegistry


def _registrar_ping(chamadas):
    registry = ToolRegistry()
    spec = ToolSpec("ping", "teste", "ping", Risk.READ, ("windows",))
    manifest = ToolManifest.from_spec(spec, source="test_pc0043_audit")

    def ping():
        chamadas.append("ping")
        return "pong"

    registry.register(spec, ping, manifest=manifest)
    return registry


class TestAuditoriaPersistente(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self._dir.name, "audit.jsonl")
        self.chamadas = []

    def tearDown(self):
        self._dir.cleanup()

    def _core(self, sink, *, require_audit=True):
        return AgentCore(
            _registrar_ping(self.chamadas),
            PolicyEngine(Autonomy.OBSERVADOR),
            sink=sink,
            require_audit=require_audit,
        )

    def test_persistencia_apos_reiniciar_o_agent_core(self):
        sink1 = PersistentAuditSink(self.path)
        core1 = self._core(sink1)
        self.assertTrue(core1.run_tool(ToolCall("ping")).ok)
        sink1.close()

        sink2 = PersistentAuditSink(self.path)
        core2 = self._core(sink2)
        self.assertTrue(core2.run_tool(ToolCall("ping")).ok)

        verificacao = sink2.verify()
        self.assertTrue(verificacao.ok, verificacao.error)
        self.assertEqual(verificacao.records, 6)
        self.assertEqual(len(self.chamadas), 2)

    def test_ordem_dos_eventos(self):
        sink = PersistentAuditSink(self.path)
        self._core(sink).run_tool(ToolCall("ping"))
        with open(self.path, encoding="utf-8") as arquivo:
            registros = [json.loads(linha) for linha in arquivo]
        self.assertEqual([r["seq"] for r in registros], [1, 2, 3])
        self.assertEqual(
            [r["type"] for r in registros],
            ["tool.requested", "policy.decided", "tool.completed"],
        )

    def test_hash_chain_valida(self):
        sink = PersistentAuditSink(self.path)
        self._core(sink).run_tool(ToolCall("ping"))
        self.assertTrue(sink.verify().ok)

    def test_alteracao_de_registro_e_detectada(self):
        sink = PersistentAuditSink(self.path)
        self._core(sink).run_tool(ToolCall("ping"))
        with open(self.path, "r", encoding="utf-8") as arquivo:
            conteudo = arquivo.read()
        with open(self.path, "w", encoding="utf-8") as arquivo:
            arquivo.write(conteudo.replace('"ping"', '"adulterado"'))
        self.assertFalse(sink.verify().ok)

    def test_registro_truncado_e_detectado(self):
        sink = PersistentAuditSink(self.path)
        self._core(sink).run_tool(ToolCall("ping"))
        with open(self.path, "r", encoding="utf-8") as arquivo:
            conteudo = arquivo.read()
        with open(self.path, "w", encoding="utf-8") as arquivo:
            arquivo.write(conteudo[:-5])
        self.assertFalse(sink.verify().ok)

    def test_falha_de_escrita_negada(self):
        class SinkFalha(PersistentAuditSink):
            def _write_line(self, linha):
                raise OSError(errno.EIO, "falha simulada")

        sink = SinkFalha(self.path)
        with self.assertRaises(AuditUnavailableError):
            sink.append(Event("tool.requested", {"x": 1}))

    def test_disco_sem_espaco_simulado(self):
        class SinkSemEspaco(PersistentAuditSink):
            def _write_line(self, linha):
                raise OSError(errno.ENOSPC, "disco cheio")

        sink = SinkSemEspaco(self.path)
        with self.assertRaises(AuditUnavailableError):
            sink.append(Event("tool.requested", {"x": 1}))

    def test_redaction_de_segredos(self):
        sink = PersistentAuditSink(self.path)
        sink.append(
            Event(
                "tool.failed",
                {
                    "reason": "token=abc123 password: hunter2",
                    "password": "hunter2",
                    "content": "conteudo integral do arquivo",
                    "args": {"path": "C:\\segredo.txt"},
                    "ok": True,
                },
            )
        )
        with open(self.path, encoding="utf-8") as arquivo:
            texto = arquivo.read()
        self.assertNotIn("hunter2", texto)
        self.assertNotIn("abc123", texto)
        self.assertNotIn("conteudo integral", texto)
        self.assertNotIn("C:\\\\segredo", texto)
        self.assertIn("[REDACTED]", texto)

    def test_rotacao_e_limite_de_arquivos(self):
        sink = PersistentAuditSink(
            self.path, max_bytes=300, max_files=3, retention_days=30
        )
        for indice in range(30):
            sink.append(Event("tool.test", {"n": indice}))
        arquivos = [
            nome
            for nome in os.listdir(self._dir.name)
            if nome.startswith("audit.jsonl")
        ]
        self.assertGreaterEqual(len(arquivos), 2)
        self.assertLessEqual(len(arquivos), 4)  # atual + ate 3 rotacionados
        self.assertTrue(sink.verify().ok, sink.verify().error)

    def test_limite_por_numero_de_registros(self):
        sink = PersistentAuditSink(
            self.path, max_bytes=10_000_000, max_records=2, max_files=3
        )
        for indice in range(5):
            sink.append(Event("tool.test", {"n": indice}))
        with open(self.path, encoding="utf-8") as arquivo:
            atuais = [linha for linha in arquivo if linha.strip()]
        self.assertLessEqual(len(atuais), 2)
        self.assertTrue(sink.verify().ok)

    def test_sink_indisponivel_antes_nao_executa(self):
        class SinkIndisponivel:
            def append(self, event):
                raise RuntimeError("indisponivel")

            def verify(self):
                return None

            def close(self):
                pass

        core = self._core(SinkIndisponivel())
        resultado = core.run_tool(ToolCall("ping"))
        self.assertFalse(resultado.ok)
        self.assertIn("auditoria", resultado.error)
        self.assertEqual(self.chamadas, [])

    def test_sink_indisponivel_depois_executa_e_sinaliza(self):
        class SinkFalhaDepois:
            def __init__(self):
                self.chamadas = 0

            def append(self, event):
                self.chamadas += 1
                if self.chamadas >= 3:
                    raise RuntimeError("falha depois da execucao")

            def verify(self):
                return None

            def close(self):
                pass

        core = self._core(SinkFalhaDepois())
        resultado = core.run_tool(ToolCall("ping"))
        self.assertFalse(resultado.ok)
        self.assertEqual(resultado.output, "pong")
        self.assertIn("auditoria", resultado.error)
        self.assertEqual(self.chamadas, ["ping"])

    def test_auditoria_obrigatoria_sem_sink_falha_na_construcao(self):
        with self.assertRaises(AuditUnavailableError):
            AgentCore(
                _registrar_ping(self.chamadas),
                PolicyEngine(Autonomy.OBSERVADOR),
                require_audit=True,
            )

    def test_eventos_em_memoria_nao_sao_lista_mutavel_oficial(self):
        sink = PersistentAuditSink(self.path)
        core = self._core(sink)
        core.run_tool(ToolCall("ping"))
        self.assertIsInstance(core.events, tuple)
        with self.assertRaises(AttributeError):
            core.events.append("x")  # type: ignore[attr-defined]

    def test_escrita_parcial_marca_sink_indisponivel(self):
        class SinkParcial(PersistentAuditSink):
            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                self._falhou = False

            def _write_line(self, linha):
                with open(self.path, "a", encoding="utf-8") as arquivo:
                    arquivo.write(linha[: max(1, len(linha) // 2)])
                if not self._falhou:
                    self._falhou = True
                    raise OSError(errno.EIO, "falha apos escrita parcial")

        sink = SinkParcial(self.path)
        with self.assertRaises(AuditUnavailableError):
            sink.append(Event("tool.requested", {"x": 1}))
        with self.assertRaises(AuditUnavailableError):
            sink.append(Event("tool.requested", {"x": 2}))
        self.assertFalse(sink.verify().ok)


if __name__ == "__main__":
    unittest.main(verbosity=2)
