"""Architecture rules. Architect-approvable (scripts/lang/protected.txt).

The root package comes from importlinter.ini. Layering is configured there; the rules below add what Java's
ArchUnit tests check: no package cycles, the building-block diagram of the arc42 document, a pure domain,
and immutable, strict pydantic models in the domain.
"""

import configparser
import importlib
import re
import sys
from pathlib import Path

import grimp
from importlinter.cli import lint_imports
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parents[2]
CONTRACTS = ROOT / "tests" / "architecture" / "importlinter.ini"
DIAGRAM = ROOT / "docs" / "architecture" / "diagrams" / "building-blocks.puml"
# Standard library modules that reach the outside world: the domain must not use them.
OUTSIDE_WORLD = {
    "ftplib",
    "http",
    "imaplib",
    "os",
    "poplib",
    "shutil",
    "smtplib",
    "socket",
    "sqlite3",
    "ssl",
    "subprocess",
    "urllib",
    "xmlrpc",
}
# Third-party packages the domain may use.
DOMAIN_LIBRARIES = {"pydantic"}
COMPONENT = re.compile(r"^\s*\[([^\]]+)\]\s*<<([\w.]+?)\.\.>>")
ARROW = re.compile(r"^\s*\[([^\]]+)\]\s*-+(?:\w+-+)?>\s*\[([^\]]+)\]")


def root_package() -> str:
    parser = configparser.ConfigParser()
    parser.read(CONTRACTS, encoding="utf-8")
    return parser["importlinter"]["root_package"].strip()


def graph() -> grimp.ImportGraph:
    return grimp.build_graph(root_package(), include_external_packages=True, cache_dir=None)


def internal(module: str) -> bool:
    return module == root_package() or module.startswith(root_package() + ".")


def imports() -> list[tuple[str, str]]:
    built = graph()
    return [
        (module, imported)
        for module in sorted(built.modules)
        if internal(module)
        for imported in sorted(built.find_modules_directly_imported_by(module))
    ]


def block(module: str) -> str:
    parts = module.split(".")
    return parts[1] if len(parts) > 1 else parts[0]


def test_import_contracts_hold() -> None:
    assert lint_imports(config_filename=str(CONTRACTS), no_cache=True) == 0, "see the import-linter report"


def test_top_level_packages_have_no_cycles() -> None:
    edges: dict[str, set[str]] = {}
    for module, imported in imports():
        if internal(imported) and block(module) != block(imported):
            edges.setdefault(block(module), set()).add(block(imported))

    def reachable(start: str) -> set[str]:
        found: set[str] = set()
        todo = list(edges.get(start, set()))
        while todo:
            name = todo.pop()
            if name not in found:
                found.add(name)
                todo += edges.get(name, set())
        return found

    assert [name for name in edges if name in reachable(name)] == []


def test_code_follows_the_building_block_diagram() -> None:
    components: dict[str, str] = {}
    arrows: set[tuple[str, str]] = set()
    for line in DIAGRAM.read_text(encoding="utf-8").splitlines():
        if component := COMPONENT.match(line):
            components[component[2]] = component[1]
        elif arrow := ARROW.match(line):
            arrows.add((arrow[1], arrow[2]))

    def component_of(module: str) -> str | None:
        owners = [package for package in components if module == package or module.startswith(package + ".")]
        return components[max(owners, key=len)] if owners else None

    problems = []
    for file in sorted((ROOT / "src").rglob("*.py")):
        if file.name != "__init__.py":
            module = ".".join(file.relative_to(ROOT / "src").with_suffix("").parts)
            if component_of(module) is None:
                problems.append(f"{module} belongs to no component of {DIAGRAM.name}")
    for module, imported in imports():
        if internal(imported):
            source, target = component_of(module), component_of(imported)
            if source and target and source != target and (source, target) not in arrows:
                problems.append(
                    f"{module} imports {imported}: the diagram has no arrow {source} --> {target}"
                )
    assert problems == []


def test_domain_depends_on_nothing_outside() -> None:
    problems = []
    for module, imported in imports():
        if "domain" not in module.split(".") or internal(imported):
            continue
        name = imported.split(".")[0]
        if name in OUTSIDE_WORLD or (name not in sys.stdlib_module_names and name not in DOMAIN_LIBRARIES):
            problems.append(f"{module} imports {imported}")
    assert problems == []


def test_domain_models_are_frozen_strict_and_closed() -> None:
    problems = []
    for module in sorted(graph().modules):
        if not internal(module) or "domain" not in module.split("."):
            continue
        for value in vars(importlib.import_module(module)).values():
            if isinstance(value, type) and issubclass(value, BaseModel) and value.__module__ == module:
                config = value.model_config
                if not (config.get("frozen") and config.get("strict") and config.get("extra") == "forbid"):
                    problems.append(
                        f"{module}.{value.__name__}: set frozen=True, strict=True, extra='forbid'"
                    )
    assert problems == []
