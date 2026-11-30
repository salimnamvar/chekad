"""Check source dependency direction and cycles without importing the package."""

import ast
from collections.abc import Iterator
from graphlib import TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
from sys import stdlib_module_names

ROOT = Path("src/chekad")
LAYERS = {
    "domain": frozenset(),
    "instrumentation": frozenset({"domain"}),
    "timing": frozenset({"domain", "instrumentation"}),
    "memory": frozenset({"domain", "instrumentation"}),
    "recording": frozenset({"domain"}),
    "analytics": frozenset({"domain"}),
    "visualization": frozenset({"domain", "analytics"}),
    "__init__": frozenset({"domain", "timing", "memory", "recording", "analytics", "visualization"}),
    "__main__": frozenset({"domain", "timing", "memory", "recording", "analytics", "visualization"}),
}


def _imports(a_path: Path, a_module: str, a_modules: dict[str, Path]) -> Iterator[str]:
    package = a_module if a_path.stem == "__init__" else a_module.rpartition(".")[0]
    for node in ast.walk(ast.parse(a_path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, package)
            if base:
                if node.module is not None or base != "chekad":
                    yield base
                for alias in node.names:
                    qualified = f"{base}.{alias.name}"
                    yield qualified if base != "chekad" or qualified in a_modules else base


def test_source_dependencies() -> None:
    """Enforce registered modules, domain isolation and an acyclic import graph."""
    modules = {
        ".".join(path.with_suffix("").relative_to(ROOT.parent).parts).removesuffix(".__init__"): path
        for path in ROOT.rglob("*.py")
    }
    assert "chekad" in modules
    assert "chekad.__main__" in modules
    graph: TopologicalSorter[str] = TopologicalSorter()
    for module, path in modules.items():
        layer = module.split(".")[1] if "." in module else "__init__"
        allowed = LAYERS[layer]
        graph.add(module)
        for dependency in _imports(path, module, modules):
            if dependency == "chekad" or dependency.startswith("chekad."):
                target = dependency.split(".")[1] if "." in dependency else "__init__"
                if dependency in modules and dependency != module:
                    assert target == layer or target in allowed, (module, dependency)
                    graph.add(module, dependency)
            elif layer == "domain":
                import_root = dependency.split(".")[0]
                assert import_root in stdlib_module_names and import_root != "tkinter", dependency
    assert len(tuple(graph.static_order())) == len(modules)
