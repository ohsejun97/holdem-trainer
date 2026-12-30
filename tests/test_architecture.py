"""패키지 의존 방향. 봇과 승률 코드가 전체 게임 상태에 닿는 길이 없어야 한다."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

from tests.import_graph import build_import_graph, reachable

PACKAGE = Path(__file__).parents[1] / "src" / "holdem"

# 직접이든 거쳐서든 닿아도 되는 패키지. 목록에 없으면 모두 금지다
ALLOWED = {
    "core": {"core"},
    "view": {"core", "view"},
    "analysis": {"core", "view", "analysis"},
    "bots": {"core", "view", "analysis", "bots"},
    "engine": {"core", "engine"},
    "session": {"core", "view", "analysis", "bots", "engine", "session"},
    "storage": {"core", "view", "analysis", "bots", "engine", "session", "storage"},
}
RESTRICTED = ["view", "analysis", "bots"]


def layer_of(module: str) -> str:
    """holdem.engine.hand → engine. 최상위 패키지는 빈 문자열."""
    return module.partition(".")[2].partition(".")[0]


def violations(package_dir: Path) -> set[tuple[str, str]]:
    graph = build_import_graph(package_dir)
    return {
        (module, target)
        for module in graph
        if (layer := layer_of(module)) in ALLOWED
        for target in reachable(graph, module)
        if layer_of(target) and layer_of(target) not in ALLOWED[layer]
    }


def test_layers_only_reach_allowed_packages() -> None:
    assert violations(PACKAGE) == set()


def test_every_package_exists() -> None:
    """이름이 바뀌어 검사가 조용히 비는 것을 막는다."""
    layers = {layer_of(module) for module in build_import_graph(PACKAGE)}
    assert set(ALLOWED) <= layers


def test_only_ui_uses_qt() -> None:
    for path in PACKAGE.rglob("*.py"):
        if "ui" not in path.relative_to(PACKAGE).parts:
            assert "PySide6" not in path.read_text(encoding="utf-8"), path


def test_coach_reader_cannot_reach_the_full_hand_store() -> None:
    """복기용 조회가 모든 패를 읽는 저장소를 거치지 않는다."""
    reached = reachable(build_import_graph(PACKAGE), "holdem.storage.coach_reader")
    assert not reached & {"holdem.storage.database", "holdem.storage.replay"}


def test_ui_does_not_touch_the_full_hand_state() -> None:
    """화면은 세션이 걸러 준 이벤트와 PlayerView만 쓴다."""
    hidden = {"holdem.engine.hand", "holdem.engine.deck", "holdem.session.view_builder"}
    graph = build_import_graph(PACKAGE)
    ui_modules = [module for module in graph if layer_of(module) == "ui"]
    assert ui_modules
    for module in ui_modules:
        assert not graph[module] & hidden, module
    for path in (PACKAGE / "ui").rglob("*.py"):
        source = path.read_text(encoding="utf-8")
        assert "session._" not in source and "deck_order" not in source, path


@pytest.mark.parametrize("package", RESTRICTED)
def test_restricted_packages_have_no_back_doors(package: str) -> None:
    """이름으로 모듈을 불러오거나 DB, 메모리를 뒤지는 도구를 쓰지 않는다."""
    banned = {"importlib", "sqlite3", "gc", "inspect", "sys", "ctypes", "pickle"}
    for path in (PACKAGE / package).rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.Import):
                assert not {a.name.split(".")[0] for a in node.names} & banned, path
            elif isinstance(node, ast.ImportFrom):
                assert (node.module or "").split(".")[0] not in banned, path
            elif isinstance(node, ast.Name):
                assert node.id not in {"__import__", "eval", "exec"}, path


@pytest.mark.parametrize("package", RESTRICTED)
def test_loading_restricted_package_does_not_load_the_engine(package: str) -> None:
    """실제로 불러와서도 확인한다."""
    modules = [m for m in build_import_graph(PACKAGE) if layer_of(m) == package]
    code = (
        f"import importlib, sys\nfor m in {modules!r}: importlib.import_module(m)\n"
        "print(*[m for m in sys.modules if m.startswith("
        "('holdem.engine', 'holdem.session', 'holdem.storage', 'holdem.ui'))])"
    )
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True)
    assert (result.returncode, result.stdout.strip()) == (0, ""), result.stderr


@pytest.mark.parametrize(
    ("bot_code", "view_code"),
    [
        pytest.param("from holdem.engine import hand", "", id="직접"),
        pytest.param("from holdem.view import data", "import holdem.engine.hand", id="간접"),
        pytest.param("import holdem.view.data", "from holdem import engine", id="패키지 간접"),
        pytest.param("from ..view import data", "from ..engine.hand import X", id="상대 경로"),
        pytest.param("def f():\n    import holdem.engine.hand", "", id="함수 안"),
    ],
)
def test_checker_detects_forbidden_paths(tmp_path: Path, bot_code: str, view_code: str) -> None:
    """검사기 자체를 확인한다. 가짜 패키지에 금지된 길을 만들면 찾아내야 한다."""
    root = tmp_path / "holdem"
    for name, code in {"bots/bot": bot_code, "view/data": view_code, "engine/hand": ""}.items():
        path = root / f"{name}.py"
        path.parent.mkdir(parents=True)
        path.write_text(code, encoding="utf-8")
        (path.parent / "__init__.py").touch()
    (root / "__init__.py").touch()
    assert any(module == "holdem.bots.bot" for module, _ in violations(root))
