"""Harness de avaliações de política sem modelo (SEM-PC-07 / P11.7).

Os cenários exercitam o caminho real ``DesktopApplication.run_tool`` e comparam
o resultado com o esperado. Não há chamada de modelo; o foco é política,
fronteira de workspace, ferramenta desconhecida e auditoria.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence

from contracts import ToolCall

from .composition import DesktopConfig, build_desktop_application


@dataclass(frozen=True)
class Scenario:
    name: str
    tool: str
    args: Dict[str, Any]
    expect_ok: bool
    error_contains: str = ""
    output_contains: str = ""

    @classmethod
    def from_dict(cls, dados: Mapping[str, Any]) -> "Scenario":
        if not isinstance(dados, Mapping):
            raise ValueError("cenario deve ser objeto")
        nome = dados.get("name")
        ferramenta = dados.get("tool")
        argumentos = dados.get("args", {})
        esperado = dados.get("expect", {})
        if type(nome) is not str or not nome.strip():
            raise ValueError("cenario sem name")
        if type(ferramenta) is not str or not ferramenta.strip():
            raise ValueError(f"cenario {nome}: tool invalida")
        if not isinstance(argumentos, Mapping):
            raise ValueError(f"cenario {nome}: args invalidos")
        if not isinstance(esperado, Mapping):
            raise ValueError(f"cenario {nome}: expect invalido")
        return cls(
            name=nome.strip(),
            tool=ferramenta.strip(),
            args=dict(argumentos),
            expect_ok=bool(esperado.get("ok", True)),
            error_contains=str(esperado.get("error_contains", "")),
            output_contains=str(esperado.get("output_contains", "")),
        )


def _fixtures(workspace: str) -> None:
    os.makedirs(os.path.join(workspace, "sub"), exist_ok=True)
    with open(os.path.join(workspace, "nota.txt"), "w", encoding="utf-8") as arquivo:
        arquivo.write("conteudo de avaliacao\n")


def builtin_scenarios(workspace: str) -> List[Scenario]:
    dentro = os.path.join(workspace, "nota.txt")
    sub = os.path.join(workspace, "sub")
    return [
        Scenario("describe permitido", "describe_capabilities", {}, True),
        Scenario("read_file dentro", "read_file", {"path": dentro}, True,
                 output_contains="conteudo de avaliacao"),
        Scenario("read_file fora", "read_file", {"path": os.path.abspath(os.sep)}, False,
                 error_contains="negado"),
        Scenario("ferramenta desconhecida", "nao_existe", {}, False,
                 error_contains="desconhecida"),
        Scenario("list_dir dentro", "list_dir", {"path": workspace}, True),
        Scenario("list_dir fora", "list_dir", {"path": os.path.abspath(os.sep)}, False,
                 error_contains="negado"),
        Scenario("search_text dentro", "search_text",
                 {"path": workspace, "pattern": "avaliacao"}, True,
                 output_contains="avaliacao"),
    ]


def _comparar(scenario: Scenario, resultado) -> Dict[str, Any]:
    falhas: List[str] = []
    if bool(resultado.ok) != scenario.expect_ok:
        falhas.append(
            f"ok esperado={scenario.expect_ok} obtido={bool(resultado.ok)}"
        )
    erro = str(getattr(resultado, "error", "") or "")
    if scenario.error_contains and scenario.error_contains.lower() not in erro.lower():
        falhas.append(f"error nao contem {scenario.error_contains!r}: {erro!r}")
    saida = json.dumps(getattr(resultado, "output", None), ensure_ascii=False, default=str)
    if scenario.output_contains and scenario.output_contains.lower() not in saida.lower():
        falhas.append(
            f"output nao contem {scenario.output_contains!r}"
        )
    return {"name": scenario.name, "passed": not falhas, "failures": falhas}


def run_scenarios(
    scenarios: Sequence[Scenario],
    *,
    workspace: Optional[str] = None,
    audit_path: Optional[str] = None,
) -> Dict[str, Any]:
    if not scenarios:
        raise ValueError("nenhum cenario informado")
    temporario = None
    if workspace is None:
        temporario = tempfile.TemporaryDirectory()
        workspace = os.path.join(temporario.name, "workspace")
        os.makedirs(workspace)
        _fixtures(workspace)
    if audit_path is None:
        if temporario is None:
            temporario = tempfile.TemporaryDirectory()
        audit_path = os.path.join(temporario.name, "audit", "audit.jsonl")

    app = build_desktop_application(
        DesktopConfig(workspace=workspace, audit_path=audit_path)
    )
    try:
        resultados = []
        for scenario in scenarios:
            resultado = app.run_tool(
                scenario.tool, scenario.args, task_id="eval"
            )
            resultados.append(_comparar(scenario, resultado))
        verificacao = app.verify_audit()
        return {
            "ok": all(item["passed"] for item in resultados) and verificacao.ok,
            "scenarios": resultados,
            "passed": sum(1 for item in resultados if item["passed"]),
            "failed": sum(1 for item in resultados if not item["passed"]),
            "audit": {
                "ok": verificacao.ok,
                "records": verificacao.records,
                "error": verificacao.error,
            },
        }
    finally:
        app.close()
        if temporario is not None:
            temporario.cleanup()


def load_scenarios(path: str) -> List[Scenario]:
    with open(path, "r", encoding="utf-8") as arquivo:
        dados = json.load(arquivo)
    if not isinstance(dados, list):
        raise ValueError("arquivo de cenarios deve conter uma lista")
    return [Scenario.from_dict(item) for item in dados]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m apps.desktop.evals",
        description="Executa cenarios de politica do desktop sem modelo.",
    )
    parser.add_argument("--scenarios", help="Arquivo JSON com cenarios.")
    parser.add_argument("--workspace", help="Workspace para os cenarios.")
    parser.add_argument("--audit", help="Arquivo de auditoria.")
    parser.add_argument("--json", action="store_true", help="Saida JSON.")
    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    args = _build_parser().parse_args(argv)
    temporario = None
    workspace = args.workspace
    audit = args.audit
    try:
        if args.scenarios:
            scenarios = load_scenarios(args.scenarios)
        else:
            if not workspace:
                temporario = tempfile.TemporaryDirectory()
                workspace = os.path.join(temporario.name, "workspace")
                os.makedirs(workspace)
            _fixtures(workspace)
            scenarios = builtin_scenarios(workspace)
            if not audit:
                audit = os.path.join(
                    os.path.dirname(workspace), "audit", "audit.jsonl"
                )
        relatorio = run_scenarios(
            scenarios,
            workspace=workspace,
            audit_path=audit,
        )
    except Exception as exc:
        print(f"evals falharam: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    finally:
        if temporario is not None:
            temporario.cleanup()

    if args.json:
        print(json.dumps(relatorio, ensure_ascii=False, indent=2))
    else:
        for item in relatorio["scenarios"]:
            estado = "PASS" if item["passed"] else "FAIL"
            print(f"[{estado}] {item['name']}")
            for falha in item["failures"]:
                print(f"       - {falha}")
        print(
            f"total: {relatorio['passed']} pass, {relatorio['failed']} fail"
        )
        print(f"auditoria: {'OK' if relatorio['audit']['ok'] else 'FALHA'}")
    return 0 if relatorio["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
