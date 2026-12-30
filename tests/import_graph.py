"""소스를 실행하지 않고 읽어 import 관계를 구한다."""

import ast
from pathlib import Path

Graph = dict[str, set[str]]


def build_import_graph(package_dir: Path) -> Graph:
    """모듈마다 직접 import하는 같은 패키지의 모듈. 함수 안의 import도 포함한다."""
    files: dict[str, Path] = {}
    for path in package_dir.rglob("*.py"):
        parts = path.relative_to(package_dir.parent).with_suffix("").parts
        files[".".join(parts[:-1] if parts[-1] == "__init__" else parts)] = path

    graph: Graph = {}
    for module, path in files.items():
        targets: set[str] = set()
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                targets.update(alias.name for alias in node.names)
            elif isinstance(node, ast.ImportFrom):
                base = _absolute_base(node, module, is_package=path.name == "__init__.py")
                targets.add(base)
                # from holdem import engine 처럼 하위 모듈을 가져오는 경우
                targets.update(f"{base}.{alias.name}" for alias in node.names)
        graph[module] = {
            loaded for target in targets for loaded in _with_parents(target) if loaded in files
        } - {module}
    return graph


def reachable(graph: Graph, start: str) -> set[str]:
    """start에서 import를 따라가면 닿는 모든 모듈."""
    seen: set[str] = set()
    todo = [start]
    while todo:
        for target in graph[todo.pop()] - seen:
            seen.add(target)
            todo.append(target)
    return seen


def _absolute_base(node: ast.ImportFrom, module: str, *, is_package: bool) -> str:
    if node.level == 0:
        return node.module or ""
    parts = module.split(".")
    keep = len(parts) - node.level + is_package
    return ".".join([*parts[:keep], *([node.module] if node.module else [])])


def _with_parents(module: str) -> list[str]:
    """a.b.c를 import하면 a와 a.b의 __init__도 실행된다."""
    parts = module.split(".")
    return [".".join(parts[: i + 1]) for i in range(len(parts))]
