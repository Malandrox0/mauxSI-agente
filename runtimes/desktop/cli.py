"""CLI opcional para executar a descoberta e imprimir o relatorio."""
from __future__ import annotations

import argparse
from typing import Optional, Sequence

from .discovery import discover_capabilities


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m runtimes.desktop.cli",
        description="Descobre capacidades do ambiente Windows.",
    )
    parser.add_argument(
        "--workspace",
        help="Workspace autorizado. Se ausente, usa MAUXSI_WORKSPACE.",
    )
    parser.add_argument(
        "--format",
        choices=("text", "json"),
        default="text",
        help="Formato da saida (padrao: text).",
    )
    parser.add_argument(
        "--probe-versions",
        action="store_true",
        help=(
            "Habilita explicitamente a consulta de versao de PowerShell/Git. "
            "A descoberta padrao e passiva e nao escreve no workspace."
        ),
    )
    parser.add_argument(
        "--no-version-probes",
        action="store_true",
        help="Compatibilidade: garante que nenhuma sondagem de versao seja feita.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    relatorio = discover_capabilities(
        workspace=args.workspace,
        probe_versions=args.probe_versions and not args.no_version_probes,
    )
    if args.format == "json":
        print(relatorio.to_json())
    else:
        print(relatorio.to_text())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
