"""UI 실행 진입점."""

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from holdem.ui.main_window import MainWindow

SMOKE_TEST_DELAY_MS = 500


def run(argv: Sequence[str] | None = None) -> int:
    """창을 띄우고 종료 코드를 돌려준다."""
    parser = argparse.ArgumentParser(prog="holdem")
    parser.add_argument(
        "--smoke-test",
        type=Path,
        metavar="PNG",
        help="창을 띄워 화면을 PNG로 저장하고 바로 종료한다(빌드 검증용)",
    )
    args = parser.parse_args(argv)

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    window = MainWindow()
    window.show()

    if args.smoke_test is not None:
        target: Path = args.smoke_test

        def capture_and_quit() -> None:
            saved = window.grab().save(str(target))
            app.exit(0 if saved else 1)

        QTimer.singleShot(SMOKE_TEST_DELAY_MS, capture_and_quit)

    return app.exec()
