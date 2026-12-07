"""Policy Engine: independente do modelo, valida a operação real."""
import ntpath
import os
import posixpath
import re

from contracts import Autonomy, Risk, Decision, PolicyDecision, ToolSpec, ToolCall

# Segurança obrigatória: vale mesmo na autonomia Total.
# PC-003.1: C:\Windows passou a ser raiz protegida independente de System32.
BLOCKED_PREFIXES = (
    "/data/app",
    "/data/data",
    "/system",
    "C:\\Windows",
    "C:\\Windows\\System32",
)

# Nível -> {risco: decisão}
_MATRIX = {
    Autonomy.OBSERVADOR: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.DENY, Risk.EXECUTE: Decision.DENY, Risk.DESTRUCTIVE: Decision.DENY},
    Autonomy.ASSISTIDO: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ASK, Risk.EXECUTE: Decision.ASK, Risk.DESTRUCTIVE: Decision.ASK},
    Autonomy.OPERACIONAL: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ALLOW, Risk.EXECUTE: Decision.ASK, Risk.DESTRUCTIVE: Decision.ASK},
    Autonomy.AVANCADO: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ALLOW, Risk.EXECUTE: Decision.ALLOW, Risk.DESTRUCTIVE: Decision.ASK},
    Autonomy.TOTAL: {Risk.READ: Decision.ALLOW, Risk.WRITE: Decision.ALLOW, Risk.EXECUTE: Decision.ALLOW, Risk.DESTRUCTIVE: Decision.ALLOW},
}

_VARIAVEL_NAO_RESOLVIDA = re.compile(r"%[^%]+%|\$\{[^}]+\}|\$[A-Za-z_][A-Za-z0-9_]*")


def _remover_prefixo_estendido(valor):
    """Normaliza ``\\\\?\\`` e ``\\\\?\\UNC\\`` antes da comparação."""
    if valor.startswith("\\\\?\\UNC\\"):
        return "\\\\" + valor[8:]
    if valor.startswith("\\\\?\\") or valor.startswith("\\\\.\\"):
        return valor[4:]
    return valor


def _estilo_do_caminho(valor):
    """Classifica o caminho pela sintaxe, não pelo host.

    Assim ``/system`` continua sendo POSIX e ``C:\\Windows`` continua sendo
    Windows mesmo quando o policy é avaliado em outro sistema operacional.
    Caminhos só com ``/`` não são tratados como UNC do Windows; essa forma
    ambígua é avaliada também como POSIX (mais conservador).
    """
    if re.match(r"^[A-Za-z]:", valor) or valor.startswith("\\\\") or "\\" in valor:
        return "windows"
    return "posix"


def _modulo_de(estilo):
    return ntpath if estilo == "windows" else posixpath


def _expandir(valor):
    try:
        return os.path.expandvars(valor)
    except Exception:  # pragma: no cover - expansão defensiva
        return valor


def _normalizar(valor, estilo):
    modulo = _modulo_de(estilo)
    expandido = _expandir(valor)
    return modulo.normcase(modulo.normpath(expandido)), expandido


def _parece_caminho(valor):
    unidade, _ = ntpath.splitdrive(valor)
    return bool(unidade) or "/" in valor or "\\" in valor


def _comparar_raizes(alvo, estilo, original):
    modulo = _modulo_de(estilo)
    for raiz in BLOCKED_PREFIXES:
        if _estilo_do_caminho(raiz) != estilo:
            continue
        base, _ = _normalizar(raiz, estilo)
        try:
            if modulo.commonpath([alvo, base]) == base:
                return f"caminho protegido: {original}"
        except (ValueError, TypeError):
            continue
    return None


def _primeiro_componente(caminho):
    for parte in re.split(r"[\\/]+", caminho):
        if parte and parte not in (".", ".."):
            return parte
    return ""


def _motivo_protegido_windows(valor, original):
    expandido = _expandir(valor)
    if _VARIAVEL_NAO_RESOLVIDA.search(expandido) and _parece_caminho(valor):
        return f"caminho ambíguo (variável de ambiente não resolvida): {original}"

    if expandido.startswith("\\\\"):
        # UNC depende de servidor/share externo e pode mapear para um share
        # administrativo do volume local (ex.: \\localhost\C$\Windows).
        return f"caminho ambíguo (UNC/externo): {original}"

    alvo = ntpath.normcase(ntpath.normpath(expandido))
    unidade, resto = ntpath.splitdrive(expandido)
    if unidade:
        if not resto.startswith(("\\", "/")):
            # C:foo depende do diretório corrente da unidade.
            return f"caminho ambíguo (relativo à unidade): {original}"
        return _comparar_raizes(alvo, "windows", original)

    if expandido.startswith(("\\", "/")):
        # Relativo à raiz da unidade atual. Só é comprovadamente seguro se o
        # primeiro componente (após resolver "." e "..") não for "Windows";
        # caso contrário pode cair em C:\Windows dependendo da unidade atual.
        if _primeiro_componente(alvo).lower() == "windows":
            return f"caminho ambíguo (relativo à raiz da unidade): {original}"
        return None

    # Relativo comum: depende do diretório atual, que pode estar dentro de
    # C:\Windows. Não é possível provar que está fora da raiz protegida.
    return f"caminho ambíguo (relativo ao diretório atual): {original}"


def _motivo_protegido(valor):
    """Devolve o motivo do bloqueio ou ``None`` quando o valor é permitido.

    A comparação é feita por componentes (``commonpath``), com normalização
    controlada e sem depender de ``startswith``. Caminhos vazios e valores sem
    sintaxe de caminho não são bloqueados.
    """
    if not isinstance(valor, str) or not valor.strip():
        return None

    original = valor
    valor = _remover_prefixo_estendido(valor)

    # Barras duplas iniciais com "/" são ambíguas: UNC no Windows e raiz
    # repetida/implementação-específica no POSIX.
    if valor.startswith("//"):
        return f"caminho ambíguo (UNC ou barras repetidas): {original}"

    if _estilo_do_caminho(valor) == "windows":
        return _motivo_protegido_windows(valor, original)

    # POSIX
    expandido = _expandir(valor)
    if _VARIAVEL_NAO_RESOLVIDA.search(expandido) and _parece_caminho(valor):
        return f"caminho ambíguo (variável de ambiente não resolvida): {original}"

    alvo = posixpath.normcase(posixpath.normpath(expandido))

    # "Windows/..." e "Windows\..." com barras normais também podem ser um
    # caminho Windows relativo; dependendo do diretório/unidade atual pode
    # cair em C:\Windows. "/Windows" e "../Windows" seguem a mesma regra.
    if _primeiro_componente(alvo).lower() == "windows":
        return f"caminho ambíguo (componente Windows em caminho com separador): {original}"

    if not posixpath.isabs(alvo):
        # POSIX: ancora na raiz para comparação conservadora.
        alvo = posixpath.sep + alvo

    return _comparar_raizes(alvo, "posix", original)


class _CaminhoInvalido(Exception):
    """PathLike cuja conversão para texto falhou; a chamada deve ser negada."""


def _converter_pathlike(valor):
    """Converte um ``os.PathLike`` em texto sem recorrer a ``str()`` genérico."""
    try:
        texto = os.fspath(valor)
    except Exception as exc:
        raise _CaminhoInvalido(
            f"argumento de caminho inválido: {type(valor).__name__}"
        ) from exc
    if isinstance(texto, bytes):
        texto = os.fsdecode(texto)
    if not isinstance(texto, str):
        raise _CaminhoInvalido(
            f"argumento de caminho inválido: {type(valor).__name__}"
        )
    return texto


class _CacheConversaoPathLike:
    """Converte cada PathLike no máximo uma vez por avaliação de política.

    O cache é local à avaliação. ``_referencias`` mantém os objetos vivos para
    que outro objeto não reutilize o mesmo ``id()`` durante a mesma avaliação.
    Falhas também são memorizadas: o objeto não ganha uma segunda tentativa.
    """

    def __init__(self):
        self._resultados = {}
        self._referencias = []

    def converter(self, valor):
        identificador = id(valor)
        if identificador in self._resultados:
            estado, conteudo = self._resultados[identificador]
            if estado == "ok":
                return conteudo
            raise _CaminhoInvalido(conteudo)

        # Referência forte até o fim da avaliação: evita reutilização de id().
        self._referencias.append(valor)
        try:
            texto = _converter_pathlike(valor)
        except _CaminhoInvalido as exc:
            self._resultados[identificador] = ("erro", str(exc))
            raise
        self._resultados[identificador] = ("ok", texto)
        return texto


def _iterar_strings(valor, _vistos=None, _cache=None):
    """Percorre strings e PathLike em qualquer profundidade suportada.

    ``_vistos`` guarda os ``id`` dos contêineres já visitados para interromper
    estruturas cíclicas. ``_cache`` garante uma única conversão por PathLike na
    avaliação. Objetos de outros tipos são ignorados, sem ``str()``.
    """
    if _cache is None:
        _cache = _CacheConversaoPathLike()
    if isinstance(valor, str):
        yield valor
        return
    if isinstance(valor, os.PathLike):
        # Não retorna: um objeto patológico que também seja contêiner tem o
        # caminho e o conteúdo inspecionados.
        yield _cache.converter(valor)
    if isinstance(valor, (dict, list, tuple, set, frozenset)):
        if _vistos is None:
            _vistos = set()
        identificador = id(valor)
        if identificador in _vistos:
            return
        _vistos.add(identificador)
        if isinstance(valor, dict):
            for chave, item in valor.items():
                yield from _iterar_strings(chave, _vistos, _cache)
                yield from _iterar_strings(item, _vistos, _cache)
        else:
            for item in valor:
                yield from _iterar_strings(item, _vistos, _cache)


def _validar_argumentos(args):
    """Valida o argumento de caminho e quaisquer valores alternativos."""
    if not isinstance(args, dict):
        return None

    cache = _CacheConversaoPathLike()

    caminho_explicito = args.get("path")
    if caminho_explicito is not None:
        if isinstance(caminho_explicito, os.PathLike):
            try:
                texto = cache.converter(caminho_explicito)
            except _CaminhoInvalido as exc:
                return str(exc)
            motivo = _motivo_protegido(texto)
            if motivo:
                return motivo
        elif not isinstance(caminho_explicito, str):
            return f"argumento de caminho inválido: {type(caminho_explicito).__name__}"

    try:
        for valor in _iterar_strings(args, _cache=cache):
            motivo = _motivo_protegido(valor)
            if motivo:
                return motivo
    except _CaminhoInvalido as exc:
        return str(exc)
    return None


class PolicyEngine:
    def __init__(self, level=Autonomy.ASSISTIDO, custom=None):
        self.level = level
        self.custom = custom or {}  # categoria -> Decision (modo Personalizado)

    def evaluate(self, spec: ToolSpec, call: ToolCall) -> PolicyDecision:
        motivo = _validar_argumentos(getattr(call, "args", None))
        if motivo:
            return PolicyDecision(Decision.DENY, motivo)
        if self.level == Autonomy.PERSONALIZADO:
            d = self.custom.get(spec.category, Decision.DENY)
            return PolicyDecision(d, f"personalizado/{spec.category}")
        d = _MATRIX[self.level][spec.risk]
        return PolicyDecision(d, f"{self.level.name}/{spec.risk.name}")
