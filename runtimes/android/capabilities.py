#!/usr/bin/env python3
"""Detector de capacidades do runtime Android (Termux) — PROTÓTIPO da Fase C1.2.

Roda no Termux (Python, só stdlib), sem Context do Android. O formato segue a
proposta docs/contract-changes/0001-runtime-capabilities.md, mas é local e
descartável até a equipe PC aprovar o contrato (SCHEMA 0.2).

Uso:
    python3 capabilities.py            # tabela legível
    python3 capabilities.py --json     # relatório JSON (para o app / router)

Regra de ouro: nada é presumido. Se não deu para verificar, o estado é
"unavailable" ou "requires_permission", sempre com motivo.
"""
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time

SCHEMA = "0.2-prototipo"

AVAILABLE = "available"
UNAVAILABLE = "unavailable"
REQUIRES_PERMISSION = "requires_permission"

TERMUX = os.environ.get("PREFIX", "").startswith("/data/data/com.termux")


def _cap(name, state, reason="", **details):
    return {"name": name, "state": state, "reason": reason, "details": details}


def _cmd(name):
    return shutil.which(name)


def _probe_fs():
    """Consegue criar, escrever, ler e apagar um arquivo temporário."""
    try:
        fd, path = tempfile.mkstemp(prefix="mauxsi-probe-", suffix=".txt")
        os.write(fd, b"ok")
        os.close(fd)
        with open(path, "r", encoding="utf-8") as f:
            ok = f.read() == "ok"
        os.remove(path)
        return ok
    except OSError:
        return False


def _probe_tcp(host="1.1.1.1", port=443, timeout=3.0):
    """Há saída TCP para a internet neste momento?"""
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _probe_root():
    """None = não existe su; True/False = existe e autorizou/negou."""
    su = shutil.which("su") or ("/system/bin/su" if os.path.exists("/system/bin/su") else None)
    if not su:
        return None
    try:
        r = subprocess.run([su, "-c", "id"], capture_output=True, timeout=5)
        return r.returncode == 0 and b"uid=0" in r.stdout
    except (OSError, subprocess.SubprocessError):
        return False


def _probe_shared_storage():
    path = "/storage/emulated/0"
    return os.path.isdir(path) and os.access(path, os.R_OK)


def _device():
    info = {
        "machine": platform.machine(),
        "python": platform.python_version(),
    }
    if TERMUX:
        info["environment"] = "termux"
    if _cmd("getprop"):
        for prop, key in (
            ("ro.product.model", "model"),
            ("ro.product.manufacturer", "manufacturer"),
            ("ro.build.version.release", "os"),
            ("ro.build.version.sdk", "sdk"),
            ("ro.product.cpu.abi", "abi"),
        ):
            try:
                value = subprocess.run(
                    ["getprop", prop], capture_output=True, text=True, timeout=3
                ).stdout.strip()
                if value:
                    info[key] = value
            except (OSError, subprocess.SubprocessError):
                pass
    return info


def detect():
    fs_ok = _probe_fs()
    net_ok = _probe_tcp()
    root = _probe_root()
    shared = _probe_shared_storage()

    caps = {}

    def add(name, state, reason="", **details):
        caps[name] = _cap(name, state, reason, **details)

    # --- Arquivos -------------------------------------------------------
    if fs_ok:
        add("fs.read", AVAILABLE)
        add("fs.write", AVAILABLE)
        add("fs.delete", AVAILABLE)
        add("fs.search", AVAILABLE)
    else:
        add("fs.read", UNAVAILABLE, "requisito: acesso de escrita no diretório temporário")
        add("fs.write", UNAVAILABLE, "requisito: acesso de escrita no diretório temporário")
        add("fs.delete", UNAVAILABLE, "requisito: acesso de escrita no diretório temporário")
        add("fs.search", UNAVAILABLE, "requisito: leitura de arquivos")

    # --- Execução e rede ------------------------------------------------
    shell = _cmd("sh")
    add(
        "shell.exec",
        AVAILABLE if shell else UNAVAILABLE,
        "" if shell else "requisito: interpretador sh no PATH",
        shell=shell or "",
    )
    add(
        "net.http",
        AVAILABLE if net_ok else UNAVAILABLE,
        "" if net_ok else "requisito: conexão de saída para a internet",
    )

    # --- Android / Termux -----------------------------------------------
    if TERMUX:
        add("termux.api", AVAILABLE, "", prefix=os.environ.get("PREFIX", ""))
        api = _cmd("termux-battery-status") is not None
        if not api:
            caps["termux.api"] = _cap(
                "termux.api", REQUIRES_PERMISSION,
                "requisito: app Termux:API instalado e comando termux-* disponível",
            )
    else:
        add("termux.api", UNAVAILABLE, "requisito: rodar no Termux")

    add(
        "storage.shared",
        AVAILABLE if shared else REQUIRES_PERMISSION,
        "" if shared else "requisito: termux-setup-storage autorizado pelo usuário",
    )

    add(
        "accessibility",
        UNAVAILABLE,
        "requisito: serviço de acessibilidade habilitado no app (Fase C8)",
    )

    shot = _cmd("termux-screenshot")
    add(
        "screen.capture",
        AVAILABLE if shot else REQUIRES_PERMISSION,
        "" if shot else "requisito: Termux:API com termux-screenshot",
    )

    rish = _cmd("rish")
    add(
        "shizuku",
        AVAILABLE if rish else UNAVAILABLE,
        "" if rish else "requisito: app Shizuku instalado e rish configurado",
    )

    if root is None:
        add("root", UNAVAILABLE, "requisito: acesso root (nenhum su encontrado)")
    elif root:
        add("root", REQUIRES_PERMISSION, "requisito: autorizar o Termux no gerenciador de root")
    else:
        add("root", REQUIRES_PERMISSION, "requisito: autorizar o pedido de root no aparelho")

    stt = _cmd("termux-speech-to-text")
    tts = _cmd("termux-tts-speak")
    add(
        "voice.stt", AVAILABLE if stt else REQUIRES_PERMISSION,
        "" if stt else "requisito: Termux:API com termux-speech-to-text",
    )
    add(
        "voice.tts", AVAILABLE if tts else REQUIRES_PERMISSION,
        "" if tts else "requisito: Termux:API com termux-tts-speak",
    )

    # --- Modelos --------------------------------------------------------
    local = _cmd("llama-cli") or _cmd("llama-server") or _cmd("llama.cpp")
    add(
        "model.local",
        AVAILABLE if local else UNAVAILABLE,
        "" if local else "requisito: llama.cpp compilado no Termux (Fase C3)",
        binary=local or "",
    )
    add(
        "model.cloud",
        AVAILABLE if net_ok else UNAVAILABLE,
        "" if net_ok else "requisito: internet; além disso, uma chave de API configurada",
    )

    return {
        "platform": "android" if TERMUX else platform.system().lower(),
        "runtime_version": "0.0.1",
        "schema": SCHEMA,
        "generated_at": time.time(),
        "device": _device(),
        "capabilities": caps,
    }


def _table(report):
    lines = [
        "runtime: %s  schema: %s" % (report["platform"], report["schema"]),
        "device: %s" % json.dumps(report["device"], ensure_ascii=False),
        "",
        "%-18s %-20s %s" % ("CAPACIDADE", "ESTADO", "MOTIVO"),
        "-" * 78,
    ]
    for name in sorted(report["capabilities"]):
        c = report["capabilities"][name]
        lines.append("%-18s %-20s %s" % (name, c["state"], c["reason"]))
    return "\n".join(lines)


def main(argv):
    report = detect()
    if "--json" in argv:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(_table(report))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
