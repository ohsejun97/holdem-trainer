"""앱이 켜지고 화면을 그린 뒤 정상 종료하는지 확인한다."""

from pathlib import Path

from PySide6.QtGui import QImage

from holdem.ui.app import run


def test_smoke_test_saves_screenshot_and_exits(tmp_path: Path) -> None:
    target = tmp_path / "window.png"

    assert run(["--smoke-test", str(target)]) == 0

    image = QImage(str(target))
    assert not image.isNull()
    assert image.width() > 0


def test_smoke_test_reports_save_failure(tmp_path: Path) -> None:
    target = tmp_path / "없는 폴더" / "window.png"

    assert run(["--smoke-test", str(target)]) == 1
