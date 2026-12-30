"""UI 실행 진입점."""

import argparse
import sys
import traceback
from collections.abc import Sequence
from pathlib import Path
from types import TracebackType

from PySide6.QtCore import QSettings, QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from holdem.bots.profiles import BotKind, create_bot
from holdem.core.actions import Action
from holdem.session.game import GameSession, SessionConfig
from holdem.session.seeds import new_session_seed
from holdem.storage.database import HandStore
from holdem.ui.controller import GameController, Speed
from holdem.ui.fonts import app_font
from holdem.ui.main_window import MainWindow
from holdem.view.player_view import PlayerView

SMOKE_TEST_HANDS = 5
SMOKE_TEST_SEED = 7


def run(argv: Sequence[str] | None = None) -> int:
    """창을 띄우고 종료 코드를 돌려준다."""
    parser = argparse.ArgumentParser(prog="holdem")
    parser.add_argument(
        "--smoke-test",
        type=Path,
        metavar="PNG",
        help=f"{SMOKE_TEST_HANDS}핸드를 자동으로 치고 화면을 PNG로 저장한 뒤 종료한다(검증용)",
    )
    args = parser.parse_args(argv)
    testing = args.smoke_test is not None

    existing = QApplication.instance()
    app = existing if isinstance(existing, QApplication) else QApplication(sys.argv[:1])
    app.setOrganizationName("HoldemTrainer")
    app.setApplicationName("HoldemTrainer")
    app.setFont(app_font())

    with HandStore(":memory:" if testing else data_dir() / "hands.db") as store:
        seed = SMOKE_TEST_SEED if testing else new_session_seed()
        window = build_window(store, seed, Speed.INSTANT if testing else Speed.NORMAL)
        previous_hook = sys.excepthook
        sys.excepthook = _exit_on_error(app) if testing else _report_error
        try:
            window.show()
            if testing:
                autoplay = AutoPlay(app, window, args.smoke_test)
                autoplay.start()
            else:
                window.start_hand()
            return app.exec()
        finally:
            sys.excepthook = previous_hook
            window.controller.close()


def build_window(store: HandStore, seed: int, speed: Speed) -> MainWindow:
    """나는 0번 자리에 앉고 봇 네 명이 왼쪽으로 이어 앉는다.

    상대를 액션만 보고 파악하도록 성향은 화면에 알려주지 않는다. 이름은 자리 번호일 뿐이다.
    """
    kinds = list(BotKind)
    config = SessionConfig(shuffle_bots=True)
    session = GameSession(
        [None, *(create_bot(kind) for kind in kinds)],
        seed,
        config,
        recorder=store.begin_session(seed, config),
    )
    names = ["나", *(f"bot{number}" for number in range(1, len(kinds) + 1))]
    controller = GameController(session, names, speed)
    settings = None if speed == Speed.INSTANT else QSettings()
    return MainWindow(controller, settings)


def data_dir() -> Path:
    """핸드 기록과 오류 기록을 두는 폴더."""
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericDataLocation)
    path = Path(base) / "HoldemTrainer"
    path.mkdir(parents=True, exist_ok=True)
    return path


class AutoPlay:
    """사람 대신 체크/콜만 하며 몇 핸드를 치고, 다음 내 차례의 화면을 저장한다."""

    def __init__(self, app: QApplication, window: MainWindow, target: Path) -> None:
        self._app, self._window, self._target = app, window, target
        self._finished = 0
        window.controller.turn_started.connect(self._on_turn)
        window.controller.panel_ready.connect(self._on_panel)
        window.controller.hand_finished.connect(self._on_hand_finished)

    def start(self) -> None:
        self._window.start_hand()

    @property
    def _done(self) -> bool:
        return self._finished >= SMOKE_TEST_HANDS

    def _on_turn(self, view: PlayerView) -> None:
        if not self._done:
            action = Action.check() if view.legal.can_check else Action.call()
            QTimer.singleShot(0, lambda: self._window.controller.submit(action))

    def _on_panel(self, _values: object) -> None:
        if self._done:
            QTimer.singleShot(50, self._capture)

    def _on_hand_finished(self) -> None:
        self._finished += 1
        QTimer.singleShot(0, self._window.start_hand)

    def _capture(self) -> None:
        saved = self._window.grab().save(str(self._target))
        self._app.exit(0 if saved else 1)


def _report_error(
    kind: type[BaseException], error: BaseException, trace: TracebackType | None
) -> None:
    """exe에는 콘솔이 없으므로 오류를 파일에 남기고 알려준다."""
    path = data_dir() / "error.log"
    with path.open("a", encoding="utf-8") as file:
        traceback.print_exception(kind, error, trace, file=file)
    QMessageBox.critical(None, "오류", f"문제가 생겼습니다: {error}\n\n기록: {path}")


def _exit_on_error(app: QApplication):  # type: ignore[no-untyped-def]
    def hook(kind: type[BaseException], error: BaseException, trace: TracebackType | None) -> None:
        if sys.stderr:
            traceback.print_exception(kind, error, trace)
        app.exit(1)

    return hook
