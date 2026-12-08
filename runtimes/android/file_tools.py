#!/usr/bin/env python3
"""Ferramentas de arquivos do núcleo Android/Termux (Fase C2.1, C2.3 e C2.4).

Só biblioteca padrão. Cada ferramenta declara um risco e é executada pelo
``AgentCore``, que consulta o Policy Engine antes. Além disso, as ferramentas
conferem por conta própria se os caminhos são protegidos: o Policy Engine só
olha ``args["path"]``, e ``move``/``copy`` usam ``src``/``dst``.

Desfazer: antes de sobrescrever ou apagar, o conteúdo vai para a lixeira
(``~/.mauxsi/trash`` por padrão). ``undo`` restaura o estado anterior. Nada é
apagado de verdade nessa camada.

Uso:
    from file_tools import build_registry
    registry = build_registry()

Teste rápido das ferramentas disponíveis:
    python3 file_tools.py --tools
"""
import fnmatch
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid

_HERE = os.path.dirname(os.path.abspath(__file__))
_PACKAGES = os.path.join(os.path.dirname(os.path.dirname(_HERE)), "packages")
if _PACKAGES not in sys.path:
    sys.path.insert(0, _PACKAGES)

from contracts import Risk, ToolSpec  # noqa: E402
from security import is_protected  # noqa: E402
from tools import default_registry  # noqa: E402

CATEGORY = "arquivos"
DEFAULT_MAX_READ = 100_000
DEFAULT_MAX_SEARCH_RESULTS = 50
DEFAULT_MAX_SEARCH_FILE = 2_000_000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv"}


def _abs(path):
    return os.path.abspath(os.path.expanduser(str(path)))


def _guard(*paths):
    """Recusa qualquer caminho protegido, mesmo quando o Policy Engine não vê."""
    for raw in paths:
        if raw is None or str(raw) == "":
            continue
        if is_protected(raw):
            raise PermissionError("caminho protegido: %s" % raw)


def _guard_delete(path, trash):
    """Além do caminho protegido, recusa apagar raízes do próprio ambiente."""
    _guard(path)
    target = os.path.normcase(_abs(path)).replace("\\", "/")
    critical = set()
    for value in (
        os.environ.get("HOME"),
        os.path.expanduser("~"),
        os.environ.get("PREFIX"),
        os.environ.get("TMPDIR"),
        trash.root,
    ):
        if value:
            critical.add(os.path.normcase(_abs(value)).replace("\\", "/"))
    if not critical:
        return
    if target in critical:
        raise PermissionError("recusa apagar raiz do ambiente: %s" % path)
    for item in critical:
        if item.startswith(target.rstrip("/") + "/"):
            raise PermissionError("recusa apagar pasta que contém o ambiente: %s" % path)


def _remove(path):
    if os.path.islink(path) or os.path.isfile(path):
        os.remove(path)
    elif os.path.isdir(path):
        shutil.rmtree(path)
    elif os.path.lexists(path):
        os.remove(path)


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _copy_entry(src, dst):
    """Copia preservando symlink, arquivo ou árvore de diretórios."""
    if os.path.islink(src):
        os.symlink(os.readlink(src), dst)
    elif os.path.isdir(src):
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst)


class Trash:
    """Lixeira do agente: guarda o estado anterior para ``undo``.

    Layout:
        <root>/<id>/meta.json
        <root>/<id>/payload   (quando há conteúdo guardado)
    """

    def __init__(self, root=None):
        if root is None:
            home = os.environ.get("HOME") or os.path.expanduser("~")
            root = os.path.join(home, ".mauxsi", "trash")
        self.root = _abs(root)

    def _new_id(self):
        return time.strftime("%Y%m%d-%H%M%S", time.localtime()) + "-" + uuid.uuid4().hex[:8]

    def _entry_dir(self, entry_id):
        return os.path.join(self.root, str(entry_id))

    def _meta_path(self, entry_dir):
        return os.path.join(entry_dir, "meta.json")

    def _save(self, entry_dir, meta):
        with open(self._meta_path(entry_dir), "w", encoding="utf-8") as f:
            json.dump(meta, f, ensure_ascii=False, indent=2)

    def _load(self, entry_id):
        entry_dir = self._entry_dir(entry_id)
        meta_path = self._meta_path(entry_dir)
        if not os.path.isfile(meta_path):
            raise FileNotFoundError("entrada de lixeira não encontrada: %s" % entry_id)
        with open(meta_path, "r", encoding="utf-8") as f:
            return entry_dir, json.load(f)

    def begin(self, path, kind="overwrite"):
        """Guarda o estado atual de ``path`` (cópia) antes de modificá-lo."""
        target = _abs(path)
        existed = os.path.lexists(target)
        if kind == "create" and existed:
            kind = "overwrite"
        entry_id = self._new_id()
        entry_dir = self._entry_dir(entry_id)
        os.makedirs(entry_dir, exist_ok=False)
        meta = {
            "id": entry_id,
            "kind": kind,
            "original": target,
            "existed": existed,
            "payload": False,
            "created_at": time.time(),
        }
        try:
            if existed:
                _copy_entry(target, os.path.join(entry_dir, "payload"))
                meta["payload"] = True
        except Exception:
            shutil.rmtree(entry_dir, ignore_errors=True)
            raise
        self._save(entry_dir, meta)
        return entry_id

    def take(self, path):
        """Move ``path`` para a lixeira (usado pelo ``delete``)."""
        target = _abs(path)
        if not os.path.lexists(target):
            raise FileNotFoundError("não existe: %s" % path)
        entry_id = self._new_id()
        entry_dir = self._entry_dir(entry_id)
        os.makedirs(entry_dir, exist_ok=False)
        try:
            shutil.move(target, os.path.join(entry_dir, "payload"))
        except Exception:
            shutil.rmtree(entry_dir, ignore_errors=True)
            raise
        self._save(entry_dir, {
            "id": entry_id,
            "kind": "delete",
            "original": target,
            "existed": True,
            "payload": True,
            "created_at": time.time(),
        })
        return entry_id

    def track_move(self, src, dst):
        """Registra um ``move`` concluído para que ``undo`` possa voltar."""
        entry_id = self._new_id()
        entry_dir = self._entry_dir(entry_id)
        os.makedirs(entry_dir, exist_ok=False)
        self._save(entry_dir, {
            "id": entry_id,
            "kind": "move",
            "original": _abs(dst),
            "src": _abs(src),
            "dst": _abs(dst),
            "existed": True,
            "payload": False,
            "created_at": time.time(),
        })
        return entry_id

    def record_written(self, entry_id, path):
        """Anota o que foi escrito, para o undo saber se o arquivo mudou depois."""
        entry_dir, meta = self._load(entry_id)
        meta["written_sha256"] = _sha256(path)
        meta["written_size"] = os.path.getsize(path)
        self._save(entry_dir, meta)

    def discard(self, entry_id):
        shutil.rmtree(self._entry_dir(entry_id), ignore_errors=True)

    def list(self):
        if not os.path.isdir(self.root):
            return []
        entries = []
        for name in sorted(os.listdir(self.root), reverse=True):
            try:
                _, meta = self._load(name)
            except (OSError, ValueError):
                continue
            entries.append(meta)
        return entries

    def restore(self, entry_id, force=False):
        entry_dir, meta = self._load(entry_id)
        kind = meta.get("kind", "")
        original = meta["original"]
        _guard(original)
        saved_current = ""

        if kind == "move":
            src = meta["src"]
            dst = meta["dst"]
            if not os.path.lexists(dst):
                raise FileNotFoundError("destino do move não existe mais: %s" % dst)
            if os.path.lexists(src):
                if not force:
                    raise FileExistsError(
                        "origem já ocupada: %s (use force=True para guardá-la na lixeira)" % src
                    )
                saved_current = self.begin(src, "undo-replaced")
                _remove(src)
            shutil.move(dst, src)
            shutil.rmtree(entry_dir, ignore_errors=True)
            return {"restored": src, "removed": dst, "saved_current": saved_current}

        if not meta.get("existed"):
            # write_file criou um arquivo novo: desfazer = removê-lo, mas só se
            # ninguém o modificou depois (comparação por sha256).
            if os.path.lexists(original):
                if not force:
                    current = _sha256(original) if os.path.isfile(original) else ""
                    if current != meta.get("written_sha256"):
                        raise ValueError(
                            "arquivo mudou desde a escrita; use force=True para removê-lo"
                        )
                _remove(original)
                removed = True
            else:
                removed = False
            shutil.rmtree(entry_dir, ignore_errors=True)
            return {"restored": original, "removed": removed, "saved_current": ""}

        payload = os.path.join(entry_dir, "payload")
        if not os.path.lexists(payload):
            raise FileNotFoundError("conteúdo guardado não encontrado: %s" % entry_id)
        if os.path.lexists(original):
            saved_current = self.begin(original, "undo-replaced")
            _remove(original)
        parent = os.path.dirname(original)
        if parent:
            os.makedirs(parent, exist_ok=True)
        shutil.move(payload, original)
        shutil.rmtree(entry_dir, ignore_errors=True)
        return {"restored": original, "removed": "", "saved_current": saved_current}


class FileTools:
    """Implementação das ferramentas. Cada método é chamado com kwargs."""

    def __init__(self, trash=None):
        self.trash = trash if trash is not None else Trash()

    # --- leitura ---------------------------------------------------------
    def read_file(self, path, max_bytes=DEFAULT_MAX_READ):
        _guard(path)
        target = _abs(path)
        with open(target, "r", encoding="utf-8", errors="replace") as f:
            return f.read(max_bytes)

    def list_dir(self, path="."):
        _guard(path)
        target = _abs(path)
        if not os.path.isdir(target):
            raise NotADirectoryError("não é uma pasta: %s" % path)
        entries = []
        with os.scandir(target) as it:
            for item in it:
                try:
                    stat = item.stat(follow_symlinks=False)
                except OSError:
                    stat = None
                if item.is_symlink():
                    kind = "link"
                elif item.is_dir(follow_symlinks=False):
                    kind = "dir"
                else:
                    kind = "file"
                entries.append({
                    "name": item.name,
                    "kind": kind,
                    "size": stat.st_size if stat and kind == "file" else None,
                    "mtime": stat.st_mtime if stat else None,
                })
        entries.sort(key=lambda e: (e["kind"] != "dir", e["name"].lower()))
        return {"path": target, "entries": entries, "count": len(entries)}

    def search_text(
        self,
        pattern,
        path=".",
        include="*",
        max_results=DEFAULT_MAX_SEARCH_RESULTS,
        max_file_bytes=DEFAULT_MAX_SEARCH_FILE,
        case_sensitive=True,
        regex=False,
    ):
        _guard(path)
        root = _abs(path)
        if not os.path.isdir(root):
            raise NotADirectoryError("não é uma pasta: %s" % path)
        expr = pattern if regex else re.escape(pattern)
        flags = 0 if case_sensitive else re.IGNORECASE
        matcher = re.compile(expr, flags)
        matches = []
        files_scanned = 0
        truncated = False

        for current, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
            for name in files:
                if include and include != "*":
                    rel = os.path.relpath(os.path.join(current, name), root).replace("\\", "/")
                    if not (fnmatch.fnmatch(name, include) or fnmatch.fnmatch(rel, include)):
                        continue
                full = os.path.join(current, name)
                try:
                    if os.path.getsize(full) > max_file_bytes:
                        continue
                    with open(full, "rb") as probe:
                        if b"\x00" in probe.read(4096):
                            continue
                    files_scanned += 1
                    with open(full, "r", encoding="utf-8", errors="replace") as f:
                        for number, line in enumerate(f, 1):
                            if matcher.search(line):
                                matches.append({
                                    "path": full,
                                    "line": number,
                                    "text": line.rstrip("\r\n")[:400],
                                })
                                if len(matches) >= max_results:
                                    truncated = True
                                    return {
                                        "pattern": pattern,
                                        "root": root,
                                        "matches": matches,
                                        "files_scanned": files_scanned,
                                        "truncated": truncated,
                                    }
                except OSError:
                    continue
        return {
            "pattern": pattern,
            "root": root,
            "matches": matches,
            "files_scanned": files_scanned,
            "truncated": truncated,
        }

    # --- escrita ---------------------------------------------------------
    def write_file(self, path, content, overwrite=True, encoding="utf-8"):
        _guard(path)
        target = _abs(path)
        if not isinstance(content, str):
            raise TypeError("content precisa ser texto (str)")
        if os.path.isdir(target):
            raise IsADirectoryError("é uma pasta: %s" % path)
        existed = os.path.lexists(target)
        if existed and not overwrite:
            raise FileExistsError("arquivo já existe (overwrite=False): %s" % path)
        parent = os.path.dirname(target)
        if parent:
            os.makedirs(parent, exist_ok=True)
        entry_id = self.trash.begin(target, "overwrite" if existed else "create")
        temp = target + ".mauxsi-tmp-" + uuid.uuid4().hex[:8]
        try:
            with open(temp, "w", encoding=encoding, newline="") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.replace(temp, target)
        except Exception:
            if os.path.lexists(temp):
                os.remove(temp)
            self.trash.discard(entry_id)
            raise
        self.trash.record_written(entry_id, target)
        return {
            "path": target,
            "bytes": len(content.encode(encoding)),
            "created": not existed,
            "undo": entry_id,
        }

    def make_dir(self, path, parents=True, exist_ok=True):
        _guard(path)
        target = _abs(path)
        existed = os.path.isdir(target)
        if existed and not exist_ok:
            raise FileExistsError("pasta já existe: %s" % path)
        if parents:
            os.makedirs(target, exist_ok=exist_ok)
        else:
            os.mkdir(target)
        return {"path": target, "created": not existed}

    def copy(self, src, dst, overwrite=False):
        _guard(src, dst)
        source = _abs(src)
        if not os.path.lexists(source):
            raise FileNotFoundError("não existe: %s" % src)
        dest = _abs(dst)
        if dest == source:
            raise ValueError("origem e destino iguais: %s" % src)
        if os.path.isdir(dest) and not os.path.islink(dest):
            dest = os.path.join(dest, os.path.basename(source.rstrip("/\\")))
        backup = ""
        if os.path.lexists(dest):
            if not overwrite:
                raise FileExistsError("destino já existe (overwrite=False): %s" % dest)
            backup = self.trash.begin(dest, "overwrite")
            _remove(dest)
        parent = os.path.dirname(dest)
        if parent:
            os.makedirs(parent, exist_ok=True)
        if os.path.isdir(source) and not os.path.islink(source):
            shutil.copytree(source, dest, symlinks=True)
        else:
            shutil.copy2(source, dest, follow_symlinks=False)
        return {"src": source, "dst": dest, "backup": backup}

    def move(self, src, dst, overwrite=False):
        _guard(src, dst)
        source = _abs(src)
        if not os.path.lexists(source):
            raise FileNotFoundError("não existe: %s" % src)
        dest = _abs(dst)
        if dest == source:
            raise ValueError("origem e destino iguais: %s" % src)
        if os.path.isdir(dest) and not os.path.islink(dest):
            dest = os.path.join(dest, os.path.basename(source.rstrip("/\\")))
        backup = ""
        if os.path.lexists(dest):
            if not overwrite:
                raise FileExistsError("destino já existe (overwrite=False): %s" % dest)
            backup = self.trash.begin(dest, "overwrite")
            _remove(dest)
        parent = os.path.dirname(dest)
        if parent:
            os.makedirs(parent, exist_ok=True)
        shutil.move(source, dest)
        undo_id = self.trash.track_move(source, dest)
        return {"src": source, "dst": dest, "backup": backup, "undo": undo_id}

    def delete(self, path):
        _guard_delete(path, self.trash)
        target = _abs(path)
        entry_id = self.trash.take(target)
        return {
            "path": target,
            "trash": entry_id,
            "undo": entry_id,
            "hint": "nada foi apagado de verdade; use undo para restaurar",
        }

    # --- lixeira ---------------------------------------------------------
    def undo(self, entry, force=False):
        return self.trash.restore(entry, force=force)

    def trash_list(self):
        return {"root": self.trash.root, "entries": self.trash.list()}


READ_FILE = ToolSpec("read_file", CATEGORY, "Lê um arquivo de texto", Risk.READ)
LIST_DIR = ToolSpec("list_dir", CATEGORY, "Lista o conteúdo de uma pasta", Risk.READ)
SEARCH_TEXT = ToolSpec(
    "search_text", CATEGORY, "Procura texto em arquivos de uma pasta", Risk.READ
)
WRITE_FILE = ToolSpec(
    "write_file", CATEGORY, "Escreve ou sobrescreve um arquivo (com cópia de segurança)", Risk.WRITE
)
MAKE_DIR = ToolSpec("make_dir", CATEGORY, "Cria uma pasta", Risk.WRITE)
COPY = ToolSpec("copy", CATEGORY, "Copia arquivo ou pasta", Risk.WRITE)
MOVE = ToolSpec("move", CATEGORY, "Move ou renomeia arquivo ou pasta", Risk.WRITE)
DELETE = ToolSpec(
    "delete", CATEGORY, "Move um arquivo ou pasta para a lixeira do agente", Risk.DESTRUCTIVE
)
UNDO = ToolSpec(
    "undo", CATEGORY, "Desfaz uma escrita, movimento ou exclusão usando a lixeira", Risk.DESTRUCTIVE
)
TRASH_LIST = ToolSpec("trash_list", CATEGORY, "Lista o que está guardado na lixeira", Risk.READ)

SPECS = (
    READ_FILE,
    LIST_DIR,
    SEARCH_TEXT,
    WRITE_FILE,
    MAKE_DIR,
    COPY,
    MOVE,
    DELETE,
    UNDO,
    TRASH_LIST,
)


def build_registry(trash=None):
    """Registry pronto para o AgentCore, com as ferramentas da Fase C2."""
    tools = FileTools(trash)
    registry = default_registry()
    for spec in SPECS:
        registry.register(spec, getattr(tools, spec.name))
    return registry


def main(argv):
    if "--tools" in argv:
        print(json.dumps(
            [
                {"name": s.name, "risk": s.risk.name, "description": s.description}
                for s in SPECS
            ],
            ensure_ascii=False,
            indent=2,
        ))
        return 0
    print(__doc__.strip())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
