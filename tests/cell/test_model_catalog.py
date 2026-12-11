#!/usr/bin/env python3
"""Testes do catálogo de modelos e do perfil do aparelho (Fase C3.3).

As indicações têm que sair dos dados reais do aparelho. Aqui simulamos
aparelhos de 100 MB, 512 MB, 2 GB, 8 GB e um com pouco armazenamento.

Rode no PC:
    python tests/cell/test_model_catalog.py
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

import model_catalog as cat  # noqa: E402

MIB = 1024 * 1024
GIB = 1024 * MIB


def profile(total, available=None, storage=64 * GIB):
    return {
        "ram_total": total,
        "ram_available": total if available is None else available,
        "storage_free": storage,
        "abi": "arm64-v8a",
        "sdk": 34,
        "cores": 8,
        "android": True,
    }


def by_id(report):
    return {item["id"]: item for item in report["models"]}


class DeviceProfileTest(unittest.TestCase):
    def test_perfil_explicito(self):
        result = cat.device_profile(
            total_ram=123 * MIB, available_ram=45 * MIB,
            storage_free=7 * MIB, abi="arm64-v8a", sdk=34, cores=8,
        )
        self.assertEqual(result["ram_total"], 123 * MIB)
        self.assertEqual(result["ram_available"], 45 * MIB)
        self.assertEqual(result["storage_free"], 7 * MIB)
        self.assertEqual(result["abi"], "arm64-v8a")
        self.assertEqual(result["sdk"], 34)
        self.assertEqual(result["cores"], 8)
        self.assertIsInstance(result["android"], bool)

    def test_le_meminfo_e_usa_memavailable(self):
        with tempfile.TemporaryDirectory() as box:
            meminfo = os.path.join(box, "meminfo")
            with open(meminfo, "w", encoding="utf-8") as f:
                f.write("MemTotal:       1024000 kB\n")
                f.write("MemFree:         100000 kB\n")
                f.write("MemAvailable:    200000 kB\n")
            result = cat.device_profile(
                storage_free=1 * GIB, abi="x", sdk=1, cores=1,
                meminfo_path=meminfo,
            )
        self.assertEqual(result["ram_total"], 1024000 * 1024)
        self.assertEqual(result["ram_available"], 200000 * 1024)

    def test_sem_memavailable_cai_para_memfree(self):
        with tempfile.TemporaryDirectory() as box:
            meminfo = os.path.join(box, "meminfo")
            with open(meminfo, "w", encoding="utf-8") as f:
                f.write("MemTotal:       500000 kB\n")
                f.write("MemFree:         50000 kB\n")
            result = cat.device_profile(
                storage_free=1, abi="x", sdk=1, cores=1,
                meminfo_path=meminfo,
            )
        self.assertEqual(result["ram_available"], 50000 * 1024)

    def test_meminfo_ausente_nao_quebra(self):
        result = cat.device_profile(
            storage_free=0, abi="x", sdk=1, cores=1,
            meminfo_path="/caminho/que/nao/existe",
        )
        self.assertEqual(result["ram_total"], 0)
        self.assertEqual(result["ram_available"], 0)


class RecommendTest(unittest.TestCase):
    def test_aparelho_de_100mb_nao_cabe_nada(self):
        report = cat.recommend(profile(100 * MIB, 100 * MIB, 64 * GIB))
        self.assertIsNone(report["best"])
        self.assertIn("Nenhum modelo cabe", report["message"])
        for item in report["models"]:
            self.assertEqual(item["verdict"], "no_ram")
        # O menor requisito continua sendo exposto para o usuário entender.
        self.assertEqual(report["models"][0]["id"], "smollm2-135m")

    def test_aparelho_de_512mb_recomenda_o_menor(self):
        report = cat.recommend(profile(512 * MIB, 512 * MIB, 64 * GIB))
        best = report["best"]
        self.assertIsNotNone(best)
        self.assertEqual(best["id"], "smollm2-135m")
        self.assertEqual(by_id(report)["smollm2-135m"]["verdict"], "fits")
        self.assertIn("Recomendado", report["message"])

    def test_512mb_com_pouca_ram_livre_fica_tight(self):
        report = cat.recommend(profile(512 * MIB, 200 * MIB, 64 * GIB))
        self.assertEqual(by_id(report)["smollm2-135m"]["verdict"], "tight")
        # Ainda é o maior que cabe em RAM total, então segue recomendado.
        self.assertEqual(report["best"]["id"], "smollm2-135m")

    def test_2gb_recomenda_ate_1_5b(self):
        report = cat.recommend(profile(2 * GIB, 2 * GIB, 64 * GIB))
        self.assertEqual(report["best"]["id"], "qwen2.5-1.5b")
        verdicts = by_id(report)
        self.assertEqual(verdicts["qwen2.5-1.5b"]["verdict"], "fits")
        self.assertEqual(verdicts["llama-3.2-3b"]["verdict"], "no_ram")
        self.assertEqual(verdicts["qwen2.5-7b"]["verdict"], "no_ram")

    def test_8gb_recomenda_o_7b(self):
        report = cat.recommend(profile(8 * GIB, 8 * GIB, 128 * GIB))
        self.assertEqual(report["best"]["id"], "qwen2.5-7b")
        self.assertEqual(by_id(report)["qwen2.5-7b"]["verdict"], "fits")

    def test_pouco_armazenamento_bloqueia_por_espaco(self):
        report = cat.recommend(profile(16 * GIB, 16 * GIB, 100 * MIB))
        self.assertIsNone(report["best"])
        for item in report["models"]:
            self.assertEqual(item["verdict"], "no_storage")
        self.assertIn("Nenhum modelo cabe", report["message"])
        self.assertIn("O bloqueio e o espaco, nao a RAM", report["message"])
        self.assertIn("comporta ate o Qwen2.5 7B", report["message"])

    def test_3_4gb_com_pouco_espaco_culpa_o_armazenamento(self):
        # Cenario do aparelho do usuario: RAM de sobra para o 135M, mas o
        # arquivo nao cabe no volume. A mensagem nao pode culpar a RAM.
        report = cat.recommend(profile(int(3.4 * GIB), int(3.4 * GIB), 200 * MIB))
        self.assertIsNone(report["best"])
        self.assertIn("Nenhum modelo cabe", report["message"])
        self.assertIn("O bloqueio e o espaco, nao a RAM", report["message"])
        self.assertIn("SmolLM2 135M", report["message"])
        self.assertIn("200 MB", report["message"])

    def test_100mb_de_ram_culpa_a_ram(self):
        report = cat.recommend(profile(100 * MIB, 100 * MIB, 64 * GIB))
        self.assertIn("A RAM e o bloqueio", report["message"])
        self.assertNotIn("O bloqueio e o espaco", report["message"])

    def test_espaco_medio_exclui_apenas_os_grandes(self):
        # 4 GB de RAM, mas só 2 GB livres: o 3B cabe em RAM e não em disco.
        report = cat.recommend(profile(4 * GIB, 4 * GIB, 2 * GIB))
        verdicts = by_id(report)
        self.assertEqual(verdicts["qwen2.5-1.5b"]["verdict"], "fits")
        self.assertEqual(verdicts["llama-3.2-3b"]["verdict"], "no_storage")
        self.assertEqual(report["best"]["id"], "qwen2.5-1.5b")

    def test_ordenacao_poe_os_incompativeis_no_fim(self):
        report = cat.recommend(profile(2 * GIB, 2 * GIB, 64 * GIB))
        verdicts = [item["verdict"] for item in report["models"]]
        ruins = [i for i, v in enumerate(verdicts) if v in ("no_ram", "no_storage")]
        bons = [i for i, v in enumerate(verdicts) if v not in ("no_ram", "no_storage")]
        if ruins and bons:
            self.assertGreater(min(ruins), max(bons))
        rams = [report["models"][i]["min_ram_bytes"] for i in bons]
        self.assertEqual(rams, sorted(rams))

    def test_cada_modelo_traz_link_e_requisitos(self):
        report = cat.recommend(profile(4 * GIB, 4 * GIB, 64 * GIB))
        for item in report["models"]:
            self.assertTrue(item["url"].startswith("https://huggingface.co/"))
            self.assertTrue(item["url"].endswith(item["file"]))
            self.assertTrue(item["page_url"].startswith("https://huggingface.co/"))
            self.assertEqual(
                item["need_storage"],
                item["size_bytes"] + cat.STORAGE_MARGIN,
            )
            self.assertGreater(item["min_ram_bytes"], 0)
            self.assertEqual(item["quant"], "Q4_K_M")

    def test_catalogo_nao_tem_tamanho_invalido(self):
        ids = set()
        for model in cat.CATALOG:
            self.assertNotIn(model["id"], ids)
            ids.add(model["id"])
            self.assertGreater(model["size_bytes"], 0)
            self.assertGreater(model["min_ram_bytes"], 0)
            self.assertLessEqual(
                model["size_bytes"], 1024 ** 3 * 8,
                "modelo grande demais para celular",
            )

    def test_format_size(self):
        self.assertEqual(cat.format_size(0), "?")
        self.assertEqual(cat.format_size(512 * MIB), "512 MB")
        self.assertEqual(cat.format_size(2 * GIB), "2 GB")


if __name__ == "__main__":
    unittest.main()
