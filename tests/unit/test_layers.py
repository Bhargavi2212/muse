"""07 §2: backend layers. Imports only go downward (same layer is allowed); L3 never imports the store.

Every module under backlog/ must appear in LAYERS, so a new module can't slip past this test.
"""

import ast
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2] / "backlog"

LAYERS: dict[str, int] = {
    # L0
    "config": 0,
    "errors": 0,
    "models": 0,
    "logging_setup": 0,
    "__init__": 0,
    # L1 pure
    "physics": 1,
    "score": 1,
    "normalise": 1,
    "flag_filters": 1,
    "sheet_info": 1,
    "pages": 1,
    "intake": 1,
    "corpus": 1,
    "prompt": 1,
    "explain_prompt": 1,
    # L2 I/O
    "ember": 2,
    "store": 2,
    "store_schema": 2,  # store.py split for size (07 §3)
    "queries": 2,  # read-only API queries (Phase 3 plan D17)
    "queue_view": 2,
    "events": 2,
    # L3
    "tools": 3,
    "agent": 3,
    # L4
    "register": 4,
    "commands": 4,
    "runner": 4,
    "run_control": 4,
    "exports": 4,
    "evals": 4,
    "baseline": 4,
    "computer": 4,
    "replay": 4,
    "evidence": 4,  # Phase 4 U8: reads committed eval files
    # L5
    "api": 5,
    "cli": 5,
    "__main__": 5,
}
FORBIDDEN = {
    ("tools", "store"),
    ("agent", "store"),
    ("tools", "store_schema"),
    ("agent", "store_schema"),
}  # 07 §2: the agent returns a SheetResult; the runner stores it


def _top(module_path: Path) -> str:
    rel = module_path.relative_to(PACKAGE)
    return rel.parts[0].removesuffix(".py")


def _imported_backlog_modules(tree: ast.AST, source_top: str) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                parts = alias.name.split(".")
                if parts[0] == "backlog" and len(parts) > 1:
                    found.add(parts[1])
        elif isinstance(node, ast.ImportFrom):
            if node.level and node.level > 0:  # relative import inside a subpackage
                found.add(node.module.split(".")[0] if node.module else source_top)
            elif node.module and node.module.split(".")[0] == "backlog":
                parts = node.module.split(".")
                if len(parts) > 1:
                    found.add(parts[1])
                else:  # from backlog import x
                    found.update(a.name for a in node.names)
    return found


def test_every_module_has_a_layer() -> None:
    unknown = sorted({_top(p) for p in PACKAGE.rglob("*.py")} - LAYERS.keys())
    assert not unknown, f"add these modules to LAYERS (07 §2): {unknown}"


def test_imports_only_go_downward() -> None:
    problems = []
    for path in PACKAGE.rglob("*.py"):
        src = _top(path)
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for target in _imported_backlog_modules(tree, src):
            if target not in LAYERS:
                problems.append(f"{path.name}: imports unknown backlog module {target!r}")
            elif LAYERS[target] > LAYERS[src]:
                problems.append(f"{path.name} (L{LAYERS[src]}) imports {target} (L{LAYERS[target]})")
            elif (src, target) in FORBIDDEN:
                problems.append(f"{path.name} must not import {target} (07 §2)")
    assert not problems, "\n".join(problems)


def test_layer_rule_catches_an_upward_import(tmp_path: Path) -> None:
    tree = ast.parse("from backlog import agent\nimport backlog.store\nfrom backlog.cli import app\n")
    assert _imported_backlog_modules(tree, "physics") == {"agent", "store", "cli"}


L0_THIRD_PARTY = {"dotenv", "pydantic"}  # 07 §2 L0: stdlib, pydantic; python-dotenv for config
NETWORK_OR_DB = {"httpx", "requests", "aiohttp", "sqlite3", "socket", "urllib", "http"}  # 07 §2: L1 never


def _external_imports(tree: ast.AST) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(a.name.split(".")[0] for a in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.add(node.module.split(".")[0])
    return names - {"backlog", "__future__"}


def test_l0_and_l1_third_party_rules() -> None:
    problems = []
    for path in PACKAGE.rglob("*.py"):
        layer = LAYERS[_top(path)]
        external = _external_imports(ast.parse(path.read_text(encoding="utf-8")))
        if layer <= 1 and external & NETWORK_OR_DB:
            problems.append(f"{path.name} (L{layer}) imports network/DB: {sorted(external & NETWORK_OR_DB)}")
        if layer == 0:
            third_party = {m for m in external if m not in sys.stdlib_module_names} - L0_THIRD_PARTY
            if third_party:
                problems.append(f"{path.name} (L0) imports third-party {sorted(third_party)}")
    assert not problems, "\n".join(problems)


def test_third_party_rule_catches_network_in_l1() -> None:
    assert _external_imports(ast.parse("import httpx\nfrom sqlite3 import connect\n")) & NETWORK_OR_DB == {
        "httpx",
        "sqlite3",
    }
