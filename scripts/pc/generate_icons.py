"""Gera ícones placeholder do mauxSI (SEM-PC-10 / P13.2).

Sem dependências externas: escreve PNG RGBA e um ICO com payload PNG.
Substitua os arquivos por arte final quando ela existir.
"""
from __future__ import annotations

import os
import struct
import sys
import zlib


def _png_chunk(tipo: bytes, dados: bytes) -> bytes:
    return (
        struct.pack(">I", len(dados))
        + tipo
        + dados
        + struct.pack(">I", zlib.crc32(tipo + dados) & 0xFFFFFFFF)
    )


def _pixels(size: int) -> list[list[tuple[int, int, int, int]]]:
    fundo = (15, 17, 21, 255)
    azul = (79, 140, 255, 255)
    branco = (232, 235, 240, 255)
    grade = [[fundo for _ in range(size)] for _ in range(size)]
    # Quadrado arredondado azul (aproximação simples por margem).
    margem = max(1, size // 16)
    raio = max(1, size // 16)
    for y in range(margem, size - margem):
        for x in range(margem, size - margem):
            perto_x = x < margem + raio or x >= size - margem - raio
            perto_y = y < margem + raio or y >= size - margem - raio
            if perto_x and perto_y:
                cx = margem + raio if x < size // 2 else size - margem - raio - 1
                cy = margem + raio if y < size // 2 else size - margem - raio - 1
                if (x - cx) ** 2 + (y - cy) ** 2 > raio ** 2:
                    continue
            grade[y][x] = azul
    # "m" em blocos, escalado para o tamanho.
    sx = size / 32.0
    blocos = [
        (9, 11, 11, 22),   # haste esquerda
        (11, 8, 15, 12),   # arco esquerdo
        (15, 8, 17, 22),   # haste central esquerda
        (17, 8, 21, 12),   # arco direito
        (21, 11, 23, 22),  # haste direita
    ]
    for x0, y0, x1, y1 in blocos:
        for y in range(int(y0 * sx), min(size, int(y1 * sx))):
            for x in range(int(x0 * sx), min(size, int(x1 * sx))):
                grade[y][x] = branco
    return grade


def escrever_png(caminho: str, size: int) -> bytes:
    grade = _pixels(size)
    raw = bytearray()
    for linha in grade:
        raw.append(0)  # filtro None
        for r, g, b, a in linha:
            raw.extend((r, g, b, a))
    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    png = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
        + _png_chunk(b"IEND", b"")
    )
    with open(caminho, "wb") as arquivo:
        arquivo.write(png)
    return png


def escrever_ico(caminho: str, png: bytes, size: int) -> None:
    width = 0 if size >= 256 else size
    height = 0 if size >= 256 else size
    cabecalho = struct.pack("<HHH", 0, 1, 1)
    entrada = struct.pack(
        "<BBBBHHII", width, height, 0, 0, 1, 32, len(png), 22
    )
    with open(caminho, "wb") as arquivo:
        arquivo.write(cabecalho + entrada + png)


def main() -> int:
    destino = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "apps", "desktop", "ui", "src-tauri", "icons")
    )
    os.makedirs(destino, exist_ok=True)
    pngs = {}
    for size, nome in (
        (32, "32x32.png"),
        (128, "128x128.png"),
        (256, "128x128@2x.png"),
    ):
        pngs[size] = escrever_png(os.path.join(destino, nome), size)
        print(f"gerado: {nome}")
    escrever_ico(os.path.join(destino, "icon.ico"), pngs[256], 256)
    print("gerado: icon.ico")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
