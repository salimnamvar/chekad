"""Check source dependency direction and cycles without importing the package."""

import ast
from collections.abc import Iterator
from graphlib import CycleError, TopologicalSorter
from importlib.util import resolve_name
from pathlib import Path
from sys import stdlib_module_names

import pytest

ROOT = Path("src/chekad")
LAYERS = {
    "domain": frozenset(),
    "instrumentation": frozenset({"domain"}),
    "timing": frozenset({"domain", "instrumentation"}),
    "memory": frozenset({"domain", "instrumentation"}),
    "recording": frozenset({"domain"}),
    "duckdb_recording": frozenset({"domain"}),
    "analytics": frozenset({"domain"}),
    "visualization": frozenset({"domain", "analytics"}),
    "__init__": frozenset({"domain", "timing", "memory", "recording", "analytics", "visualization"}),
    "__main__": frozenset({"domain", "timing", "memory", "recording", "analytics", "visualization"}),
}


def _import_targets(a_path: Path, a_module: str, a_modules: dict[str, Path]) -> Iterator[str]:
    package = a_module if a_path.stem == "__init__" else a_module.rpartition(".")[0]
    for node in ast.walk(ast.parse(a_path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = resolve_name("." * node.level + base, package)
            if base:
                for alias in node.names:
                    qualified = f"{base}.{alias.name}"
                    yield qualified if qualified in a_modules else base


def _imports(a_path: Path, a_module: str, a_modules: dict[str, Path]) -> Iterator[str]:
    for target in _import_targets(a_path, a_module, a_modules):
        yield target
        package = target.rpartition(".")[0]
        while package:
            initializer = a_modules.get(package)
            if (
                initializer is not None
                and initializer.stem == "__init__"
                and package != a_module
                and not a_module.startswith(f"{package}.")
            ):
                yield package
            package = package.rpartition(".")[0]


def _check_dependencies(a_root: Path) -> set[str]:
    modules = {
        ".".join(path.with_suffix("").relative_to(a_root.parent).parts).removesuffix(".__init__"): path
        for path in a_root.rglob("*.py")
    }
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
    return set(modules)


def test_source_dependencies() -> None:
    """Enforce registered modules, domain isolation and an acyclic import graph."""
    assert {"chekad", "chekad.__main__"} <= _check_dependencies(ROOT)


@pytest.fixture
def package_root(tmp_path: Path) -> Path:
    """Build a tiny package with re-exports and relative sibling imports."""
    root = tmp_path / "chekad"
    domain = root / "domain"
    domain.mkdir(parents=True)
    (root / "__init__.py").write_text("from .domain import Value\n", encoding="utf-8")
    (domain / "__init__.py").write_text("from .model import Value\n", encoding="utf-8")
    (domain / "model.py").write_text("from . import units\nValue = units.VALUE\n", encoding="utf-8")
    (domain / "units.py").write_text("VALUE = 1\n", encoding="utf-8")
    (root / "timing.py").write_text("from .domain import Value\n", encoding="utf-8")
    return root


@pytest.mark.parametrize(
    ("a_import", "a_value"),
    [
        ("from . import units", "units.VALUE"),
        ("import chekad.domain.units as units", "units.VALUE"),
        ("from chekad.domain.units import VALUE", "VALUE"),
        ("from ..domain import units", "units.VALUE"),
    ],
)
def test_sibling_import_and_reexports(package_root: Path, a_import: str, a_value: str) -> None:
    """Sibling imports avoid initializer edges, while exported attributes use them."""
    (package_root / "domain" / "model.py").write_text(f"{a_import}\nValue = {a_value}\n", encoding="utf-8")
    assert "chekad.domain.units" in _check_dependencies(package_root)


def test_prohibited_direction(package_root: Path) -> None:
    """Domain modules cannot import a higher layer through relative syntax."""
    (package_root / "domain" / "units.py").write_text("from .. import timing\n", encoding="utf-8")
    with pytest.raises(AssertionError, match="chekad.timing"):
        _check_dependencies(package_root)


@pytest.mark.parametrize("a_import", ["from . import model", "from . import Value"])
def test_genuine_cycles(package_root: Path, a_import: str) -> None:
    """Detect both direct sibling cycles and cycles through package re-exports."""
    (package_root / "domain" / "units.py").write_text(a_import + "\n", encoding="utf-8")
    with pytest.raises(CycleError):
        _check_dependencies(package_root)


@pytest.mark.parametrize(
    "a_import",
    [
        "from .nested import conversion",
        "import chekad.domain.nested.conversion",
        "from chekad.domain.nested.conversion import SCALE",
        "from .nested.conversion import SCALE",
    ],
)
def test_cycle_through_another_package_initializer(package_root: Path, a_import: str) -> None:
    """Importing a child from another package also loads that package initializer."""
    domain = package_root / "domain"
    nested = domain / "nested"
    nested.mkdir()
    (domain / "units.py").write_text(a_import + "\n", encoding="utf-8")
    (nested / "__init__.py").write_text("from .. import units\n", encoding="utf-8")
    (nested / "conversion.py").write_text("SCALE = 1\n", encoding="utf-8")
    with pytest.raises(CycleError):
        _check_dependencies(package_root)
