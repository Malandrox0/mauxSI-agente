"""PC-004.1: regressao de C-01, C-02, C-03, C-05 e M-01 (argumentos/politica)."""
import os
import pathlib
import sys
import types
import unittest
from collections import UserDict
from collections.abc import Mapping

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PACOTES = os.path.join(RAIZ, "packages")
for caminho in (RAIZ, PACOTES):
    if caminho not in sys.path:
        sys.path.insert(0, caminho)

from agent_core import AgentCore
from contracts import Autonomy, Decision, PolicyDecision, Risk, ToolCall, ToolSpec
from security import (
    PolicyConfigurationError,
    PolicyEngine,
    sanitize_arguments,
)
from tools import ToolManifest, ToolRegistry

PROTEGIDO = r"C:\Windows\System32\segredo.txt"
SEGURO = r"C:\WindowsApps\seguro.txt"


def avaliar(args, *, level=Autonomy.TOTAL, risk=Risk.WRITE, categoria="arquivos"):
    spec = ToolSpec("ferramenta", categoria, "", risk)
    return PolicyEngine(level).evaluate(spec, ToolCall("ferramenta", args))


def core_com_fake(nome="ferramenta", risk=Risk.READ, level=Autonomy.OBSERVADOR):
    registro = ToolRegistry()
    chamadas = []

    def fake(**kwargs):
        chamadas.append(kwargs)
        return {"ok": True}

    spec = ToolSpec(nome, "teste", "", risk)
    registro.register(spec, fake, manifest=ToolManifest.from_spec(spec))
    return AgentCore(registro, PolicyEngine(level)), chamadas


class MappingPersonalizado(Mapping):
    def __init__(self, dados):
        self._dados = dict(dados)

    def __getitem__(self, chave):
        return self._dados[chave]

    def __iter__(self):
        return iter(self._dados)

    def __len__(self):
        return len(self._dados)


class MappingQueFalha(Mapping):
    def __init__(self, dados=None):
        self._dados = dict(dados or {})

    def __getitem__(self, chave):
        raise RuntimeError("falha proposital")

    def __iter__(self):
        raise RuntimeError("falha proposital")

    def __len__(self):
        return 1


class StrStripEvasiva(str):
    def strip(self, *args, **kwargs):
        return ""


class StrStartswithEvasiva(str):
    def startswith(self, *args, **kwargs):
        return False


class PathLikeSequencia(os.PathLike):
    def __init__(self, caminhos):
        self.caminhos = list(caminhos)
        self.chamadas = 0

    def __fspath__(self):
        indice = min(self.chamadas, len(self.caminhos) - 1)
        self.chamadas += 1
        return self.caminhos[indice]


class PathLikeFalha(os.PathLike):
    def __init__(self):
        self.chamadas = 0

    def __fspath__(self):
        self.chamadas += 1
        raise RuntimeError("falha proposital")


class PathLikeContador(os.PathLike):
    def __init__(self, caminho):
        self.caminho = caminho
        self.chamadas = 0

    def __fspath__(self):
        self.chamadas += 1
        return self.caminho


class TestC01Mapping(unittest.TestCase):
    def test_userdict_com_caminho_protegido(self):
        resultado = avaliar(UserDict({"path": PROTEGIDO}))
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("protegido", resultado.reason)

    def test_mappingproxy_com_caminho_protegido(self):
        resultado = avaliar(types.MappingProxyType({"path": PROTEGIDO}))
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("protegido", resultado.reason)

    def test_mapping_personalizado_com_caminho_protegido(self):
        resultado = avaliar(MappingPersonalizado({"path": PROTEGIDO}))
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("protegido", resultado.reason)

    def test_mapping_que_falha_na_iteracao_e_negado(self):
        resultado = avaliar(MappingQueFalha({"path": "x"}))
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertTrue(
            "inspecion" in resultado.reason or "falha" in resultado.reason,
            resultado.reason,
        )

    def test_mapping_aninhado_e_chaves_sao_inspecionados(self):
        casos = [
            UserDict({"a": {"b": [PROTEGIDO]}}),
            UserDict({PROTEGIDO: "valor"}),
            MappingPersonalizado({"a": MappingPersonalizado({"b": PROTEGIDO})}),
        ]
        for args in casos:
            with self.subTest(args=args):
                self.assertEqual(avaliar(args).decision, Decision.DENY)

    def test_agent_core_nao_executa_com_mapping_nao_dict(self):
        for args in (
            UserDict({"path": PROTEGIDO}),
            types.MappingProxyType({"path": PROTEGIDO}),
        ):
            with self.subTest(args=type(args).__name__):
                core, chamadas = core_com_fake()
                resultado = core.run_tool(ToolCall("ferramenta", args))
                self.assertFalse(resultado.ok)
                self.assertEqual(chamadas, [])
                self.assertIn(
                    "policy.decided", [e.type for e in core.events]
                )

    def test_sanitize_converte_mapping_para_dict_simples(self):
        limpo, motivo = sanitize_arguments(
            UserDict({"texto": "ok", "lista": (1, 2)})
        )
        self.assertIsNone(motivo)
        self.assertIs(type(limpo), dict)
        self.assertEqual(limpo["texto"], "ok")
        self.assertEqual(limpo["lista"], (1, 2))


class TestC02StrSubclass(unittest.TestCase):
    def test_strip_sobrescrito_nao_engana_a_politica(self):
        resultado = avaliar({"path": StrStripEvasiva(PROTEGIDO)})
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("inválido", resultado.reason)

    def test_startswith_sobrescrito_nao_engana_a_politica(self):
        resultado = avaliar({"path": StrStartswithEvasiva(PROTEGIDO)})
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("inválido", resultado.reason)

    def test_agent_core_nao_executa_subclasse_de_str(self):
        for valor in (
            StrStripEvasiva(PROTEGIDO),
            StrStartswithEvasiva(PROTEGIDO),
        ):
            with self.subTest(tipo=type(valor).__name__):
                core, chamadas = core_com_fake()
                resultado = core.run_tool(
                    ToolCall("ferramenta", {"path": valor})
                )
                self.assertFalse(resultado.ok)
                self.assertEqual(chamadas, [])

    def test_string_primitiva_equivalente_continua_analisada(self):
        protegida = avaliar({"path": PROTEGIDO})
        segura = avaliar({"path": SEGURO})
        self.assertEqual(protegida.decision, Decision.DENY)
        self.assertIn("protegido", protegida.reason)
        self.assertEqual(segura.decision, Decision.ALLOW)


class TestC03PathLike(unittest.TestCase):
    def test_seguro_primeiro_protegido_depois_executa_com_o_seguro(self):
        objeto = PathLikeSequencia([SEGURO, PROTEGIDO])
        core, chamadas = core_com_fake()
        resultado = core.run_tool(ToolCall("ferramenta", {"path": objeto}))
        self.assertTrue(resultado.ok)
        self.assertEqual(objeto.chamadas, 1)
        self.assertEqual(len(chamadas), 1)
        self.assertIs(type(chamadas[0]["path"]), str)
        self.assertEqual(chamadas[0]["path"], SEGURO)

    def test_protegido_primeiro_e_negado_sem_execucao(self):
        objeto = PathLikeSequencia([PROTEGIDO, SEGURO])
        core, chamadas = core_com_fake()
        resultado = core.run_tool(ToolCall("ferramenta", {"path": objeto}))
        self.assertFalse(resultado.ok)
        self.assertEqual(objeto.chamadas, 1)
        self.assertEqual(chamadas, [])

    def test_pathlike_que_falha_e_negado_uma_vez(self):
        objeto = PathLikeFalha()
        core, chamadas = core_com_fake()
        resultado = core.run_tool(ToolCall("ferramenta", {"path": objeto}))
        self.assertFalse(resultado.ok)
        self.assertEqual(objeto.chamadas, 1)
        self.assertEqual(chamadas, [])

    def test_mesmo_objeto_compartilhado_e_convertido_uma_vez(self):
        objeto = PathLikeContador(SEGURO)
        core, chamadas = core_com_fake()
        resultado = core.run_tool(
            ToolCall(
                "ferramenta",
                {"path": objeto, "target": objeto, "lista": [objeto]},
            )
        )
        self.assertTrue(resultado.ok)
        self.assertEqual(objeto.chamadas, 1)
        self.assertEqual(chamadas[0]["path"], SEGURO)
        self.assertEqual(chamadas[0]["target"], SEGURO)
        self.assertEqual(chamadas[0]["lista"], [SEGURO])

    def test_pathlike_aninhado_e_sanitizado_sem_segunda_conversao(self):
        objeto = PathLikeSequencia([SEGURO, PROTEGIDO])
        limpo, motivo = sanitize_arguments(
            {"a": [objeto], "b": {"c": (objeto,)}}
        )
        self.assertIsNone(motivo)
        self.assertEqual(objeto.chamadas, 1)
        self.assertEqual(limpo["a"], [SEGURO])
        self.assertEqual(limpo["b"]["c"], (SEGURO,))

    def test_pathlike_protegido_e_negado_pelo_saneamento(self):
        limpo, motivo = sanitize_arguments({"path": pathlib.PureWindowsPath(PROTEGIDO)})
        self.assertIsNone(limpo)
        self.assertIn("protegido", motivo)


class TestC05Custom(unittest.TestCase):
    def test_valores_invalidos_falham_na_construcao(self):
        for valor in (None, False, 0, 1.5, "desconhecida", object()):
            with self.subTest(valor=repr(valor)):
                with self.assertRaises(PolicyConfigurationError):
                    PolicyEngine(
                        Autonomy.PERSONALIZADO, custom={"arquivos": valor}
                    )

    def test_strings_conhecidas_sao_convertidas(self):
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"arquivos": "allow"}
        )
        self.assertEqual(
            policy.evaluate(
                ToolSpec("t", "arquivos", "", Risk.READ),
                ToolCall("t", {"path": SEGURO}),
            ).decision,
            Decision.ALLOW,
        )
        self.assertEqual(
            PolicyEngine(
                Autonomy.PERSONALIZADO, custom={"arquivos": "ask"}
            )
            .evaluate(
                ToolSpec("t", "arquivos", "", Risk.READ),
                ToolCall("t", {"path": SEGURO}),
            )
            .decision,
            Decision.ASK,
        )
        self.assertEqual(
            PolicyEngine(
                Autonomy.PERSONALIZADO, custom={"arquivos": "deny"}
            )
            .evaluate(
                ToolSpec("t", "arquivos", "", Risk.READ),
                ToolCall("t", {"path": SEGURO}),
            )
            .decision,
            Decision.DENY,
        )

    def test_decision_valida_e_aceita(self):
        for decisao in (Decision.ALLOW, Decision.ASK, Decision.DENY):
            with self.subTest(decisao=decisao):
                policy = PolicyEngine(
                    Autonomy.PERSONALIZADO, custom={"arquivos": decisao}
                )
                self.assertEqual(
                    policy.evaluate(
                        ToolSpec("t", "arquivos", "", Risk.READ),
                        ToolCall("t", {"path": SEGURO}),
                    ).decision,
                    decisao,
                )

    def test_categoria_ausente_nega(self):
        policy = PolicyEngine(Autonomy.PERSONALIZADO, custom={})
        self.assertEqual(
            policy.evaluate(
                ToolSpec("t", "arquivos", "", Risk.READ),
                ToolCall("t", {"path": SEGURO}),
            ).decision,
            Decision.DENY,
        )

    def test_custom_nao_mapping_falha(self):
        with self.assertRaises(PolicyConfigurationError):
            PolicyEngine(Autonomy.PERSONALIZADO, custom=[("arquivos", Decision.ALLOW)])

    def test_autonomia_invalida_falha_na_construcao(self):
        for valor in (99, "TOTAL", None, True):
            with self.subTest(valor=repr(valor)):
                with self.assertRaises(PolicyConfigurationError):
                    PolicyEngine(valor)

    def test_risco_invalido_nega_sem_excecao(self):
        spec = ToolSpec("t", "c", "", "read")
        resultado = PolicyEngine(Autonomy.OBSERVADOR).evaluate(
            spec, ToolCall("t")
        )
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("risco", resultado.reason)

    def test_registro_com_risco_invalido_e_rejeitado_sem_executar(self):
        registro = ToolRegistry()
        chamadas = []
        spec = ToolSpec("t", "c", "", "read")
        manifest = ToolManifest(
            "t", Risk.READ, ("android", "windows", "linux"), True
        )
        with self.assertRaises(ValueError):
            registro.register(
                spec,
                lambda **kwargs: chamadas.append(kwargs) or "ok",
                manifest=manifest,
            )
        self.assertEqual(chamadas, [])
        self.assertIsNone(registro.get_spec("t"))

    def test_excecao_no_policy_engine_nega_sem_executar(self):
        class PolicyQueFalha:
            def evaluate(self, spec, call):
                raise RuntimeError("falha proposital")

        registro = ToolRegistry()
        chamadas = []
        spec_t = ToolSpec("t", "c", "", Risk.READ)
        registro.register(
            spec_t,
            lambda **kwargs: chamadas.append(kwargs) or "ok",
            manifest=ToolManifest.from_spec(spec_t),
        )
        core = AgentCore(registro, PolicyQueFalha())
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("policy engine", resultado.error)
        tipos = [e.type for e in core.events]
        self.assertIn("policy.decided", tipos)
        self.assertIn("tool.denied", tipos)

    def test_decisao_desconhecida_nega_sem_executar(self):
        class PolicyEstranha:
            def evaluate(self, spec, call):
                return PolicyDecision("talvez", "decisão inventada")

        registro = ToolRegistry()
        chamadas = []
        spec_t = ToolSpec("t", "c", "", Risk.READ)
        registro.register(
            spec_t,
            lambda **kwargs: chamadas.append(kwargs) or "ok",
            manifest=ToolManifest.from_spec(spec_t),
        )
        core = AgentCore(registro, PolicyEstranha())
        resultado = core.run_tool(ToolCall("t"))
        self.assertFalse(resultado.ok)
        self.assertEqual(chamadas, [])
        self.assertIn("desconhecida", resultado.error)


class TestSanitizeEdgeCases(unittest.TestCase):
    def test_tipo_nao_suportado_e_negado(self):
        limpo, motivo = sanitize_arguments({"obj": object()})
        self.assertIsNone(limpo)
        self.assertIn("não suportado", motivo)

    def test_ciclo_e_negado_na_execucao(self):
        ciclo = []
        ciclo.append(ciclo)
        limpo, motivo = sanitize_arguments({"lista": ciclo})
        self.assertIsNone(limpo)
        self.assertIn("cíclica", motivo)

    def test_argumentos_nao_mapping_sao_negados(self):
        for valor in (None, [], "texto", 1):
            with self.subTest(valor=repr(valor)):
                limpo, motivo = sanitize_arguments(valor)
                self.assertIsNone(limpo)
                self.assertIn("mapeamento", motivo)

    def test_chave_de_topo_nao_textual_e_negada(self):
        limpo, motivo = sanitize_arguments({1: "valor"})
        self.assertIsNone(limpo)
        self.assertIn("chave", motivo)


if __name__ == "__main__":
    unittest.main(verbosity=2)
