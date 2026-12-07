"""Identificacao e validacao da plataforma real do runtime."""
from __future__ import annotations

import os
import platform as _platform
import sys
from typing import Optional


def current_platform() -> str:
    """Devolve ``windows``, ``android``, ``linux``, ``darwin`` ou ``unknown``."""
    if sys.platform.startswith("win"):
        return "windows"
    if (
        sys.platform == "android"
        or os.environ.get("ANDROID_ROOT")
        or _platform.system().strip().lower() == "android"
    ):
        return "android"
    if sys.platform.startswith("linux"):
        return "linux"
    if sys.platform == "darwin":
        return "darwin"
    return "unknown"


def platform_reason(spec: object) -> Optional[str]:
    """Motivo de incompatibilidade ou ``None`` quando a plataforma e aceita."""
    plataformas = getattr(spec, "platforms", None)
    if not isinstance(plataformas, (tuple, list, set, frozenset)):
        return "metadados de plataforma inválidos"
    if not plataformas:
        return "ferramenta sem plataformas declaradas"

    normalizadas = set()
    for plataforma in plataformas:
        if type(plataforma) is not str or not plataforma.strip():
            return "metadados de plataforma inválidos"
        normalizadas.add(plataforma.strip().lower())

    atual = current_platform()
    if atual == "unknown":
        return "plataforma atual desconhecida"
    if "*" in normalizadas or "any" in normalizadas:
        return None
    if atual not in normalizadas:
        return f"ferramenta incompatível com a plataforma {atual}"
    return None
