"""CLI de auditoria do desktop (P11.6 / SEM-PC-06).

Uso:
    python -m apps.desktop.audit --verify --audit <arquivo>
    python -m apps.desktop.audit --export --audit <arquivo> --out <arquivo>
    python -m apps.desktop.audit --export --audit <arquivo> --out - --format jsonl

O comando nunca imprime o conteudo de payloads sensiveis alem do que ja esta
armazenado; a exportacao preserva o registro como foi persistido (ja redigido).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from typing import Any, Iterable, Mapping, Optional, Sequence

from security import (
    AuditIntegrityError,
    AuditUnavailableError,
    PersistentAuditSink,
)

from .composition import default_audit_path


def _iter_records(path: str) -> Iterable[Mapping[str, Any]]:
    """Le registros do arquivo e de rotações *.N existentes (ordem cronologica)."""
    base = os.path.abspath(path)
    caminhos = [f"{base}.{i}" for i in range(20, 0, -1) if os.path.exists(f"{base}.{i}")]
    if os.path.exists(base):
        caminhos.append(base)
    for caminho in caminhos:
        with open(caminho, "r", encoding="utf-8", errors="strict") as arquivo:
            for linha in arquivo:
                if not linha.strip():
                    continue
                registro = json.loads(linha)
                if isinstance(registro, Mapping):
                    yield registro


def export_records(
    audit_path: str,
    out_path: str,
    *,
    fmt: str = "jsonl",
) -> int:
    """Exporta registros para JSONL ou CSV. Retorna o numero de registros."""
    formato = (fmt or "jsonl").lower().strip()
    if formato not in ("jsonl", "csv"):
        raise ValueError("formato de exportacao invalido (use jsonl ou csv)")

    registros = list(_iter_records(audit_path))
    if out_path == "-":
        destino = sys.stdout
        fechar = False
    else:
        destino = open(out_path, "w", encoding="utf-8", newline="")
        fechar = True
    try:
        if formato == "jsonl":
            for registro in registros:
                destino.write(json.dumps(registro, ensure_ascii=False, sort_keys=True))
                destino.write("\n")
        else:
            campos = ["seq", "ts", "event_id", "type", "prev_hash", "hash", "payload"]
            escritor = csv.DictWriter(destino, fieldnames=campos, lineterminator="\n")
            escritor.writeheader()
            for registro in registros:
                linha = {campo: registro.get(campo, "") for campo in campos}
                linha["payload"] = json.dumps(
                    registro.get("payload", {}), ensure_ascii=False, sort_keys=True
                )
                escritor.writerow(linha)
    finally:
        if fechar:
            destino.close()
    return len(registros)


def verify_audit(audit_path: str) -> dict:
    try:
        sink = PersistentAuditSink(audit_path)
    except (AuditIntegrityError, AuditUnavailableError) as exc:
        return {
            "ok": False,
            "records": 0,
            "anchored": True,
            "error": str(exc),
            "path": os.path.abspath(audit_path),
        }
    try:
        resultado = sink.verify()
    finally:
        sink.close()
    return {
        "ok": resultado.ok,
        "records": resultado.records,
        "anchored": resultado.anchored,
        "error": resultado.error,
        "path": os.path.abspath(audit_path),
    }


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m apps.desktop.audit",
        description="Verifica ou exporta a auditoria local do mauxSI desktop.",
    )
    parser.add_argument(
        "--audit",
        default=default_audit_path(),
        help="Arquivo JSONL de auditoria (padrao: %%LOCALAPPDATA%%/mauxSI/audit/audit.jsonl).",
    )
    parser.add_argument(
        "--verify",
        action="store_true",
        help="Verifica a cadeia de hash dos registros disponiveis.",
    )
    parser.add_argument(
        "--export",
        action="store_true",
        help="Exporta os registros.",
    )
    parser.add_argument(
        "--out",
        help="Destino da exportacao (arquivo ou '-' para stdout).",
    )
    parser.add_argument(
        "--format",
        choices=["jsonl", "csv"],
        default="jsonl",
        help="Formato da exportacao.",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Imprime o resultado da verificacao em JSON.",
    )
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    audit_path = os.path.abspath(args.audit)

    if not args.verify and not args.export:
        args.verify = True

    if args.verify:
        resultado = verify_audit(audit_path)
        if args.json:
            print(json.dumps(resultado, ensure_ascii=False, indent=2))
        else:
            estado = "OK" if resultado["ok"] else "FALHA"
            print(f"auditoria: {estado}")
            print(f"caminho: {resultado['path']}")
            print(f"registros: {resultado['records']}")
            print(f"ancorada: {resultado['anchored']}")
            if resultado["error"]:
                print(f"erro: {resultado['error']}")
        if not resultado["ok"]:
            return 1

    if args.export:
        if not args.out:
            print("--out e obrigatorio para --export", file=sys.stderr)
            return 2
        try:
            total = export_records(audit_path, args.out, fmt=args.format)
        except Exception as exc:
            print(f"exportacao falhou: {type(exc).__name__}: {exc}", file=sys.stderr)
            return 3
        if args.out != "-":
            print(f"exportados: {total} -> {os.path.abspath(args.out)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
