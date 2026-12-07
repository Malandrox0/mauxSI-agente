"""CLI opcional, estritamente passiva, para imprimir o relatorio de descoberta."""
from __future__ import annotations

import argparse
from typing import Optional, Sequence

from .discovery import WindowsRuntimeDiscovery


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m runtimes.desktop.cli",
        description=(
            "Descoberta passiva de capacidades do ambiente Windows. A CLI nao "
            "executa subprocessos, sondagens de versao ou probes ativos e nao "
            "aplica o Policy Engine."
        ),
    )
    parser.add_argument(
        "--workspace",
        help="Workspace a descrever. Se ausente, usa MAUXSI_WORKSPACE.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Formato da saida (padrao: text).",
    )
    parser.add_argument(
        "--no-version-probes",
        action="store_true",
        help=(
            "Compatibilidade: a CLI e sempre passiva e nao executa sondagens "
            "de versao."
        ),
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    relatorio = WindowsRuntimeDiscovery(workspace=args.workspace).discover_passive()
    if args.format == "json":
        print(relatorio.to_json())
    else:
        print(relatorio.to_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
