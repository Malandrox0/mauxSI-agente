"""PC-003/PC-003.1/PC-003.2/PC-003.3: testes de caminhos protegidos no Policy Engine."""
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
from security import BLOCKED_PREFIXES, PolicyEngine

_NAO_INFORMADO = object()


class PathLikeInvalido(os.PathLike):
    """PathLike cujo ``__fspath__`` falha de propósito."""

    def __fspath__(self):
        raise RuntimeError("falha proposital")


class PathLikeBytes(os.PathLike):
    """PathLike que retorna ``bytes``, forma válida em ``os.fspath``."""

    def __fspath__(self):
        return r"C:\Windows\System32\arquivo.txt".encode("ascii")


class PathLikeContador(os.PathLike):
    """PathLike determinístico que conta quantas conversões sofreu."""

    def __init__(self, caminho):
        self.caminho = caminho
        self.chamadas = 0

    def __fspath__(self):
        self.chamadas += 1
        return self.caminho


class PathLikeSequencia(os.PathLike):
    """PathLike não determinístico: devolve caminhos na sequência dada."""

    def __init__(self, caminhos):
        self.caminhos = list(caminhos)
        self.chamadas = 0

    def __fspath__(self):
        indice = min(self.chamadas, len(self.caminhos) - 1)
        self.chamadas += 1
        return self.caminhos[indice]


class PathLikeFalhaContador(os.PathLike):
    """PathLike que falha e conta quantas tentativas de conversão sofreu."""

    def __init__(self):
        self.chamadas = 0

    def __fspath__(self):
        self.chamadas += 1
        raise RuntimeError("falha proposital")


class PathLikeContainer(dict, os.PathLike):
    """Objeto simultaneamente PathLike e dicionário."""

    def __init__(self, caminho, conteudo=None):
        dict.__init__(self, conteudo or {})
        self.caminho = caminho
        self.chamadas = 0

    def __fspath__(self):
        self.chamadas += 1
        return self.caminho


def avaliar(
    valor=_NAO_INFORMADO,
    *,
    level=Autonomy.TOTAL,
    risk=Risk.WRITE,
    categoria="arquivos",
    args=None,
):
    spec = ToolSpec("ferramenta", categoria, "", risk)
    if args is None:
        args = {} if valor is _NAO_INFORMADO else {"path": valor}
    return PolicyEngine(level).evaluate(spec, ToolCall("ferramenta", args))


class TestCaminhosProtegidos(unittest.TestCase):
    def test_raizes_protegidas_preservadas(self):
        self.assertEqual(
            BLOCKED_PREFIXES,
            (
                "/data/app",
                "/data/data",
                "/system",
                "C:\\Windows",
                "C:\\Windows\\System32",
                "/usr",
                "/etc",
            ),
        )

    def test_windows_root_e_filhos_protegidos(self):
        casos = [
            r"C:\Windows",
            r"C:\Windows\arquivo.txt",
            r"c:\windows\arquivo.txt",
            "C:/Windows/arquivo.txt",
            r"C:\Windows\System32\arquivo.txt",
            r"c:\windows\system32\arquivo.txt",
            "C:/Windows/System32/arquivo.txt",
            "c:/WiNdOwS/SyStEm32/arquivo.txt",
            r"C:\Windows\System32",
            r"C:\Windows\System32Backup\arquivo.txt",
            r"C:\Windows\Temp\arquivo.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("protegido", resultado.reason)

    def test_windows_separadores_mistos(self):
        casos = [
            r"C:/Windows\System32/arquivo.txt",
            r"c:\Windows/System32\arquivo.txt",
            r"C:\Windows/System32\arquivo.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.DENY)

    def test_windows_componente_com_ponto_ou_espaco_final_e_ambiguo(self):
        casos = [
            r"C:\Windows.\win.ini",
            r"C:\Windows.\System32\drivers\etc\hosts",
            r"C:\Windows \win.ini",
            r"C:\Windows\System32.\x",
            r"C:\Windows\System32 \x",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("ambíguo", resultado.reason)

    def test_windows_semelhante_nao_e_descendente(self):
        casos = [
            r"C:\WindowsApps\arquivo.txt",
            r"C:\WindowsBackup\arquivo.txt",
            r"C:\Windows.old\arquivo.txt",
            r"C:\Program Files\Windows\System32\arquivo.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.ALLOW)

    def test_windows_raizes_relativas_ambiguas(self):
        casos = [
            r"Windows\System32\arquivo.txt",
            r".\Windows\System32\arquivo.txt",
            r"..\Windows\System32\arquivo.txt",
            r"\Windows\System32\arquivo.txt",
            r"C:Windows\System32\arquivo.txt",
            r"\Users\..\Windows\System32\arquivo.txt",
            r"\foo\..\..\Windows\arquivo.txt",
            r"Windows/System32/arquivo.txt",
            r"./Windows/System32/arquivo.txt",
            r"../Windows/System32/arquivo.txt",
            r"foo/../Windows/System32/arquivo.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("ambíguo", resultado.reason)

    def test_windows_relativo_a_raiz_comprovadamente_seguro(self):
        casos = [
            r"\Users\arquivo.txt",
            r"\Temp\arquivo.txt",
            r"\WindowsApps\arquivo.txt",
            r"\Windows.old\arquivo.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.ALLOW)

    def test_windows_relativo_comum_sem_windows_e_ambiguo(self):
        casos = [
            r"Users\arquivo.txt",
            r"Temp\arquivo.txt",
            r"..\Users\arquivo.txt",
            r"pasta\arquivo.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("ambíguo", resultado.reason)

    def test_windows_unc_e_contexto_externo(self):
        casos = [
            r"\\server\share\Windows\System32",
            r"\\localhost\C$\Windows",
            r"\\?\UNC\server\share\Windows",
            "//server/share/Windows",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("ambíguo", resultado.reason)

    def test_windows_prefixos_especiais(self):
        casos = [
            r"\\?\C:\Windows",
            r"\\?\C:\Windows\System32\x.txt",
            r"\\.\C:\Windows\System32\x.txt",
            r"\\?\Volume{00000000-0000-0000-0000-000000000000}\Windows",
            r"\\?\GLOBALROOT\Device\HarddiskVolume1\Windows",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.DENY)

    def test_posix_protegido(self):
        casos = [
            "/system/build.prop",
            "/data/app/pacote",
            "/data/data/pacote",
            "/data/app",
            "/system",
            "/usr/bin/env",
            "/etc/hosts",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("protegido", resultado.reason)

    def test_posix_semelhante_nao_e_descendente(self):
        casos = [
            "/system_backup/arquivo",
            "/data/application/arquivo",
            "/data/app_backup/arquivo",
            "/systemd/arquivo",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.ALLOW)

    def test_posix_e_sensivel_a_maiusculas(self):
        self.assertEqual(avaliar("/SYSTEM/build.prop").decision, Decision.ALLOW)
        self.assertEqual(avaliar("/Data/App/pacote").decision, Decision.ALLOW)

    def test_componentes_ponto_e_ponto_ponto(self):
        self.assertEqual(
            avaliar(r"C:\Windows\System32\.\arquivo.txt").decision, Decision.DENY
        )
        self.assertEqual(
            avaliar("/data/app/../data/app/pacote").decision, Decision.DENY
        )
        self.assertEqual(
            avaliar(r"C:\Windows\System32\..\..\Users\arquivo.txt").decision,
            Decision.ALLOW,
        )
        self.assertEqual(
            avaliar(r"C:\Windows\System32\..\Windows\arquivo.txt").decision,
            Decision.DENY,
        )
        self.assertEqual(
            avaliar("/data/app/../data/outro/arquivo").decision, Decision.DENY
        )
        self.assertEqual(
            avaliar("/data/app/../outro/arquivo").decision, Decision.ALLOW
        )

    def test_caminho_relativo_posix_conservador(self):
        self.assertEqual(avaliar("system/build.prop").decision, Decision.DENY)
        self.assertEqual(avaliar("data/app/pacote").decision, Decision.DENY)
        self.assertEqual(avaliar("data/application/x").decision, Decision.ALLOW)
        self.assertEqual(avaliar("foo/system/x").decision, Decision.ALLOW)

    def test_caminho_relativo_a_unidade_windows_e_ambiguo(self):
        resultado = avaliar(r"C:..\Windows\System32\arquivo.txt")
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("ambíguo", resultado.reason)

    def test_variavel_de_ambiente_nao_resolvida_em_caminho_e_ambigua(self):
        if os.name == "nt":
            caminho = r"%MAUXSI_PC003_NAO_EXISTE%\System32\arquivo.txt"
        else:
            caminho = "$MAUXSI_PC003_NAO_EXISTE/system/build.prop"
        resultado = avaliar(caminho)
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("ambíguo", resultado.reason)

    def test_prefixo_estendido_windows_nao_burla_a_protecao(self):
        casos = [
            r"\\?\C:\Windows\System32\x.txt",
            r"\\?\c:/windows/system32/x.txt",
            r"\\.\C:\Windows\System32\x.txt",
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.DENY)

    def test_barras_posix_repetidas_nao_burlam_a_protecao(self):
        casos = ["//system/build.prop", "///data/app/pacote"]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.DENY)

    def test_texto_sem_sintaxe_de_caminho_nao_e_bloqueado(self):
        self.assertEqual(
            avaliar(args={"texto": "50% de desconto"}).decision, Decision.ALLOW
        )
        self.assertEqual(
            avaliar(args={"texto": "ola mundo"}).decision, Decision.ALLOW
        )


class TestPathLike(unittest.TestCase):
    def test_pathlike_windows_protegido(self):
        casos = [
            pathlib.PureWindowsPath(r"C:\Windows"),
            pathlib.PureWindowsPath(r"C:\Windows\arquivo.txt"),
            pathlib.PureWindowsPath(r"C:\Windows\System32\arquivo.txt"),
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("protegido", resultado.reason)

    def test_pathlike_posix_protegido(self):
        casos = [
            pathlib.PurePosixPath("/system"),
            pathlib.PurePosixPath("/system/build.prop"),
            pathlib.PurePosixPath("/data/app/pacote"),
            pathlib.PurePosixPath("/data/data/pacote"),
        ]
        if os.name == "posix":
            casos += [pathlib.Path("/system"), pathlib.Path("/data/app/pacote")]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                resultado = avaliar(caminho)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("protegido", resultado.reason)

    def test_pathlike_aninhado(self):
        protegido = pathlib.PureWindowsPath(r"C:\Windows\System32\arquivo.txt")
        casos = [
            {"target": protegido},
            {"target": [protegido]},
            {"target": (protegido,)},
            {"target": {protegido}},
            {"target": frozenset({protegido})},
            {"a": {"b": [{"c": protegido}]}},
        ]
        for args in casos:
            with self.subTest(args=args):
                resultado = avaliar(args=args)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("protegido", resultado.reason)

    def test_pathlike_como_chave_de_dicionario(self):
        protegido = pathlib.PureWindowsPath(r"C:\Windows\System32\arquivo.txt")
        casos = [
            {protegido: "valor"},
            {(protegido,): "valor"},
        ]
        for args in casos:
            with self.subTest(args=args):
                resultado = avaliar(args=args)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("protegido", resultado.reason)

    def test_pathlike_seguro(self):
        casos = [
            pathlib.PureWindowsPath(r"C:\WindowsApps\arquivo.txt"),
            pathlib.PureWindowsPath(r"C:\WindowsBackup\arquivo.txt"),
            pathlib.PureWindowsPath(r"C:\Windows.old\arquivo.txt"),
            pathlib.PurePosixPath("/tmp/arquivo"),
            pathlib.PurePosixPath("/data/application/arquivo"),
        ]
        for caminho in casos:
            with self.subTest(caminho=caminho):
                self.assertEqual(avaliar(caminho).decision, Decision.ALLOW)
                self.assertEqual(
                    avaliar(args={"target": caminho}).decision, Decision.ALLOW
                )

    def test_pathlike_com_resultado_bytes_e_inspecionado(self):
        resultado = avaliar(args={"target": PathLikeBytes()})
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("protegido", resultado.reason)

    def test_pathlike_invalido_e_negado(self):
        casos = [
            {"path": PathLikeInvalido()},
            {"target": PathLikeInvalido()},
            {"a": [PathLikeInvalido()]},
        ]
        for args in casos:
            with self.subTest(args=args):
                resultado = avaliar(args=args)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("inválido", resultado.reason)

    def test_estruturas_ciclicas_nao_travam(self):
        ciclo_lista = []
        ciclo_lista.append(ciclo_lista)
        self.assertEqual(
            avaliar(args={"target": ciclo_lista}).decision, Decision.ALLOW
        )

        ciclo_lista_protegido = []
        ciclo_lista_protegido.append(ciclo_lista_protegido)
        ciclo_lista_protegido.append(
            pathlib.PureWindowsPath(r"C:\Windows\System32\arquivo.txt")
        )
        self.assertEqual(
            avaliar(args={"target": ciclo_lista_protegido}).decision, Decision.DENY
        )

        ciclo_dict = {}
        ciclo_dict["self"] = ciclo_dict
        self.assertEqual(
            avaliar(args={"target": ciclo_dict}).decision, Decision.ALLOW
        )

        ciclo_dict_protegido = {}
        ciclo_dict_protegido["self"] = ciclo_dict_protegido
        ciclo_dict_protegido["target"] = pathlib.PureWindowsPath(
            r"C:\Windows\System32\arquivo.txt"
        )
        self.assertEqual(
            avaliar(args={"target": ciclo_dict_protegido}).decision, Decision.DENY
        )

    def test_pathlike_path_convertido_uma_vez(self):
        objeto = PathLikeContador(r"C:\WindowsApps\seguro.txt")
        resultado = avaliar(args={"path": objeto})
        self.assertEqual(resultado.decision, Decision.ALLOW)
        self.assertEqual(objeto.chamadas, 1)

    def test_pathlike_protegido_em_autonomia_total_uma_conversao(self):
        objeto = PathLikeContador(r"C:\Windows\System32\perigoso.txt")
        resultado = avaliar(objeto, level=Autonomy.TOTAL)
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("protegido", resultado.reason)
        self.assertEqual(objeto.chamadas, 1)

    def test_pathlike_compartilhado_convertido_uma_vez(self):
        objeto = PathLikeContador(r"C:\WindowsApps\seguro.txt")
        args = {
            "path": objeto,
            "target": objeto,
            objeto: "valor",
            "aninhado": [objeto, (objeto,), {objeto}, frozenset({objeto})],
        }
        resultado = avaliar(args=args)
        self.assertEqual(resultado.decision, Decision.ALLOW)
        self.assertEqual(objeto.chamadas, 1)

    def test_pathlike_nao_deterministico_usa_uma_conversao(self):
        seguro_primeiro = PathLikeSequencia(
            [r"C:\WindowsApps\seguro.txt", r"C:\Windows\System32\perigoso.txt"]
        )
        resultado = avaliar(
            args={"path": seguro_primeiro, "target": seguro_primeiro}
        )
        self.assertEqual(resultado.decision, Decision.ALLOW)
        self.assertEqual(seguro_primeiro.chamadas, 1)

        protegido_primeiro = PathLikeSequencia(
            [r"C:\Windows\System32\perigoso.txt", r"C:\WindowsApps\seguro.txt"]
        )
        resultado = avaliar(
            args={"path": protegido_primeiro, "target": protegido_primeiro}
        )
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertEqual(protegido_primeiro.chamadas, 1)

    def test_pathlike_falha_convertido_uma_vez_e_negado(self):
        objeto = PathLikeFalhaContador()
        resultado = avaliar(args={"path": objeto, "target": objeto})
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("inválido", resultado.reason)
        self.assertEqual(objeto.chamadas, 1)

        aninhado = PathLikeFalhaContador()
        resultado = avaliar(args={"target": aninhado, "outro": [aninhado]})
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("inválido", resultado.reason)
        self.assertEqual(aninhado.chamadas, 1)

    def test_pathlike_reutilizado_em_avaliacoes_distintas(self):
        objeto = PathLikeContador(r"C:\WindowsApps\seguro.txt")
        primeira = avaliar(args={"path": objeto})
        segunda = avaliar(args={"path": objeto})
        self.assertEqual(primeira.decision, Decision.ALLOW)
        self.assertEqual(segunda.decision, Decision.ALLOW)
        self.assertEqual(objeto.chamadas, 2)

    def test_pathlike_que_tambem_e_container(self):
        interna_protegida = pathlib.PureWindowsPath(
            r"C:\Windows\System32\perigoso.txt"
        )
        objeto = PathLikeContainer(
            r"C:\WindowsApps\seguro.txt", {"interno": interna_protegida}
        )
        resultado = avaliar(args={"path": objeto})
        self.assertEqual(resultado.decision, Decision.DENY)
        self.assertIn("protegido", resultado.reason)
        self.assertEqual(objeto.chamadas, 1)

        interna_segura = pathlib.PureWindowsPath(r"C:\WindowsApps\outro.txt")
        seguro = PathLikeContainer(
            r"C:\WindowsApps\seguro.txt", {"interno": interna_segura}
        )
        resultado = avaliar(args={"path": seguro})
        self.assertEqual(resultado.decision, Decision.ALLOW)
        self.assertEqual(seguro.chamadas, 1)

    def test_regressao_casos_existentes_com_cache(self):
        self.assertEqual(
            avaliar(r"C:\Windows\System32\x").decision, Decision.DENY
        )
        self.assertEqual(
            avaliar(pathlib.PureWindowsPath(r"C:\Windows\System32\x")).decision,
            Decision.DENY,
        )
        self.assertEqual(
            avaliar(args={"target": PathLikeBytes()}).decision, Decision.DENY
        )
        self.assertEqual(
            avaliar(args={"a": {"b": [r"C:\Windows\x"]}}).decision, Decision.DENY
        )
        self.assertEqual(avaliar(r"C:\WindowsApps\x").decision, Decision.ALLOW)

        ciclo = []
        ciclo.append(ciclo)
        ciclo.append(r"C:\Windows\System32\x")
        self.assertEqual(avaliar(args={"target": ciclo}).decision, Decision.DENY)


class TestArgumentos(unittest.TestCase):
    def test_caminho_vazio_nao_e_bloqueado(self):
        self.assertEqual(avaliar("").decision, Decision.ALLOW)

    def test_argumento_ausente_nao_e_bloqueado(self):
        self.assertEqual(avaliar(args={}).decision, Decision.ALLOW)
        self.assertEqual(avaliar(None).decision, Decision.ALLOW)

    def test_argumento_de_caminho_com_tipo_invalido(self):
        for valor in (123, 1.5, ["x"], {"x": 1}, object()):
            with self.subTest(valor=valor):
                resultado = avaliar(valor)
                self.assertEqual(resultado.decision, Decision.DENY)
                self.assertIn("inválido", resultado.reason)

    def test_pathlike(self):
        protegido = pathlib.PureWindowsPath(r"C:\Windows\System32\x.txt")
        seguro = pathlib.PureWindowsPath(r"C:\workspace\x.txt")
        self.assertEqual(avaliar(protegido).decision, Decision.DENY)
        self.assertEqual(avaliar(seguro).decision, Decision.ALLOW)

    def test_argumentos_alternativos_sao_inspecionados(self):
        casos = [
            {"target": r"C:\Windows\System32\x.txt"},
            {"destino": "/system/build.prop"},
            {"origem": "/data/app/pacote"},
            {"opcoes": {"destino": "C:/Windows/System32/x.txt"}},
            {"lista": ["/tmp/ok", "/system/x"]},
            {r"C:\Windows\System32\x.txt": "valor"},
        ]
        for args in casos:
            with self.subTest(args=args):
                self.assertEqual(avaliar(args=args).decision, Decision.DENY)

    def test_argumentos_alternativos_seguros(self):
        casos = [
            {"target": r"C:\WindowsApps\x.txt"},
            {"destino": "/system_backup/x"},
            {"texto": "ola mundo"},
            {"lista": ["/tmp/ok", "sem-caminho"]},
        ]
        for args in casos:
            with self.subTest(args=args):
                self.assertEqual(avaliar(args=args).decision, Decision.ALLOW)


class TestAutonomia(unittest.TestCase):
    def test_total_continua_bloqueando_protegido(self):
        for risk in (Risk.READ, Risk.WRITE, Risk.EXECUTE, Risk.DESTRUCTIVE):
            with self.subTest(risk=risk):
                self.assertEqual(
                    avaliar(r"C:\Windows\System32\x", level=Autonomy.TOTAL, risk=risk).decision,
                    Decision.DENY,
                )

    def test_personalizado_bloqueia_protegido_antes_da_categoria(self):
        spec = ToolSpec("ferramenta", "arquivos", "", Risk.WRITE)
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"arquivos": Decision.ALLOW}
        )
        protegido = policy.evaluate(
            spec, ToolCall("ferramenta", {"path": "/system/x"})
        )
        seguro = policy.evaluate(
            spec, ToolCall("ferramenta", {"path": "/tmp/x"})
        )
        self.assertEqual(protegido.decision, Decision.DENY)
        self.assertEqual(seguro.decision, Decision.ALLOW)

    def test_negacao_de_categoria_nao_e_afrouxada(self):
        spec = ToolSpec("ferramenta", "arquivos", "", Risk.READ)
        policy = PolicyEngine(
            Autonomy.PERSONALIZADO, custom={"arquivos": Decision.DENY}
        )
        self.assertEqual(
            policy.evaluate(spec, ToolCall("ferramenta", {"path": "/tmp/x"})).decision,
            Decision.DENY,
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
