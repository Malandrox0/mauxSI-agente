#!/usr/bin/env python3
"""Perfil do aparelho e catálogo de modelos GGUF (Fase C3.3).

A recomendação nasce dos dados reais do aparelho: RAM total/livre,
armazenamento livre, ABI, núcleos e versão do Android. O app não bloqueia a
importação por RAM; ele mostra o veredito e deixa o usuário decidir.
"""
import os
import platform
import shutil
import subprocess

MIB = 1024 * 1024
GIB = 1024 * MIB
KIB = 1024
STORAGE_MARGIN = 256 * MIB

# Tamanhos reais dos arquivos Q4_K_M (Hugging Face, conferidos em 08/12/2026).
CATALOG = (
    {
        "id": "smollm2-135m",
        "name": "SmolLM2 135M Instruct",
        "params_b": 0.135,
        "quant": "Q4_K_M",
        "size_bytes": 105_454_432,
        "min_ram_bytes": 512 * MIB,
        "context_length": 8192,
        "file": "SmolLM2-135M-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/SmolLM2-135M-Instruct-GGUF",
        "license": "Apache-2.0",
        "note": "Menor opção; útil para aparelhos muito limitados e testes.",
    },
    {
        "id": "qwen2.5-0.5b",
        "name": "Qwen2.5 0.5B Instruct",
        "params_b": 0.5,
        "quant": "Q4_K_M",
        "size_bytes": 397_808_192,
        "min_ram_bytes": 1 * GIB,
        "context_length": 32768,
        "file": "Qwen2.5-0.5B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Qwen2.5-0.5B-Instruct-GGUF",
        "license": "Apache-2.0",
        "note": "Bom equilíbrio para 2 GB; responde em português simples.",
    },
    {
        "id": "smollm2-360m",
        "name": "SmolLM2 360M Instruct",
        "params_b": 0.36,
        "quant": "Q4_K_M",
        "size_bytes": 270_590_880,
        "min_ram_bytes": 768 * MIB,
        "context_length": 8192,
        "file": "SmolLM2-360M-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/SmolLM2-360M-Instruct-GGUF",
        "license": "Apache-2.0",
        "note": "Intermediário entre o 135M e o Qwen 0.5B.",
    },
    {
        "id": "llama-3.2-1b",
        "name": "Llama 3.2 1B Instruct",
        "params_b": 1.0,
        "quant": "Q4_K_M",
        "size_bytes": 807_694_464,
        "min_ram_bytes": 1536 * MIB,
        "context_length": 131072,
        "file": "Llama-3.2-1B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Llama-3.2-1B-Instruct-GGUF",
        "license": "Llama 3.2 Community",
        "note": "Contexto grande; exige licença da Meta.",
    },
    {
        "id": "qwen2.5-1.5b",
        "name": "Qwen2.5 1.5B Instruct",
        "params_b": 1.5,
        "quant": "Q4_K_M",
        "size_bytes": 986_048_768,
        "min_ram_bytes": 2 * GIB,
        "context_length": 32768,
        "file": "Qwen2.5-1.5B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Qwen2.5-1.5B-Instruct-GGUF",
        "license": "Apache-2.0",
        "note": "Melhor qualidade para 3–4 GB de RAM.",
    },
    {
        "id": "llama-3.2-3b",
        "name": "Llama 3.2 3B Instruct",
        "params_b": 3.0,
        "quant": "Q4_K_M",
        "size_bytes": 2_019_377_696,
        "min_ram_bytes": 3584 * MIB,
        "context_length": 131072,
        "file": "Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Llama-3.2-3B-Instruct-GGUF",
        "license": "Llama 3.2 Community",
        "note": "Para 4–6 GB; mais lento e mais quente.",
    },
    {
        "id": "qwen2.5-7b",
        "name": "Qwen2.5 7B Instruct",
        "params_b": 7.0,
        "quant": "Q4_K_M",
        "size_bytes": 4_683_074_240,
        "min_ram_bytes": 8 * GIB,
        "context_length": 32768,
        "file": "Qwen2.5-7B-Instruct-Q4_K_M.gguf",
        "repo": "bartowski/Qwen2.5-7B-Instruct-GGUF",
        "license": "Apache-2.0",
        "note": "Experimental; só em aparelhos com 8 GB ou mais.",
    },
)


def _read_meminfo(path="/proc/meminfo"):
    total = available = None
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    total = int(line.split()[1]) * KIB
                elif line.startswith("MemAvailable:"):
                    available = int(line.split()[1]) * KIB
                elif line.startswith("MemFree:") and available is None:
                    available = int(line.split()[1]) * KIB
    except (OSError, ValueError, IndexError):
        pass
    return total, available


def _android_sdk():
    try:
        result = subprocess.run(
            ["getprop", "ro.build.version.sdk"],
            capture_output=True, text=True, timeout=3,
        )
        value = result.stdout.strip()
        return int(value) if value.isdigit() else None
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def device_profile(total_ram=None, available_ram=None, storage_free=None,
                   abi=None, sdk=None, cores=None, storage_path=None,
                   meminfo_path="/proc/meminfo"):
    """Perfil do aparelho; parâmetros explícitos servem para teste/simulação."""
    if total_ram is None or available_ram is None:
        total, available = _read_meminfo(meminfo_path)
        if total_ram is None:
            total_ram = total or 0
        if available_ram is None:
            available_ram = available or 0
    if storage_free is None:
        path = storage_path or os.environ.get("HOME") or os.getcwd()
        try:
            storage_free = shutil.disk_usage(path).free
        except OSError:
            storage_free = 0
    if abi is None:
        abi = platform.machine() or "?"
    if sdk is None:
        sdk = _android_sdk()
    if cores is None:
        cores = os.cpu_count() or 0
    prefix = os.environ.get("PREFIX", "")
    return {
        "ram_total": int(total_ram),
        "ram_available": int(available_ram),
        "storage_free": int(storage_free),
        "abi": str(abi),
        "sdk": sdk,
        "cores": int(cores),
        "android": prefix.startswith("/data/data/com.termux"),
    }


def format_size(value):
    if not isinstance(value, (int, float)) or value <= 0:
        return "?"
    size = float(value)
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or unit == "TB":
            text = "%.2f %s" % (size, unit)
            return text.replace(".00 ", " ")
        size /= 1024.0
    return "?"


def _url(model):
    return "https://huggingface.co/%s/resolve/main/%s" % (model["repo"], model["file"])


def _page(model):
    return "https://huggingface.co/%s" % model["repo"]


def recommend(profile, catalog=CATALOG):
    """Classifica cada modelo e escolhe o maior que cabe em RAM e espaço."""
    total = profile.get("ram_total", 0)
    available = profile.get("ram_available", 0)
    storage = profile.get("storage_free", 0)
    items = []
    for model in catalog:
        need_ram = model["min_ram_bytes"]
        need_storage = model["size_bytes"] + STORAGE_MARGIN
        ram_ok = total >= need_ram
        ram_now = available >= need_ram
        storage_ok = storage >= need_storage
        if not ram_ok:
            verdict = "no_ram"
        elif not storage_ok:
            verdict = "no_storage"
        elif not ram_now:
            verdict = "tight"
        else:
            verdict = "fits"
        item = dict(model)
        item.update({
            "url": _url(model),
            "page_url": _page(model),
            "need_storage": need_storage,
            "ram_ok": ram_ok,
            "ram_now": ram_now,
            "storage_ok": storage_ok,
            "verdict": verdict,
        })
        items.append(item)

    items.sort(key=lambda x: (
        1 if x["verdict"] in ("no_ram", "no_storage") else 0,
        x["min_ram_bytes"],
    ))
    best = None
    for item in items:
        if item["ram_ok"] and item["storage_ok"]:
            best = item  # ordenado por RAM: o último que cabe é o maior
    if best is not None:
        message = "Recomendado: %s (%s, pede ~%s de RAM e %s livres)." % (
            best["name"], best["quant"], format_size(best["min_ram_bytes"]),
            format_size(best["need_storage"]))
        if best["verdict"] == "tight":
            message += (
                " A RAM livre agora (%s) e menor que o minimo; feche outros "
                "apps antes de carregar." % format_size(available))
    else:
        smallest = min(catalog, key=lambda m: m["min_ram_bytes"])
        need = smallest["size_bytes"] + STORAGE_MARGIN
        ram_block = total < smallest["min_ram_bytes"]
        storage_unknown = storage <= 0
        storage_block = storage_unknown or storage < need
        if storage_unknown:
            storage_text = "nao consegui ler o espaco livre"
        else:
            storage_text = "ha %s livres" % format_size(storage)
        head = "Nenhum modelo cabe neste aparelho. "
        if ram_block and storage_block:
            detail = (
                "O menor (%s) pede ~%s de RAM e %s livres; o aparelho tem "
                "%s de RAM e %s." % (
                    smallest["name"], format_size(smallest["min_ram_bytes"]),
                    format_size(need), format_size(total), storage_text))
        elif ram_block:
            detail = (
                "O menor (%s) pede ~%s de RAM e o aparelho tem %s. A RAM e o "
                "bloqueio; o armazenamento (%s) e suficiente." % (
                    smallest["name"], format_size(smallest["min_ram_bytes"]),
                    format_size(total), storage_text))
        else:
            fits_ram = [m for m in catalog
                        if total >= m["min_ram_bytes"]]
            largest = max(fits_ram, key=lambda m: m["min_ram_bytes"]) \
                if fits_ram else None
            ram_part = ""
            if largest is not None:
                ram_part = ("a RAM (%s) comporta ate o %s, mas "
                            % (format_size(total), largest["name"]))
            detail = (
                "O menor (%s, %s) precisa de %s livres e %s. O bloqueio e o "
                "espaco, nao a RAM: %sfalta espaco para o arquivo." % (
                    smallest["name"], format_size(smallest["size_bytes"]),
                    format_size(need), storage_text, ram_part))
        unknown = ""
        if storage_unknown:
            unknown = (" Sem leitura do armazenamento, trate como sem espaco "
                       "ate liberar o volume.")
        message = (head + detail + unknown +
                   " Voce ainda pode importar um GGUF para ver os detalhes, "
                   "mas ele nao vai rodar aqui.")
    return {
        "device": profile,
        "models": items,
        "best": best,
        "message": message,
    }
