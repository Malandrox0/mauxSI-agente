#!/usr/bin/env python3
"""Testes do leitor de metadados GGUF (Fase C3.2).

Rode no PC:
    python tests/cell/test_gguf.py
"""
import os
import struct
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

import gguf  # noqa: E402


# --- construtor de GGUF sintético -----------------------------------------
T_UINT32 = 4
T_BOOL = 7
T_STRING = 8
T_ARRAY = 9


def _string(text):
    raw = text.encode("utf-8")
    return struct.pack("<Q", len(raw)) + raw


def _u32(value):
    return struct.pack("<I", value)


def _bool(value):
    return struct.pack("<B", 1 if value else 0)


def _entry(key, type_id, payload):
    return _string(key) + _u32(type_id) + payload


def build_gguf(entries, version=3, tensor_count=1, trailer=b""):
    out = bytearray()
    out += b"GGUF"
    out += struct.pack("<I", version)
    out += struct.pack("<Q", tensor_count)
    out += struct.pack("<Q", len(entries))
    for key, type_id, payload in entries:
        out += _entry(key, type_id, payload)
    out += trailer
    return bytes(out)


def base_entries():
    return [
        ("general.architecture", T_STRING, _string("llama")),
        ("general.name", T_STRING, _string("Modelo de Teste")),
        ("general.file_type", T_UINT32, _u32(15)),
        ("llama.context_length", T_UINT32, _u32(4096)),
        ("llama.parameter_count", T_UINT32, _u32(123456789)),
        ("general.quantization_version", T_UINT32, _u32(2)),
    ]


class GgufHeaderTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.box = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, data, name="model.gguf"):
        path = os.path.join(self.box, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    # --- leitura feliz ---------------------------------------------------
    def test_le_metadados_e_resume(self):
        path = self.write(build_gguf(base_entries()))
        info = gguf.analyze(path)
        self.assertEqual(info["version"], 3)
        self.assertEqual(info["architecture"], "llama")
        self.assertEqual(info["name"], "Modelo de Teste")
        self.assertEqual(info["quant"], "Q4_K_M")
        self.assertEqual(info["context_length"], 4096)
        self.assertEqual(info["parameter_count"], 123456789)
        self.assertEqual(info["tensor_count"], 1)
        self.assertFalse(info["truncated"])
        self.assertGreater(info["metadata_bytes"], 0)
        self.assertEqual(info["file_size"], os.path.getsize(path))

    def test_versao_2_aceita(self):
        path = self.write(build_gguf(base_entries(), version=2))
        self.assertEqual(gguf.analyze(path)["version"], 2)

    def test_bool_e_float(self):
        entries = base_entries() + [("geral.flag", T_BOOL, _bool(True))]
        result = gguf.read_metadata(self.write(build_gguf(entries)))
        self.assertIs(result["metadata"]["geral.flag"], True)

    # --- parada no tokenizer --------------------------------------------
    def test_para_no_tokenizer_sem_varrer_vocabulario(self):
        entries = base_entries() + [
            ("tokenizer.ggml.model", T_STRING, _string("gpt2")),
            ("general.depois", T_STRING, _string("não deveria ler")),
        ]
        result = gguf.read_metadata(self.write(build_gguf(entries)))
        self.assertTrue(result["truncated"])
        self.assertIn("general.architecture", result["metadata"])
        self.assertNotIn("tokenizer.ggml.model", result["metadata"])
        self.assertNotIn("general.depois", result["metadata"])

    def test_array_e_pulado_e_leitura_continua(self):
        array = (
            _u32(T_UINT32)          # tipo do item
            + struct.pack("<Q", 3)  # quantidade
            + _u32(10) + _u32(20) + _u32(30)
        )
        entries = base_entries() + [
            ("teste.lista", T_ARRAY, array),
            ("general.depois", T_STRING, _string("ok")),
        ]
        result = gguf.read_metadata(self.write(build_gguf(entries)))
        self.assertIsNone(result["metadata"]["teste.lista"])
        self.assertEqual(result["metadata"]["general.depois"], "ok")

    # --- erros -----------------------------------------------------------
    def test_magic_invalido(self):
        path = self.write(b"NOPE" + build_gguf(base_entries())[4:])
        with self.assertRaises(gguf.GgufError):
            gguf.analyze(path)

    def test_versao_nao_suportada(self):
        path = self.write(build_gguf(base_entries(), version=99))
        with self.assertRaises(gguf.GgufError):
            gguf.analyze(path)

    def test_arquivo_truncado(self):
        data = build_gguf(base_entries())
        path = self.write(data[:-6])
        with self.assertRaises(gguf.GgufError):
            gguf.analyze(path)

    def test_limite_de_metadados(self):
        path = self.write(build_gguf(base_entries()))
        with self.assertRaises(gguf.GgufError):
            gguf.read_metadata(path, max_bytes=16)

    def test_tipo_desconhecido(self):
        entries = base_entries() + [("general.estranho", 77, b"")]
        with self.assertRaises(gguf.GgufError):
            gguf.read_metadata(self.write(build_gguf(entries)))

    def test_kv_count_abusivo(self):
        data = bytearray(build_gguf(base_entries()))
        data[16:24] = struct.pack("<Q", 5_000_000)
        with self.assertRaises(gguf.GgufError):
            gguf.read_metadata(self.write(bytes(data)))


class GgufAuxTest(unittest.TestCase):
    def test_quant_name(self):
        self.assertEqual(gguf.quant_name(15), "Q4_K_M")
        self.assertEqual(gguf.quant_name(0), "F32")
        self.assertEqual(gguf.quant_name(999), "desconhecida")
        self.assertEqual(gguf.quant_name(None), "desconhecida")
        self.assertEqual(gguf.quant_name("15"), "desconhecida")

    def test_infer_quant_por_nome(self):
        self.assertEqual(
            gguf.infer_quant("Qwen2.5-1.5B-Instruct-Q4_K_M.gguf"), "Q4_K_M")
        self.assertEqual(
            gguf.infer_quant("llama-3.2-1b-instruct-q4_k_m.gguf"), "Q4_K_M")
        self.assertEqual(gguf.infer_quant("modelo-IQ3_XS.gguf"), "IQ3_XS")
        self.assertEqual(gguf.infer_quant("smollm2-135m.Q8_0.gguf"), "Q8_0")
        self.assertEqual(gguf.infer_quant(None, ""), "?")
        self.assertEqual(gguf.infer_quant("sem-quant.gguf"), "?")

    def test_summarize_usa_nome_do_arquivo_como_fallback(self):
        result = {
            "version": 3,
            "tensor_count": 4,
            "metadata": {},
            "metadata_bytes": 12,
            "truncated": False,
        }
        info = gguf.summarize(result, filename="/tmp/Llama-3.2-1B-Q4_K_M.gguf")
        self.assertEqual(info["name"], "Llama-3.2-1B-Q4_K_M.gguf")
        self.assertEqual(info["architecture"], "?")
        self.assertEqual(info["quant"], "Q4_K_M")
        self.assertIsNone(info["context_length"])

    def test_contexto_por_arquitetura(self):
        result = {"version": 3, "tensor_count": 1, "metadata": {
            "general.architecture": "qwen2",
            "qwen2.context_length": 32768,
        }}
        info = gguf.summarize(result)
        self.assertEqual(info["context_length"], 32768)

    def test_format_size(self):
        self.assertEqual(gguf.format_size(0), "?")
        self.assertEqual(gguf.format_size(None), "?")
        self.assertEqual(gguf.format_size(512), "512 B")
        self.assertEqual(gguf.format_size(1024), "1 KB")
        self.assertEqual(gguf.format_size(1536), "1.50 KB")
        self.assertEqual(gguf.format_size(105_454_432), "100.57 MB")


if __name__ == "__main__":
    unittest.main()
