from contracts import ToolSpec, Risk

class ToolRegistry:
    def __init__(self):
        self._tools = {}
    def register(self, spec: ToolSpec, fn):
        self._tools[spec.name] = (spec, fn)
    def get(self, name):
        return self._tools.get(name)
    def list(self):
        return [s for s, _ in self._tools.values()]

def _read_file(path: str, max_bytes: int = 100_000):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read(max_bytes)

READ_FILE = ToolSpec("read_file", "arquivos", "Lê um arquivo de texto", Risk.READ)

def default_registry() -> ToolRegistry:
    r = ToolRegistry()
    r.register(READ_FILE, _read_file)
    return r
