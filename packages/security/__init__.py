"""Policy Engine: independente do modelo, valida a operação real."""
import ntpath
import os
import posixpath
import re

from contracts import Autonomy, Risk, Decision, PolicyDecision, ToolSpec, ToolCall

# Segurança obrigatória: vale mesmo na autonomia Total.
# Mantidos exatamente como definidos pelo projeto (PC-003 apenas corrige a
# comparação, não amplia nem reduz a lista de raízes protegidas).
BLOCKED_PREFIXES = ("/data/app", "/data/data", "/system", "C:\\Windows\\System32")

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


def _motivo_protegido(valor):
    """Devolve o motivo do bloqueio ou ``None`` quando o valor é permitido.

    A comparação é feita por componentes (``commonpath``), com normalização
    controlada e sem depender de ``startswith``. Caminhos vazios e valores sem
    sintaxe de caminho não são bloqueados.
    """
    if not isinstance(valor, str) or not valor.strip():
        return None

    valor = _remover_prefixo_estendido(valor)
    estilo = _estilo_do_caminho(valor)
    modulo = _modulo_de(estilo)
    alvo, expandido = _normalizar(valor, estilo)

    if estilo == "posix":
        # POSIX preserva "//" no normpath; tratar como raiz única evita uma
        # representação alternativa da mesma raiz protegida.
        while alvo.startswith("//"):
            alvo = alvo[1:]

    if _VARIAVEL_NAO_RESOLVIDA.search(expandido) and _parece_caminho(valor):
        return f"caminho ambíguo (variável de ambiente não resolvida): {valor}"

    if estilo == "windows":
        unidade, _ = ntpath.splitdrive(expandido)
        if unidade and not ntpath.isabs(expandido):
            # C:foo depende do diretório corrente da unidade; não é possível
            # provar que está fora das raízes protegidas.
            return f"caminho ambíguo (relativo à unidade): {valor}"

    if not modulo.isabs(alvo):
        if estilo == "windows":
            # Caminho relativo sem unidade não pode ser provado contra as
            # raízes Windows absolutas; não é classificado como protegido.
            return None
        # POSIX: ancora na raiz para comparação conservadora.
        alvo = posixpath.sep + alvo

    for raiz in BLOCKED_PREFIXES:
        if _estilo_do_caminho(raiz) != estilo:
            continue
        base, _ = _normalizar(raiz, estilo)
        try:
            if modulo.commonpath([alvo, base]) == base:
                return f"caminho protegido: {valor}"
        except (ValueError, TypeError):
            continue
    return None


def _iterar_strings(valor):
    if isinstance(valor, str):
        yield valor
    elif isinstance(valor, dict):
        for chave, item in valor.items():
            if isinstance(chave, str):
                yield chave
            yield from _iterar_strings(item)
    elif isinstance(valor, (list, tuple, set, frozenset)):
        for item in valor:
            yield from _iterar_strings(item)


def _validar_argumentos(args):
    """Valida o argumento de caminho e quaisquer valores alternativos."""
    if not isinstance(args, dict):
        return None

    caminho_explicito = args.get("path")
    if caminho_explicito is not None:
        if isinstance(caminho_explicito, os.PathLike):
            motivo = _motivo_protegido(os.fspath(caminho_explicito))
            if motivo:
                return motivo
        elif not isinstance(caminho_explicito, str):
            return f"argumento de caminho inválido: {type(caminho_explicito).__name__}"

    for valor in _iterar_strings(args):
        motivo = _motivo_protegido(valor)
        if motivo:
            return motivo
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
