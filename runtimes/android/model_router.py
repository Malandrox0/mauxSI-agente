"""Roteador multi-modelo + Organizador da pasta do projeto (nucleo).

Espelha, em Python puro (sem dependencias), a logica de ModelRouter.kt /
ProjectOrganizer (app Android), para que o nucleo local (server_min.py)
possa usar a mesma regra sem duplicar comportamento.

Ideia do Mauricio (PR #3, docs/cell/ROADMAP.md secao 8):
2-3 GGUFs num so servico, trocando o modelo conforme a necessidade:
visao ve um print e traz um relatorio, texto analisa e continua o
trabalho, voz fala/escuta e o usuario pede por voz para analisar texto
e imagens no PC ou no Cell.

LIMITES VERIFICADOS (2026-12-10):
- O nucleo atual (server_min.py) NAO tem inferencia: so GET /health,
  POST /echo, GET /tools, POST /tool. gguf.py so le metadados de GGUF,
  nunca carrega um modelo na memoria.
- Este arquivo NAO carrega nenhum modelo: ele so decide QUAL papel usar
  e MONTA o plano de organizacao. A troca real de modelo GGUF e a
  visao/voz dependem de um motor de inferencia GGUF no nucleo, que
  ainda nao existe. Nao inventar que funciona.
- Organizador: so opera DENTRO da pasta escolhida pelo usuario.
  Mover/renomear so com confirmacao do usuario (plan_organization
  apenas MONTA o plano; a execucao e feita depois, com aprovacao).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

# ---------------------------------------------------------------- roteador

VISION_HINTS = (
    "print", "screenshot", "foto", "imagem", "veja", "olhe",
    "analise a imagem", "o que tem na tela", "descreva a foto",
)
VOICE_HINTS = (
    "fale", "diga", "responda por voz", "escute", "ouca", "por voz",
)


def suggest_role(prompt: str) -> str:
    """Sugere o papel ('vision' | 'voice' | 'text') a partir do pedido."""
    p = prompt.lower()
    if any(h in p for h in VISION_HINTS):
        return "vision"
    if any(h in p for h in VOICE_HINTS):
        return "voice"
    return "text"


@dataclass
class RouterSlot:
    role: str           # vision | text | voice
    model_file: str     # ex.: qwen2.5-1.5b-instruct-q4_k_m.gguf
    display_name: str
    capability: str     # ex.: visao, texto, voz
    enabled: bool = True


@dataclass
class ModelRouter:
    """Guarda os slots escolhidos pelo usuario (nunca adivinhados)."""
    slots: dict = field(default_factory=dict)

    def set_slot(self, slot: RouterSlot) -> None:
        self.slots[slot.role] = slot

    def slot_for(self, role: str):
        return self.slots.get(role)

    def route(self, prompt: str):
        """Retorna o slot do papel sugerido, ou None se nao configurado."""
        return self.slot_for(suggest_role(prompt))

# ------------------------------------------------------------- organizador

FAMILY_WORDS = (
    "mae", "pai", "filho", "filha", "irmao", "irma", "avo", "avó",
    "esposa", "marido", "familia", "família", "evelen", "mauricio",
)

EXT_CATEGORIES = {
    "Imagens": {"jpg", "jpeg", "png", "webp", "gif", "heic", "bmp"},
    "Videos": {"mp4", "mov", "mkv", "webm", "avi"},
    "Audios": {"mp3", "wav", "ogg", "m4a", "flac"},
    "Documentos": {"pdf", "doc", "docx", "txt", "md", "xls", "xlsx", "ppt", "pptx"},
    "Compactados": {"zip", "rar", "7z", "tar", "gz"},
    "Apps": {"apk", "exe", "msi", "dmg"},
}


def category_for(file_name: str) -> str:
    """Categoria de um arquivo, por nome (familia) e por extensao."""
    lower = file_name.lower()
    if any(w in lower for w in FAMILY_WORDS):
        return "Familia"
    ext = lower.rsplit(".", 1)[-1] if "." in lower else ""
    for category, exts in EXT_CATEGORIES.items():
        if ext in exts:
            return category
    return "Outros"


def inside_project(project_folder: str, path: str) -> bool:
    """True somente quando path esta DENTRO da pasta do projeto."""
    root = os.path.normpath(project_folder)
    p = os.path.normpath(path)
    return p == root or p.startswith(root + os.sep)


@dataclass
class PlannedMove:
    from_path: str
    to_folder: str
    reason: str


def plan_organization(project_folder: str, files) -> list:
    """Monta o plano de organizacao. NAO move nada.

    Arquivos ja dentro de uma pasta de categoria sao ignorados.
    """
    categories = set(EXT_CATEGORIES) | {"Familia", "Outros"}
    plan = []
    for f in files:
        name = os.path.basename(f)
        parent = os.path.basename(os.path.dirname(f))
        if parent in categories:
            continue
        category = category_for(name)
        # Sempre com "/" (contrato do Android); os.path.join usaria "\" no Windows.
        to_folder = project_folder.rstrip("/\\") + "/" + category
        plan.append(PlannedMove(
            from_path=f,
            to_folder=to_folder,
            reason=f"Categoria: {category}",
        ))
    return plan
