"""Smoke test headless do composition root (sem interface grafica).

Uso:
    python -m apps.desktop --workspace C:\\proj\\workspace --json
    python -m apps.desktop --workspace C:\\proj\\workspace --capability os.windows

Este comando nao e o mauxSI.exe; ele exercita o mesmo caminho de composicao
usado pelo aplicativo: ToolRegistry -> AgentCore -> PolicyEngine -> Runtime.
"""
from __future__ import annotations

import argparse
import json
import sys
from typing import Optional, Sequence

from .composition import (
    DesktopConfig,
    build_desktop_application,
    default_audit_path,
)


def _parse_autonomy(valor: str):
    from contracts import Autonomy

    try:
        return Autonomy[valor.strip().upper()]
    except KeyError:
        return None


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m apps.desktop",
        description=(
            "Exercita o composition root do desktop: registry, AgentCore, "
            "PolicyEngine, runtime e auditoria. Nao abre interface grafica."
        ),
    )
    parser.add_argument(
        "--workspace",
        help="Workspace dedicado. Se ausente, usa MAUXSI_WORKSPACE.",
    )
    parser.add_argument(
        "--audit",
        help=(
            "Arquivo de auditoria. Se ausente, usa MAUXSI_AUDIT_PATH ou o "
            "padrao do sistema (fora do workspace)."
        ),
    )
    parser.add_argument(
        "--autonomy",
        default="OBSERVADOR",
        help="OBSERVADOR, ASSISTIDO, OPERACIONAL, AVANCADO, TOTAL ou PERSONALIZADO.",
    )
    parser.add_argument(
        "--capability",
        default="",
        help="Filtra uma capacidade pelo id (ex.: os.windows).",
    )
    parser.add_argument(
        "--list-tools",
        action="store_true",
        help="Lista apenas os metadados das ferramentas registradas.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Saida JSON.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)

    nivel = _parse_autonomy(args.autonomy)
    if nivel is None:
        print(f"autonomia invalida: {args.autonomy}", file=sys.stderr)
        return 2

    try:
        if args.workspace:
            config = DesktopConfig(
                workspace=args.workspace,
                audit_path=args.audit or default_audit_path(),
                autonomy=nivel,
            )
        else:
            config = DesktopConfig.from_environment(
                audit_path=args.audit, autonomy=nivel
            )
    except Exception as exc:
        print(f"configuracao invalida: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2

    try:
        app = build_desktop_application(config)
    except Exception as exc:
        print(f"composicao negada: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 3

    try:
        if args.list_tools:
            ferramentas = [
                {
                    "name": spec.name,
                    "category": spec.category,
                    "risk": spec.risk.name,
                    "platforms": list(spec.platforms),
                }
                for spec in app.list_tools()
            ]
            if args.json:
                print(json.dumps(ferramentas, ensure_ascii=False, indent=2))
            else:
                for item in ferramentas:
                    print(f"{item['name']}: {item['risk']} ({item['category']})")
            return 0

        resultado = app.describe_capabilities(args.capability)
        auditoria = app.verify_audit()
        if args.json:
            payload = {
                "ok": resultado.ok,
                "output": resultado.output,
                "error": resultado.error,
                "audit": {
                    "ok": auditoria.ok,
                    "records": auditoria.records,
                    "anchored": auditoria.anchored,
                    "error": auditoria.error,
                },
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        else:
            if resultado.ok:
                print(resultado.output)
            else:
                print(f"negado: {resultado.error}", file=sys.stderr)
        return 0 if resultado.ok else 1
    finally:
        app.close()


if __name__ == "__main__":
    raise SystemExit(main())
