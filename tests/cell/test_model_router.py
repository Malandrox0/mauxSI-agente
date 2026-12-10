#!/usr/bin/env python3
"""Testes do roteador multi-modelo + organizador (model_router.py).

Rode no PC:

    python tests/cell/test_model_router.py
"""

import os
import sys
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

sys.path.insert(0, os.path.join(ROOT, "runtimes", "android"))

from model_router import (  # noqa: E402
    ModelRouter,
    RouterSlot,
    category_for,
    inside_project,
    plan_organization,
    suggest_role,
)


class RouterTest(unittest.TestCase):
    def test_suggest_role_vision(self):
        self.assertEqual(suggest_role("analise a imagem deste print"), "vision")
        self.assertEqual(suggest_role("veja esta foto e me diga o que tem"), "vision")

    def test_suggest_role_voice(self):
        self.assertEqual(suggest_role("responda por voz, por favor"), "voice")
        self.assertEqual(suggest_role("fale comigo sobre o projeto"), "voice")

    def test_suggest_role_text_default(self):
        self.assertEqual(suggest_role("corrija este codigo"), "text")
        self.assertEqual(suggest_role(""), "text")

    def test_router_slot_roundtrip(self):
        router = ModelRouter()
        router.set_slot(RouterSlot(
            "text", "qwen2.5-1.5b-instruct-q4_k_m.gguf",
            "Qwen2.5-1.5B (texto)", "texto",
        ))
        self.assertEqual(
            router.slot_for("text").model_file,
            "qwen2.5-1.5b-instruct-q4_k_m.gguf",
        )
        self.assertIsNone(router.slot_for("vision"))
        self.assertTrue(router.route("corrija este codigo").model_file.endswith(".gguf"))


class OrganizerTest(unittest.TestCase):
    def test_category_for_family_by_filename(self):
        self.assertEqual(category_for("mae.jpg"), "Familia")
        self.assertEqual(category_for("foto do filho.png"), "Familia")
        self.assertEqual(category_for("evelen_2026.jpg"), "Familia")

    def test_category_for_by_extension(self):
        self.assertEqual(category_for("relatorio.pdf"), "Documentos")
        self.assertEqual(category_for("video.mp4"), "Videos")
        self.assertEqual(category_for("musica.mp3"), "Audios")
        self.assertEqual(category_for("backup.zip"), "Compactados")
        self.assertEqual(category_for("app.apk"), "Apps")
        self.assertEqual(category_for("sem_extensao"), "Outros")

    def test_inside_project_blocks_escape(self):
        root = "/storage/emulated/0/Projeto"
        self.assertTrue(inside_project(root, root + "/Imagens/foto.jpg"))
        self.assertTrue(inside_project(root, root))
        self.assertFalse(inside_project(root, "/storage/emulated/0/Outros/foto.jpg"))
        self.assertFalse(inside_project(root, root + "_fora/foto.jpg"))
        self.assertFalse(inside_project(root, "/storage/emulated/0/Projeto../segredo.txt"))

    def test_plan_organization_skips_categorized_and_plans_rest(self):
        root = "/storage/emulated/0/Projeto"
        files = [
            root + "/mae.jpg",
            root + "/relatorio.pdf",
            root + "/Imagens/ja_organizada.png",
            root + "/video.mp4",
        ]
        plan = plan_organization(root, files)
        by_from = {p.from_path: p for p in plan}
        self.assertEqual(len(plan), 3)
        self.assertTrue(by_from[root + "/mae.jpg"].to_folder.endswith("/Familia"))
        self.assertTrue(by_from[root + "/relatorio.pdf"].to_folder.endswith("/Documentos"))
        self.assertTrue(by_from[root + "/video.mp4"].to_folder.endswith("/Videos"))
        self.assertNotIn(root + "/Imagens/ja_organizada.png", by_from)


if __name__ == "__main__":
    unittest.main()
