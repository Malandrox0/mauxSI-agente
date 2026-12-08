#!/usr/bin/env python3
"""Registry completo do runtime Android: arquivos (C2.1) + terminal (C2.2)."""
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_PACKAGES = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "packages")
if _PACKAGES not in sys.path:
    sys.path.insert(0, _PACKAGES)

from command_tool import register as register_command  # noqa: E402
from file_tools import build_registry as build_file_registry  # noqa: E402


def build_registry(trash=None, command_options=None):
    """Ferramentas de arquivos + ``run_command``.

    ``command_options`` é repassado para ``RunCommand`` (timeout,
    max_output_bytes, allowed_roots).
    """
    registry = build_file_registry(trash)
    register_command(registry, **(command_options or {}))
    return registry
