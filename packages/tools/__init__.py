from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence, Tuple

from contracts import Risk, ToolSpec
from security import SAFE, WorkspacePolicy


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


class ToolRegistry:
    def __init__(self):
        self._tools = {}
        self._manifests = {}

    def register(self, spec: ToolSpec, fn: Callable, manifest: Optional[ToolManifest] = None):
        if not isinstance(spec, ToolSpec):
            raise TypeError("spec deve ser ToolSpec")
        if not callable(fn):
            raise TypeError("fn deve ser chamavel")
        if manifest is not None:
            if not isinstance(manifest, ToolManifest):
                raise TypeError("manifest deve ser ToolManifest")
            if manifest.reviewed is not True:
                raise ValueError(f"ferramenta não revisada: {spec.name}")
            if manifest.name != spec.name:
                raise ValueError(
                    f"manifesto não corresponde ao nome: {manifest.name!r} != {spec.name!r}"
                )
            if manifest.risk != spec.risk:
                raise ValueError(
                    f"risco do manifesto não corresponde ao spec: {spec.name}"
                )
            try:
                plataformas_manifesto = tuple(manifest.platforms)
                plataformas_spec = tuple(spec.platforms)
            except TypeError as exc:
                raise ValueError(
                    f"metadados de plataforma inválidos: {spec.name}"
                ) from exc
            if plataformas_manifesto != plataformas_spec:
                raise ValueError(
                    f"plataformas do manifesto não correspondem ao spec: {spec.name}"
                )
            self._manifests[spec.name] = manifest
        self._tools[spec.name] = (spec, fn)

    def get(self, name):
        return self._tools.get(name)

    def list(self):
        return [s for s, _ in self._tools.values()]

    def manifest(self, name) -> Optional[ToolManifest]:
        return self._manifests.get(name)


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
READ_FILE_MANIFEST = ToolManifest(
    name=READ_FILE.name,
    risk=READ_FILE.risk,
    platforms=READ_FILE.platforms,
    reviewed=True,
    source="tools.default_registry",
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
