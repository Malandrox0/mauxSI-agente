#!/usr/bin/env python3
"""Leitor de metadados GGUF (Fase C3.2), só biblioteca padrão.

Lê só o cabeçalho e os metadados escalares; arrays grandes (tokenizer) são
pulados. Nunca carrega o modelo na memória.

Uso:
    from gguf import analyze
    info = analyze("modelo.gguf")
"""
import os
import re
import struct

MAGIC = b"GGUF"
SUPPORTED_VERSIONS = (2, 3)
DEFAULT_MAX_METADATA = 8 * 1024 * 1024

# Tipos de valor do GGUF.
_T_UINT8, _T_INT8, _T_UINT16, _T_INT16 = 0, 1, 2, 3
_T_UINT32, _T_INT32, _T_FLOAT32, _T_BOOL = 4, 5, 6, 7
_T_STRING, _T_ARRAY, _T_UINT64, _T_INT64, _T_FLOAT64 = 8, 9, 10, 11, 12

_SCALAR = {
    _T_UINT8: ("<B", 1),
    _T_INT8: ("<b", 1),
    _T_UINT16: ("<H", 2),
    _T_INT16: ("<h", 2),
    _T_UINT32: ("<I", 4),
    _T_INT32: ("<i", 4),
    _T_FLOAT32: ("<f", 4),
    _T_BOOL: ("<B", 1),
    _T_UINT64: ("<Q", 8),
    _T_INT64: ("<q", 8),
    _T_FLOAT64: ("<d", 8),
}

# `general.file_type` do llama.cpp.
_QUANTS = {
    0: "F32", 1: "F16", 2: "Q4_0", 3: "Q4_1",
    6: "Q5_0", 7: "Q5_1", 8: "Q8_0", 9: "Q8_1",
    10: "Q2_K", 11: "Q3_K_S", 12: "Q3_K_M", 13: "Q3_K_L",
    14: "Q4_K_S", 15: "Q4_K_M", 16: "Q5_K_S", 17: "Q5_K_M",
    18: "Q6_K", 19: "IQ2_XXS", 20: "IQ2_XS", 21: "IQ3_XXS",
    22: "IQ1_S", 23: "IQ4_NL", 24: "IQ3_S", 25: "IQ2_S",
    26: "IQ4_XS", 27: "IQ1_M", 28: "BF16",
    29: "Q4_0_4_4", 30: "Q4_0_4_8", 31: "Q4_0_8_8",
    32: "TQ1_0", 33: "TQ2_0", 34: "IQ4_NL_4_4",
    35: "IQ4_NL_4_8", 36: "IQ4_NL_8_8",
}

_QUANT_RE = re.compile(
    r"(IQ\d+_[A-Z]+(?:_[A-Z0-9]+)?|Q\d+_K_[SML]|Q\d+_K|Q\d+_\d+_\d+"
    r"|Q\d+_\d|Q\d+_K|Q\d+|BF16|F16|F32)",
    re.IGNORECASE,
)


class GgufError(ValueError):
    """Arquivo inválido, truncado ou versão não suportada."""


class _Limit(Exception):
    pass


class _Reader:
    def __init__(self, stream, limit):
        self.stream = stream
        self.limit = limit
        self.pos = 0

    def read(self, size):
        if size < 0:
            raise GgufError("tamanho negativo")
        if self.limit is not None and self.pos + size > self.limit:
            raise _Limit()
        data = self.stream.read(size)
        if len(data) != size:
            raise GgufError("arquivo GGUF truncado")
        self.pos += size
        return data

    def skip(self, size):
        remaining = size
        while remaining > 0:
            chunk = self.read(min(remaining, 65536))
            remaining -= len(chunk)

    def u32(self):
        return struct.unpack("<I", self.read(4))[0]

    def u64(self):
        return struct.unpack("<Q", self.read(8))[0]

    def string(self, max_len=1_000_000):
        length = self.u64()
        if length > max_len:
            raise GgufError("string GGUF grande demais")
        return self.read(length).decode("utf-8", "replace")


def _skip_value(reader, type_id):
    if type_id == _T_STRING:
        reader.skip(reader.u64())
        return
    if type_id == _T_ARRAY:
        item_type = reader.u32()
        count = reader.u64()
        if count > 100_000_000:
            raise GgufError("array GGUF grande demais")
        for _ in range(count):
            _skip_value(reader, item_type)
        return
    scalar = _SCALAR.get(type_id)
    if scalar is None:
        raise GgufError("tipo GGUF desconhecido: %d" % type_id)
    reader.skip(scalar[1])


def _read_value(reader, type_id):
    if type_id == _T_STRING:
        return reader.string()
    if type_id == _T_ARRAY:
        _skip_value(reader, type_id)
        return None
    scalar = _SCALAR.get(type_id)
    if scalar is None:
        raise GgufError("tipo GGUF desconhecido: %d" % type_id)
    fmt, size = scalar
    value = struct.unpack(fmt, reader.read(size))[0]
    if type_id == _T_BOOL:
        return bool(value)
    return value


def read_metadata(source, max_bytes=DEFAULT_MAX_METADATA,
                  stop_prefixes=("tokenizer.",)):
    """Lê o cabeçalho e devolve metadados escalares.

    ``source`` pode ser caminho ou arquivo aberto em binário. Para no primeiro
    prefixo de ``stop_prefixes`` (tokenizer) para não varrer o vocabulário.
    """
    close = False
    if isinstance(source, (str, bytes, os.PathLike)):
        stream = open(source, "rb")
        close = True
    else:
        stream = source
    try:
        reader = _Reader(stream, max_bytes)
        if reader.read(4) != MAGIC:
            raise GgufError("não é um arquivo GGUF (magic inválido)")
        version = reader.u32()
        if version not in SUPPORTED_VERSIONS:
            raise GgufError("versão GGUF não suportada: %d" % version)
        tensor_count = reader.u64()
        kv_count = reader.u64()
        if kv_count > 1_000_000:
            raise GgufError("metadados GGUF suspeitos (kv_count=%d)" % kv_count)

        metadata = {}
        truncated = False
        for _ in range(kv_count):
            try:
                key = reader.string()
                type_id = reader.u32()
                if stop_prefixes and any(key.startswith(p) for p in stop_prefixes):
                    truncated = True
                    break
                metadata[key] = _read_value(reader, type_id)
            except _Limit:
                truncated = True
                break
        return {
            "version": version,
            "tensor_count": tensor_count,
            "metadata_kv_count": kv_count,
            "metadata": metadata,
            "metadata_bytes": reader.pos,
            "truncated": truncated,
        }
    except _Limit:
        raise GgufError("metadados GGUF maiores que o limite de %d bytes" % max_bytes)
    finally:
        if close:
            stream.close()


def quant_name(file_type):
    if isinstance(file_type, int):
        return _QUANTS.get(file_type, "desconhecida")
    return "desconhecida"


def infer_quant(*names):
    """Descobre a quantização pelo nome do arquivo quando o metadata não traz."""
    for name in names:
        if not name:
            continue
        found = _QUANT_RE.search(os.path.basename(str(name)))
        if found:
            return found.group(1).upper()
    return "?"


def summarize(result, filename=None, file_size=None):
    meta = result.get("metadata", {})
    arch = meta.get("general.architecture") or "?"
    name = (
        meta.get("general.name")
        or meta.get("general.basename")
        or (os.path.basename(filename) if filename else None)
        or "?"
    )
    quant = quant_name(meta.get("general.file_type"))
    if quant in ("desconhecida", "?"):
        quant = infer_quant(filename, name)
    context = None
    for key in (
        "%s.context_length" % arch,
        "llama.context_length",
        "general.context_length",
        "%s.n_ctx_train" % arch,
    ):
        value = meta.get(key)
        if isinstance(value, int) and value > 0:
            context = value
            break
    parameters = meta.get("general.parameter_count")
    if not isinstance(parameters, int):
        parameters = meta.get("%s.parameter_count" % arch)
    return {
        "name": str(name),
        "architecture": str(arch),
        "quant": quant,
        "context_length": context,
        "parameter_count": parameters if isinstance(parameters, int) else None,
        "file_type": meta.get("general.file_type"),
        "size_label": meta.get("general.size_label"),
        "tensor_count": result.get("tensor_count"),
        "version": result.get("version"),
        "file_size": file_size,
        "metadata_bytes": result.get("metadata_bytes"),
        "truncated": result.get("truncated", False),
    }


def analyze(path, max_bytes=DEFAULT_MAX_METADATA):
    size = os.path.getsize(path)
    result = read_metadata(path, max_bytes=max_bytes)
    info = summarize(result, filename=path, file_size=size)
    info["metadata"] = result.get("metadata", {})
    return info


def format_size(value):
    if not isinstance(value, (int, float)) or value <= 0:
        return "?"
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(value)
    for unit in units:
        if size < 1024 or unit == units[-1]:
            return ("%.2f %s" % (size, unit)).replace(".00 ", " ")
        size /= 1024.0
    return "?"
