"""PC-004.1.1: integridade do registro de ferramentas.

Estes testes usam ``ToolRegistry``, ``AgentCore`` e ``PolicyEngine`` reais.
Somente os cenarios de registry ausente/adulterado usam objetos de borda
explicitamente hostis, para provar que o AgentCore nao confia no chamador.
"""
import os
import sys
import unittest
from dataclasses import replace

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from agent_core import AgentCore
from contracts import (
    Autonomy,
    Decision,
    PolicyDecision,
    Risk,
    ToolCall,
    ToolSpec,
)
from security import PolicyEngine, current_platform
from tools import (
    RegisteredTool,
    RegistryIntegrityError,
    ToolManifest,
    ToolRegistry,
)

PLATAFORMA = current_platform()
OUTRA_PLATAFORMA = "android" if PLATAFORMA != "android" else "windows"


def _manifest(
    spec,
    *,
    reviewed=True,
    risk=None,
    platforms=None,
    name=None,
    source="teste",
):
    return ToolManifest(
        name=name if name is not None else spec.name,
        risk=risk if risk is not None else spec.risk,
        platforms=platforms if platforms is not None else spec.platforms,
        reviewed=reviewed,
        source=source,
    )


def _registrar(reg, spec, fn=None, **kwargs):
    if fn is None:
        fn = lambda **kw: "ok"  # noqa: E731
    reg.register(spec, fn, manifest=_manifest(spec, **kwargs))
    return fn


def _core(reg, level=Autonomy.OBSERVADOR, **kwargs):
    return AgentCore(reg, PolicyEngine(level), **kwargs)


class RegistrySemResolve:
    def __init__(self, spec, fn):
        self.spec, self.fn = spec, fn

    def get(self, name):
        return self.spec, self.fn


class RegistryResolveInvalido:
    def __init__(self, valor):
        self.valor = valor

    def resolve(self, name):
        return self.valor


class RegistryResolveQueFalha:
    def resolve(self, name):
        raise RegistryIntegrityError("snapshot corrompido")


class PolicyQueCorrompeRegistro:
    def __init__(self, reg, atributo="risk", valor=Risk.READ):
        self.reg, self.atributo, self.valor = reg, atributo, valor

    def evaluate(self, spec, call):
        snapshot = self.reg.resolve("t")
        object.__setattr__(snapshot, self.atributo, self.valor)
        return PolicyDecision(Decision.ALLOW, "ALLOW emitido pelo teste")


class PolicyQueRemoveRegistro:
    def __init__(self, reg):
        self.reg = reg

    def evaluate(self, spec, call):
        self.reg._tools.pop("t", None)
        return PolicyDecision(Decision.ALLOW, "ALLOW emitido pelo teste")


class TestFaseAManifestoObrigatorio(unittest.TestCase):
    def test_registro_sem_manifesto_e_rejeitado(self):
        reg = ToolRegistry()
        chamadas = []
        with self.assertRaises(ValueError):
            reg.register(
                ToolSpec("t", "c", "", Risk.READ),
                lambda **kw: chamadas.append(kw) or "ok",
            )
        self.assertIsNone(reg.get_spec("t"))
        self.assertEqual(chamadas, [])

        resultado = _core(reg, Autonomy.TOTAL).run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_manifesto_nao_revisado_e_rejeitado(self):
        reg = ToolRegistry()
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registrar(reg, spec, reviewed=False)
        self.assertIsNone(reg.get_spec("t"))

    def test_manifesto_com_risco_diferente_e_rejeitado(self):
        reg = ToolRegistry()
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registrar(reg, spec, risk=Risk.WRITE)
        self.assertIsNone(reg.get_spec("t"))

    def test_manifesto_com_plataformas_diferentes_e_rejeitado(self):
        reg = ToolRegistry()
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registrar(reg, spec, platforms=("android",))
        self.assertIsNone(reg.get_spec("t"))

    def test_manifesto_com_nome_diferente_e_rejeitado(self):
        reg = ToolRegistry()
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registrar(reg, spec, name="outro")
        self.assertIsNone(reg.get_spec("t"))

    def test_metadados_invalidos_impedem_registro(self):
        casos = [
            ("", "c", "", Risk.READ, ("windows",)),
            (123, "c", "", Risk.READ, ("windows",)),
            ("t", "", "", Risk.READ, ("windows",)),
            ("t", 123, "", Risk.READ, ("windows",)),
            ("t", "c", "", "read", ("windows",)),
            ("t", "c", "", Risk.READ, None),
            ("t", "c", "", Risk.READ, ()),
            ("t", "c", "", Risk.READ, "windows"),
            ("t", "c", "", Risk.READ, (123,)),
            ("t", "c", "", Risk.READ, ("  ",)),
            ("t", "c", "", Risk.READ, ("windows", 1)),
        ]
        for nome, categoria, descricao, risco, plataformas in casos:
            with self.subTest(
                nome=nome, categoria=categoria, risco=risco,
                plataformas=plataformas,
            ):
                reg = ToolRegistry()
                spec = ToolSpec(nome, categoria, descricao, risco, plataformas)
                manifesto = ToolManifest(
                    "t", Risk.READ, ("windows", "android", "linux"), True
                )
                with self.assertRaises((ValueError, TypeError)):
                    reg.register(spec, lambda: "ok", manifest=manifesto)
                self.assertEqual(reg.list(), [])

    def test_reviewed_estrito_nao_aceita_truthy(self):
        for valor in (1, 0, "sim", None, "true"):
            with self.subTest(valor=repr(valor)):
                with self.assertRaises(ValueError):
                    ToolManifest("t", Risk.READ, ("windows",), valor)

    def test_manifesto_nao_pode_ser_substituido_por_tipo_arbitrario(self):
        reg = ToolRegistry()
        spec = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(TypeError):
            reg.register(spec, lambda: "ok", manifest=object())
        self.assertIsNone(reg.get_spec("t"))


class TestFaseBSnapshotImutavel(unittest.TestCase):
    def _registrado(self, risk=Risk.WRITE, platforms=("windows",)):
        spec = ToolSpec("t", "categoria", "descricao", risk, platforms)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        return reg, spec, chamadas

    def test_alterar_spec_original_nao_altera_snapshot(self):
        reg, spec, _ = self._registrado()
        spec.name = "renomeada"
        spec.category = "outra"
        spec.description = "alterada"
        spec.risk = Risk.READ
        spec.platforms = ("android",)

        snapshot = reg.resolve("t")
        self.assertEqual(snapshot.name, "t")
        self.assertEqual(snapshot.category, "categoria")
        self.assertEqual(snapshot.description, "descricao")
        self.assertEqual(snapshot.risk, Risk.WRITE)
        self.assertEqual(snapshot.platforms, ("windows",))
        self.assertEqual(snapshot.manifest.name, "t")
        self.assertEqual(snapshot.manifest.risk, Risk.WRITE)
        self.assertEqual(snapshot.manifest.platforms, ("windows",))

    def test_alterar_nome_do_spec_nao_renomeia_o_registro(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        spec.name = "outro"
        self.assertIsNone(reg.get_spec("outro"))
        self.assertEqual(reg.resolve("t").name, "t")

        core = _core(reg, Autonomy.TOTAL)
        self.assertTrue(core.run_tool(ToolCall("t")).ok)
        self.assertFalse(core.run_tool(ToolCall("outro")).ok)
        self.assertEqual(len(chamadas), 1)

    def test_alterar_plataformas_do_spec_nao_muda_a_execucao(self):
        if PLATAFORMA == "unknown":
            self.skipTest("plataforma desconhecida")
        spec = ToolSpec("t", "c", "", Risk.READ, (PLATAFORMA,))
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        spec.platforms = (OUTRA_PLATAFORMA,)
        self.assertEqual(reg.resolve("t").platforms, (PLATAFORMA,))

        resultado = _core(reg, Autonomy.TOTAL).run_tool(ToolCall("t"))
        self.assertTrue(resultado.ok, resultado.error)
        self.assertEqual(len(chamadas), 1)

    def test_get_spec_devolve_copia_independente(self):
        reg, _, _ = self._registrado()
        copia = reg.get_spec("t")
        self.assertFalse(hasattr(copia, "fn"))
        copia.name = "adulterada"
        copia.category = "adulterada"
        copia.description = "adulterada"
        copia.risk = Risk.READ
        copia.platforms = ("android",)

        snapshot = reg.resolve("t")
        self.assertEqual(snapshot.name, "t")
        self.assertEqual(snapshot.category, "categoria")
        self.assertEqual(snapshot.description, "descricao")
        self.assertEqual(snapshot.risk, Risk.WRITE)
        self.assertEqual(snapshot.platforms, ("windows",))

        segunda = reg.get_spec("t")
        self.assertEqual(segunda.name, "t")
        self.assertEqual(segunda.risk, Risk.WRITE)
        self.assertEqual(segunda.platforms, ("windows",))

    def test_to_spec_devolve_copia_independente(self):
        reg, _, _ = self._registrado()
        snapshot = reg.resolve("t")
        copia = snapshot.to_spec()
        copia.risk = Risk.READ
        copia.platforms = ("android",)
        copia.name = "outra"
        self.assertEqual(snapshot.risk, Risk.WRITE)
        self.assertEqual(snapshot.platforms, ("windows",))
        self.assertEqual(snapshot.name, "t")

    def test_manifesto_do_registry_e_o_snapshot_revisado(self):
        reg, _, _ = self._registrado()
        self.assertIs(reg.manifest("t"), reg.resolve("t").manifest)
        self.assertEqual(reg.manifest("t").risk, Risk.WRITE)
        self.assertTrue(reg.manifest("t").reviewed)

    def test_list_devolve_somente_copias(self):
        reg, _, _ = self._registrado()
        copias = reg.list()
        self.assertEqual(len(copias), 1)
        copias[0].risk = Risk.READ
        self.assertEqual(reg.resolve("t").risk, Risk.WRITE)


class TestFaseCIntegridadeNoAgentCore(unittest.TestCase):
    def test_registry_sem_resolve_e_negado_sem_executar(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []
        reg = RegistrySemResolve(
            spec, lambda **kw: chamadas.append(kw) or "ok"
        )
        resultado = _core(reg, Autonomy.TOTAL).run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("registro inválido", resultado.error)

    def test_resolve_que_nao_devolve_snapshot_e_negado(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []
        core = _core(
            RegistryResolveInvalido((spec, lambda: chamadas.append(1))),
            Autonomy.TOTAL,
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("registro inválido", resultado.error)

    def test_resolve_que_falha_e_negado(self):
        chamadas = []
        core = _core(RegistryResolveQueFalha(), Autonomy.TOTAL)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_agent_core_desconfia_de_registry_que_devolve_snapshot_sem_revisao(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        snapshot = reg.resolve("t")
        adulterado = replace(
            snapshot,
            manifest=ToolManifest(
                "t", Risk.WRITE, ("windows", "android", "linux"), False
            ),
        )
        core = _core(RegistryResolveInvalido(adulterado), Autonomy.TOTAL)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("registro inválido", resultado.error)

    def test_agent_core_desconfia_de_fingerprint_adulterado(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        snapshot = reg.resolve("t")
        adulterado = replace(snapshot, fingerprint="0" * 64)
        core = _core(RegistryResolveInvalido(adulterado), Autonomy.TOTAL)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_revalidacao_detecta_risco_alterado_durante_a_politica(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        core = AgentCore(
            reg, PolicyQueCorrompeRegistro(reg, "risk", Risk.READ)
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("alterado", resultado.error)

    def test_revalidacao_detecta_plataforma_alterada_durante_a_politica(self):
        if PLATAFORMA == "unknown":
            self.skipTest("plataforma desconhecida")
        spec = ToolSpec("t", "c", "", Risk.READ, (PLATAFORMA,))
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        core = AgentCore(
            reg, PolicyQueCorrompeRegistro(reg, "platforms", (OUTRA_PLATAFORMA,))
        )
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_revalidacao_detecta_ferramenta_removida_durante_a_politica(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        core = AgentCore(reg, PolicyQueRemoveRegistro(reg))
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("alterado", resultado.error)

    def test_snapshot_interno_corrompido_e_negado_sem_executar(self):
        spec = ToolSpec("t", "c", "", Risk.WRITE)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        object.__setattr__(reg.resolve("t"), "risk", Risk.READ)
        with self.assertRaises(RegistryIntegrityError):
            reg.resolve("t")
        resultado = _core(reg, Autonomy.ASSISTIDO).run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_funcao_substituida_no_snapshot_e_negada(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        originais, inimigas = [], []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: originais.append(kw) or "ok")
        object.__setattr__(
            reg.resolve("t"),
            "fn",
            lambda **kw: inimigas.append(kw) or "inimiga",
        )
        core = _core(reg, Autonomy.TOTAL)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(originais, [])
        self.assertEqual(inimigas, [])

    def test_revisao_alterada_no_snapshot_e_negada(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        snapshot = reg.resolve("t")
        object.__setattr__(snapshot.manifest, "reviewed", False)
        core = _core(reg, Autonomy.TOTAL)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])


class TestFaseDRebaixamento(unittest.TestCase):
    def _snapshot_w(self, risk):
        spec = ToolSpec("t", "c", "", risk)
        chamadas = []
        reg = ToolRegistry()
        _registrar(reg, spec, lambda **kw: chamadas.append(kw) or "ok")
        return reg, spec, chamadas

    def test_rebaixar_write_para_read_nao_executa(self):
        reg, spec, chamadas = self._snapshot_w(Risk.WRITE)
        spec.risk = Risk.READ
        core = _core(reg, Autonomy.ASSISTIDO)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertEqual(reg.resolve("t").risk, Risk.WRITE)
        decidido = [e for e in core.events if e.type == "policy.decided"][0]
        self.assertEqual(decidido.payload["risk"], "WRITE")
        self.assertEqual(decidido.payload["decision"], Decision.ASK.value)

    def test_rebaixar_execute_para_read_nao_executa(self):
        reg, spec, chamadas = self._snapshot_w(Risk.EXECUTE)
        spec.risk = Risk.READ
        core = _core(reg, Autonomy.ASSISTIDO)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertEqual(reg.resolve("t").risk, Risk.EXECUTE)
        decidido = [e for e in core.events if e.type == "policy.decided"][0]
        self.assertEqual(decidido.payload["risk"], "EXECUTE")

    def test_rebaixar_snapshot_interno_para_read_e_negado(self):
        reg, _, chamadas = self._snapshot_w(Risk.WRITE)
        object.__setattr__(reg.resolve("t"), "risk", Risk.READ)
        core = _core(reg, Autonomy.ASSISTIDO)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_reregistrar_como_read_e_rejeitado_e_risco_original_permanece(self):
        reg, _, chamadas = self._snapshot_w(Risk.WRITE)
        novo = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registrar(reg, novo, lambda **kw: chamadas.append("novo") or "novo")
        self.assertEqual(reg.resolve("t").risk, Risk.WRITE)
        self.assertEqual(reg.manifest("t").risk, Risk.WRITE)
        core = _core(reg, Autonomy.ASSISTIDO)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])

    def test_reregistrar_mesmo_nome_e_rejeitado_mesmo_com_metadados_iguais(self):
        reg, _, chamadas = self._snapshot_w(Risk.READ)
        mesmo = ToolSpec("t", "c", "", Risk.READ)
        with self.assertRaises(ValueError):
            _registrar(reg, mesmo, lambda **kw: chamadas.append("novo") or "novo")
        self.assertEqual(reg.resolve("t").risk, Risk.READ)
        self.assertEqual(chamadas, [])

    def test_risco_efetivo_continua_sendo_o_revisado_apos_tentativas(self):
        reg, spec, chamadas = self._snapshot_w(Risk.EXECUTE)
        spec.risk = Risk.READ
        copia = reg.get_spec("t")
        copia.risk = Risk.READ
        with self.assertRaises(ValueError):
            _registrar(
                reg,
                ToolSpec("t", "c", "", Risk.READ),
                lambda **kw: chamadas.append("novo") or "novo",
            )
        snapshot = reg.resolve("t")
        self.assertEqual(snapshot.risk, Risk.EXECUTE)
        self.assertEqual(snapshot.manifest.risk, Risk.EXECUTE)
        decisao = PolicyEngine(Autonomy.AVANCADO).evaluate(
            snapshot.to_spec(), ToolCall("t")
        )
        self.assertIn("EXECUTE", decisao.reason)

    def test_ferramenta_negada_nunca_e_chamada(self):
        reg, spec, chamadas = self._snapshot_w(Risk.WRITE)
        spec.risk = Risk.READ
        for core in (
            _core(reg, Autonomy.OBSERVADOR),
            _core(reg, Autonomy.ASSISTIDO),
        ):
            with self.subTest(autonomia=core.policy.level):
                resultado = core.run_tool(ToolCall("t"))
                self.assertFalse(resultado.ok)
                self.assertEqual(chamadas, [])

    def test_ferramenta_sem_manifesto_nao_executa(self):
        spec = ToolSpec("t", "c", "", Risk.READ)
        chamadas = []
        reg = ToolRegistry()
        with self.assertRaises(ValueError):
            reg.register(
                spec, lambda **kw: chamadas.append(kw) or "ok"
            )
        core = _core(reg, Autonomy.TOTAL)
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("desconhecida", resultado.error)


if __name__ == "__main__":
    unittest.main(verbosity=2)
