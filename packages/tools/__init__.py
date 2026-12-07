from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence, Tuple

from contracts import Risk, ToolSpec
from security import SAFE, WorkspacePolicy


class RegistryIntegrityError(RuntimeError):
    """Registro cujo snapshot ou manifesto nao corresponde mais ao original."""


def _validar_texto(valor: Any, campo: str, *, vazio_ok: bool = False) -> str:
    if type(valor) is not str:
        raise ValueError(f"{campo} inválido: tipo {type(valor).__name__}")
    if not vazio_ok and not valor.strip():
        raise ValueError(f"{campo} inválido: vazio")
    return valor


def _normalizar_plataformas(valor: Any, campo: str) -> Tuple[str, ...]:
    if not isinstance(valor, (tuple, list)):
        raise ValueError(f"{campo} inválido: plataformas devem ser tupla/lista")
    if not valor:
        raise ValueError(f"{campo} inválido: nenhuma plataforma declarada")
    plataformas = []
    for plataforma in valor:
        if type(plataforma) is not str or not plataforma.strip():
            raise ValueError(f"{campo} inválido: plataforma não textual")
        if plataforma != plataforma.strip():
            raise ValueError(f"{campo} inválido: plataforma com espaços")
        plataformas.append(plataforma)
    return tuple(plataformas)


@dataclass(frozen=True)
class ToolManifest:
    """Declaracao revisada de uma ferramenta.

    O manifesto nao prova o comportamento de uma funcao Python arbitraria; ele
    registra a revisao explicita de nome, risco e plataformas. Ferramentas de
    producao devem ser registradas com ``reviewed=True``.
    """

    name: str
    risk: Risk
    platforms: tuple
    reviewed: bool
    source: str = ""

    def __post_init__(self) -> None:
        _validar_texto(self.name, "nome do manifesto")
        if not isinstance(self.risk, Risk):
            raise ValueError("risco do manifesto inválido")
        if type(self.reviewed) is not bool:
            raise ValueError("reviewed deve ser booleano")
        _validar_texto(self.source, "source do manifesto", vazio_ok=True)
        plataformas = _normalizar_plataformas(self.platforms, "manifesto")
        object.__setattr__(self, "platforms", plataformas)

    @classmethod
    def from_spec(
        cls,
        spec: ToolSpec,
        *,
        source: str = "",
        reviewed: bool = True,
    ) -> "ToolManifest":
        """Cria um manifesto a partir de um spec.

        Use somente em codigo de composicao confiavel; ``reviewed=True`` e uma
        declaracao de revisao, nao uma prova de comportamento.
        """
        return cls(
            name=spec.name,
            risk=spec.risk,
            platforms=_normalizar_plataformas(spec.platforms, "spec"),
            reviewed=reviewed,
            source=source,
        )


def _fingerprint(
    name: str,
    category: str,
    description: str,
    risk: Risk,
    platforms: Tuple[str, ...],
    manifest: ToolManifest,
    fn: Callable,
) -> str:
    payload = repr(
        (
            name,
            category,
            description,
            risk.value,
            platforms,
            manifest.name,
            manifest.risk.value,
            manifest.platforms,
            manifest.reviewed,
            manifest.source,
            id(fn),
        )
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class RegisteredTool:
    """Snapshot imutavel dos metadados revisados de uma ferramenta."""

    name: str
    category: str
    description: str
    risk: Risk
    platforms: Tuple[str, ...]
    fn: Callable
    manifest: ToolManifest
    fingerprint: str

    def to_spec(self) -> ToolSpec:
        """Devolve uma copia independente do contrato publico."""
        return ToolSpec(
            name=self.name,
            category=self.category,
            description=self.description,
            risk=self.risk,
            platforms=self.platforms,
        )


def _verificar_snapshot(registro: Any) -> None:
    if not isinstance(registro, RegisteredTool):
        raise RegistryIntegrityError("snapshot de registro inválido")

    _validar_texto(registro.name, "nome registrado")
    _validar_texto(registro.category, "categoria registrada")
    _validar_texto(registro.description, "descrição registrada", vazio_ok=True)
    if not isinstance(registro.risk, Risk):
        raise RegistryIntegrityError("risco registrado inválido")
    plataformas = _normalizar_plataformas(registro.platforms, "registro")
    if plataformas != registro.platforms:
        raise RegistryIntegrityError("plataformas do registro foram alteradas")
    if not callable(registro.fn):
        raise RegistryIntegrityError("função registrada inválida")

    manifesto = registro.manifest
    if not isinstance(manifesto, ToolManifest):
        raise RegistryIntegrityError("manifesto ausente ou inválido")
    if manifesto.reviewed is not True:
        raise RegistryIntegrityError("ferramenta não revisada")
    if manifesto.name != registro.name:
        raise RegistryIntegrityError("nome diverge do manifesto")
    if manifesto.risk != registro.risk:
        raise RegistryIntegrityError("risco diverge do manifesto")
    if tuple(manifesto.platforms) != registro.platforms:
        raise RegistryIntegrityError("plataformas divergem do manifesto")

    esperado = _fingerprint(
        registro.name,
        registro.category,
        registro.description,
        registro.risk,
        registro.platforms,
        manifesto,
        registro.fn,
    )
    if registro.fingerprint != esperado:
        raise RegistryIntegrityError("fingerprint do registro não confere")


def verify_registered_tool(registro: Any) -> None:
    """Valida publicamente um snapshot recebido de qualquer registry."""
    _verificar_snapshot(registro)


class ToolRegistry:
    def __init__(self):
        self._tools = {}

    def register(
        self,
        spec: ToolSpec,
        fn: Callable,
        manifest: Optional[ToolManifest] = None,
    ) -> RegisteredTool:
        if not isinstance(spec, ToolSpec):
            raise TypeError("spec deve ser ToolSpec")
        if not callable(fn):
            raise TypeError("fn deve ser chamavel")
        if manifest is None:
            raise ValueError("manifesto revisado é obrigatório")
        if not isinstance(manifest, ToolManifest):
            raise TypeError("manifest deve ser ToolManifest")

        nome = _validar_texto(spec.name, "nome da ferramenta")
        categoria = _validar_texto(spec.category, "categoria da ferramenta")
        descricao = _validar_texto(
            spec.description, "descrição da ferramenta", vazio_ok=True
        )
        if not isinstance(spec.risk, Risk):
            raise ValueError("risco da ferramenta inválido")
        plataformas = _normalizar_plataformas(spec.platforms, "ferramenta")

        if manifest.reviewed is not True:
            raise ValueError(f"ferramenta não revisada: {nome}")
        if manifest.name != nome:
            raise ValueError(
                f"manifesto não corresponde ao nome: {manifest.name!r} != {nome!r}"
            )
        if manifest.risk != spec.risk:
            raise ValueError(f"risco do manifesto não corresponde ao spec: {nome}")
        if tuple(manifest.platforms) != plataformas:
            raise ValueError(
                f"plataformas do manifesto não correspondem ao spec: {nome}"
            )
        if nome in self._tools:
            raise ValueError(f"ferramenta já registrada: {nome}")

        fingerprint = _fingerprint(
            nome,
            categoria,
            descricao,
            spec.risk,
            plataformas,
            manifest,
            fn,
        )
        snapshot = RegisteredTool(
            name=nome,
            category=categoria,
            description=descricao,
            risk=spec.risk,
            platforms=plataformas,
            fn=fn,
            manifest=manifest,
            fingerprint=fingerprint,
        )
        self._tools[nome] = snapshot
        return snapshot

    def resolve(self, name: str) -> Optional[RegisteredTool]:
        """Devolve o snapshot confiavel ou nega se a integridade falhar."""
        registro = self._tools.get(name)
        if registro is None:
            return None
        _verificar_snapshot(registro)
        return registro

    def get(self, name):
        """Compatibilidade: devolve copia do ToolSpec e a funcao registrada."""
        registro = self.resolve(name)
        if registro is None:
            return None
        return registro.to_spec(), registro.fn

    def list(self):
        return [self.resolve(nome).to_spec() for nome in list(self._tools)]

    def manifest(self, name) -> Optional[ToolManifest]:
        registro = self.resolve(name)
        return registro.manifest if registro is not None else None


def _validar_max_bytes(max_bytes: Any) -> int:
    if type(max_bytes) is bool or not isinstance(max_bytes, int):
        raise TypeError("max_bytes deve ser um inteiro")
    if max_bytes < 0 or max_bytes > 10_000_000:
        raise ValueError("max_bytes fora do intervalo permitido")
    return max_bytes


def create_read_file(workspace_policy: WorkspacePolicy) -> Callable[..., str]:
    """Cria ``read_file`` limitado ao workspace configurado.

    A validacao e repetida imediatamente antes do ``open`` para reduzir a
    janela TOCTOU. A operacao ainda nao e atomica no nivel do sistema
    operacional; essa limitacao e documentada.
    """

    def read_file(path: str, max_bytes: int = 100_000) -> str:
        limite = _validar_max_bytes(max_bytes)

        primeira = workspace_policy.validate_read(path)
        if primeira.status != SAFE:
            raise PermissionError(f"acesso negado: {primeira.reason}")

        # Revalidacao imediata antes da operacao real.
        segunda = workspace_policy.validate_read(path)
        if segunda.status != SAFE:
            raise PermissionError(f"acesso negado: {segunda.reason}")

        alvo = segunda.resolved or path
        with open(alvo, "r", encoding="utf-8", errors="replace") as arquivo:
            return arquivo.read(limite)

    return read_file


def _read_file(path: str, max_bytes: int = 100_000) -> str:
    """Funcao historica mantida fail-closed.

    Sem uma ``WorkspacePolicy`` explicita nao ha como provar que o caminho
    esta dentro de uma raiz permitida; portanto a leitura e negada.
    """
    raise PermissionError(
        "read_file exige WorkspacePolicy explícita; use create_read_file()"
    )


READ_FILE = ToolSpec("read_file", "arquivos", "Lê um arquivo de texto", Risk.READ)
READ_FILE_MANIFEST = ToolManifest.from_spec(
    READ_FILE, source="tools.default_registry"
)


def default_registry(
    workspace: Optional[Any] = None,
    *,
    workspace_policy: Optional[WorkspacePolicy] = None,
) -> ToolRegistry:
    if workspace_policy is not None:
        policy = workspace_policy
    else:
        if workspace is None:
            roots: Sequence[str] = ()
        elif isinstance(workspace, str):
            roots = (workspace,)
        else:
            roots = tuple(workspace)
        policy = WorkspacePolicy(roots)

    registry = ToolRegistry()
    registry.register(
        READ_FILE,
        create_read_file(policy),
        manifest=READ_FILE_MANIFEST,
    )
    return registry
