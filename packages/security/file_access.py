"""Acesso a arquivos com identidade verificada por handle.

No Windows, o arquivo e aberto com ``CreateFileW`` usando
``FILE_FLAG_OPEN_REPARSE_POINT``. A identidade do objeto aberto e conferida
com ``GetFileInformationByHandle`` e ``GetFinalPathNameByHandleW`` antes de
qualquer leitura/escrita. Isso elimina a separacao entre "validar o caminho" e
"abrir o caminho por nome": a operacao usa o handle ja aberto.

Garantias e limites:

* hard links com ``nNumberOfLinks > 1`` sao negados;
* reparse points no componente final nao sao seguidos e sao negados;
* o caminho final do handle precisa coincidir com o caminho validado e estar
  dentro do workspace;
* em plataformas sem mecanismo equivalente de identidade por handle, a
  operacao falha fechada (``NativeFileAccessUnavailable``).

Isso nao e sandbox nem isolamento de processo. Ainda pode haver alteracao do
conteudo do arquivo por outro processo depois da abertura; a identidade do
objeto, porem, permanece a do handle.
"""
from __future__ import annotations

import os
import stat
import tempfile
import uuid
from dataclasses import dataclass
from typing import Any, Optional, Tuple

from .paths import (
    SAFE,
    WorkspacePolicy,
    normalize_comparison,
    strip_extended_prefix,
)


class FileIdentityError(PermissionError):
    """Identidade ou confinabilidade do arquivo nao puderam ser comprovadas."""


class NativeFileAccessUnavailable(FileIdentityError):
    """Plataforma sem mecanismo nativo de verificacao por handle."""


@dataclass(frozen=True)
class FileIdentity:
    """Identidade do objeto efetivamente aberto."""

    volume_serial: int
    file_index_high: int
    file_index_low: int
    links: int
    attributes: int
    final_path: str

    @property
    def file_id(self) -> Tuple[int, int, int]:
        return (self.volume_serial, self.file_index_high, self.file_index_low)


def same_file_identity(primeiro: FileIdentity, segundo: FileIdentity) -> bool:
    """Compara volume e file ID de dois handles/identidades."""
    return primeiro.file_id == segundo.file_id


if os.name == "nt":  # pragma: no cover - validado no Windows real
    import ctypes
    from ctypes import wintypes

    _GENERIC_READ = 0x80000000
    _GENERIC_WRITE = 0x40000000
    _DELETE = 0x00010000
    _FILE_SHARE_READ = 0x00000001
    _FILE_SHARE_WRITE = 0x00000002
    _FILE_SHARE_DELETE = 0x00000004
    _OPEN_EXISTING = 3
    _CREATE_NEW = 1
    _FILE_ATTRIBUTE_NORMAL = 0x00000080
    _FILE_ATTRIBUTE_DIRECTORY = 0x00000010
    _FILE_ATTRIBUTE_REPARSE_POINT = 0x00000400
    _FILE_FLAG_OPEN_REPARSE_POINT = 0x00200000
    _FILE_FLAG_DELETE_ON_CLOSE = 0x04000000
    _INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    _kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

    class _BY_HANDLE_FILE_INFORMATION(ctypes.Structure):
        _fields_ = [
            ("dwFileAttributes", wintypes.DWORD),
            ("ftCreationTime", wintypes.FILETIME),
            ("ftLastAccessTime", wintypes.FILETIME),
            ("ftLastWriteTime", wintypes.FILETIME),
            ("dwVolumeSerialNumber", wintypes.DWORD),
            ("nFileSizeHigh", wintypes.DWORD),
            ("nFileSizeLow", wintypes.DWORD),
            ("nNumberOfLinks", wintypes.DWORD),
            ("nFileIndexHigh", wintypes.DWORD),
            ("nFileIndexLow", wintypes.DWORD),
        ]

    _CreateFileW = _kernel32.CreateFileW
    _CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    _CreateFileW.restype = wintypes.HANDLE

    _GetFileInformationByHandle = _kernel32.GetFileInformationByHandle
    _GetFileInformationByHandle.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_BY_HANDLE_FILE_INFORMATION),
    ]
    _GetFileInformationByHandle.restype = wintypes.BOOL

    _GetFinalPathNameByHandleW = _kernel32.GetFinalPathNameByHandleW
    _GetFinalPathNameByHandleW.argtypes = [
        wintypes.HANDLE,
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    _GetFinalPathNameByHandleW.restype = wintypes.DWORD

    _CloseHandle = _kernel32.CloseHandle
    _CloseHandle.argtypes = [wintypes.HANDLE]
    _CloseHandle.restype = wintypes.BOOL


def _windows_handle_info(handle: int) -> FileIdentity:
    info = _BY_HANDLE_FILE_INFORMATION()
    if not _GetFileInformationByHandle(handle, ctypes.byref(info)):
        raise ctypes.WinError(ctypes.get_last_error())

    tamanho = 32768
    while True:
        buffer = ctypes.create_unicode_buffer(tamanho)
        necessario = _GetFinalPathNameByHandleW(handle, buffer, tamanho, 0)
        if necessario == 0:
            raise ctypes.WinError(ctypes.get_last_error())
        if necessario < tamanho:
            final = strip_extended_prefix(buffer.value)
            break
        tamanho = necessario + 1

    return FileIdentity(
        volume_serial=int(info.dwVolumeSerialNumber),
        file_index_high=int(info.nFileIndexHigh),
        file_index_low=int(info.nFileIndexLow),
        links=int(info.nNumberOfLinks),
        attributes=int(info.dwFileAttributes),
        final_path=final,
    )


def _windows_open_handle(
    caminho: str,
    acesso: int,
    criacao: int,
    flags_extras: int = 0,
) -> int:
    handle = _CreateFileW(
        caminho,
        acesso,
        _FILE_SHARE_READ | _FILE_SHARE_WRITE | _FILE_SHARE_DELETE,
        None,
        criacao,
        _FILE_ATTRIBUTE_NORMAL | _FILE_FLAG_OPEN_REPARSE_POINT | flags_extras,
        None,
    )
    if not handle or int(handle) == _INVALID_HANDLE_VALUE:
        raise ctypes.WinError(ctypes.get_last_error())
    return int(handle)


def _windows_close(handle: int) -> None:
    if handle:
        _CloseHandle(handle)


def _validar_identidade(
    policy: WorkspacePolicy,
    caminho_esperado: str,
    identidade: FileIdentity,
) -> None:
    if identidade.attributes & _FILE_ATTRIBUTE_REPARSE_POINT:
        raise FileIdentityError(
            "arquivo aberto e symlink, junction ou reparse point"
        )
    if identidade.attributes & _FILE_ATTRIBUTE_DIRECTORY:
        raise FileIdentityError("arquivo aberto e um diretorio")
    if identidade.links != 1:
        raise FileIdentityError(
            "arquivo possui multiplos hard links; confinamento nao comprovado"
        )

    validacao = policy.validate_read(identidade.final_path)
    if validacao.status != SAFE:
        raise FileIdentityError(
            f"caminho final do handle nao e seguro: {validacao.reason}"
        )

    estilo = "windows" if policy.is_windows else "posix"
    if normalize_comparison(identidade.final_path, estilo) != normalize_comparison(
        caminho_esperado, estilo
    ):
        raise FileIdentityError(
            "caminho final do handle diverge do caminho validado"
        )


def _open_verified_windows(
    policy: WorkspacePolicy,
    caminho: str,
    *,
    escrita: bool,
    criacao: int,
    delete_on_close: bool = False,
) -> Tuple[int, FileIdentity]:
    acesso = _GENERIC_READ
    if escrita:
        acesso |= _GENERIC_WRITE | _DELETE
    flags = _FILE_FLAG_DELETE_ON_CLOSE if delete_on_close else 0
    handle = _windows_open_handle(caminho, acesso, criacao, flags)
    try:
        identidade = _windows_handle_info(handle)
        _validar_identidade(policy, caminho, identidade)
        return handle, identidade
    except Exception:
        _windows_close(handle)
        raise


def _open_verified_posix(
    policy: WorkspacePolicy,
    caminho: str,
    *,
    flags: int,
    modo: int = 0o600,
) -> Tuple[int, os.stat_result, str]:
    nofollow = getattr(os, "O_NOFOLLOW", 0)
    fd = os.open(caminho, flags | nofollow, modo)
    try:
        info = os.fstat(fd)
        if stat.S_ISLNK(info.st_mode):
            raise FileIdentityError("arquivo aberto e symlink")
        if not stat.S_ISREG(info.st_mode):
            raise FileIdentityError("arquivo aberto nao e regular")
        if info.st_nlink != 1:
            raise FileIdentityError(
                "arquivo possui multiplos hard links; confinamento nao comprovado"
            )
        procurado = f"/proc/self/fd/{fd}"
        if not os.path.exists(procurado):
            raise NativeFileAccessUnavailable(
                "verificacao de identidade por handle nao disponivel"
            )
        final = os.path.realpath(procurado)
        _validar_identidade_posix(policy, caminho, final)
        return fd, info, final
    except Exception:
        os.close(fd)
        raise


def _validar_identidade_posix(
    policy: WorkspacePolicy, caminho_esperado: str, final: str
) -> None:
    validacao = policy.validate_read(final)
    if validacao.status != SAFE:
        raise FileIdentityError(
            f"caminho final do handle nao e seguro: {validacao.reason}"
        )
    if normalize_comparison(final, "posix") != normalize_comparison(
        caminho_esperado, "posix"
    ):
        raise FileIdentityError(
            "caminho final do handle diverge do caminho validado"
        )


def open_verified_read(
    policy: WorkspacePolicy, caminho: str
) -> Tuple[Any, FileIdentity]:
    """Abre para leitura e devolve ``(arquivo_texto, identidade)``.

    A validacao de politica ocorre antes e a identidade do handle e validada
    depois da abertura. Qualquer divergencia nega.
    """
    primeira = policy.validate_read(caminho)
    if primeira.status != SAFE:
        raise PermissionError(f"acesso negado: {primeira.reason}")
    alvo = primeira.resolved or caminho

    if os.name == "nt":  # pragma: no cover - Windows real
        import msvcrt

        handle, identidade = _open_verified_windows(
            policy, alvo, escrita=False, criacao=_OPEN_EXISTING
        )
        try:
            fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
        except Exception:
            _windows_close(handle)
            raise
        try:
            arquivo = os.fdopen(fd, "r", encoding="utf-8", errors="replace")
        except Exception:
            os.close(fd)
            raise
        return arquivo, identidade

    fd, info, final = _open_verified_posix(
        policy, alvo, flags=os.O_RDONLY
    )
    identidade = FileIdentity(
        volume_serial=int(getattr(info, "st_dev", 0)),
        file_index_high=int(getattr(info, "st_ino", 0) >> 32),
        file_index_low=int(getattr(info, "st_ino", 0) & 0xFFFFFFFF),
        links=int(info.st_nlink),
        attributes=0,
        final_path=final,
    )
    arquivo = os.fdopen(fd, "r", encoding="utf-8", errors="replace")
    return arquivo, identidade


def read_file_verified(
    policy: WorkspacePolicy, caminho: str, max_bytes: int
) -> str:
    """Le no maximo ``max_bytes`` do arquivo cuja identidade foi verificada."""
    arquivo, _identidade = open_verified_read(policy, caminho)
    try:
        return arquivo.read(max_bytes)
    finally:
        arquivo.close()


def create_verified_temp_file(
    policy: WorkspacePolicy,
    diretorio: str,
    conteudo: str,
    *,
    prefixo: str = ".mauxsi-probe-",
    sufixo: str = ".tmp",
) -> FileIdentity:
    """Cria, verifica e remove (delete-on-close) um arquivo temporario.

    Usado apenas por operacao diagnostica de risco WRITE. O arquivo e criado
    com ``CREATE_NEW`` e ``FILE_FLAG_DELETE_ON_CLOSE``; a identidade e o
    caminho final do handle sao validados antes da escrita.
    """
    if os.name != "nt":  # pragma: no cover - probe e Windows-only
        raise NativeFileAccessUnavailable(
            "probe de escrita exige verificacao de identidade por handle"
        )

    import msvcrt

    if not os.path.isdir(diretorio):
        raise PermissionError("workspace de escrita inexistente ou nao e diretorio")
    validacao_dir = policy.validate_read(diretorio)
    if validacao_dir.status != SAFE:
        raise PermissionError(
            f"workspace de escrita negado: {validacao_dir.reason}"
        )

    ultimo_erro: Optional[Exception] = None
    for _tentativa in range(8):
        nome = f"{prefixo}{uuid.uuid4().hex}{sufixo}"
        caminho = os.path.join(diretorio, nome)
        try:
            handle, identidade = _open_verified_windows(
                policy,
                caminho,
                escrita=True,
                criacao=_CREATE_NEW,
                delete_on_close=True,
            )
        except FileIdentityError:
            raise
        except OSError as exc:
            # Colisao de nome e improvavel; tenta outro apenas nesse caso.
            if getattr(exc, "winerror", None) not in (80, 183) and getattr(
                exc, "errno", None
            ) != 17:
                raise
            ultimo_erro = exc
            continue

        try:
            fd = msvcrt.open_osfhandle(handle, os.O_WRONLY)
        except Exception:
            _windows_close(handle)
            raise
        try:
            os.write(fd, conteudo.encode("utf-8"))
            os.fsync(fd)
        finally:
            os.close(fd)
        return identidade
    raise FileIdentityError(
        f"nao foi possivel criar arquivo temporario verificado: {ultimo_erro}"
    )
